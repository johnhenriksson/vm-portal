"""User accounts: scrypt password hashes, login throttling, first-admin bootstrap."""
import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
import threading
import time
from collections import OrderedDict

from . import db
from .config import get_bootstrap

log = logging.getLogger(__name__)

USERNAME_RE = re.compile(r"^[a-z][a-z0-9._-]{2,31}$")
ROLES = ("admin", "user")
MIN_PASSWORD = 12
MAX_PASSWORD = 256
COMMON = {"password1234", "123456789012", "qwertyuiop12", "administrator", "changeme1234", "letmein12345"}

# scrypt cost: N=2^15, r=8 → 32 MiB and roughly 50-100 ms per hash.
_N, _R, _P = 2 ** 15, 8, 1
_MAXMEM = 64 * 1024 * 1024


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, maxmem=_MAXMEM, dklen=32)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, expected = stored.split("$")
        if algo != "scrypt":
            return False
        dk = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                            maxmem=_MAXMEM, dklen=32)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk, base64.b64decode(expected))


_dummy_hash: str | None = None


def _dummy() -> str:
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password(secrets.token_hex(16))
    return _dummy_hash


def validate_username(username: str) -> str:
    username = username.strip().lower()
    if not USERNAME_RE.match(username):
        raise ValueError("Username must be 3-32 characters: lowercase letters, digits, '.', '_' or '-', "
                         "starting with a letter")
    return username


def validate_password(password: str, username: str = "") -> str:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Password must be at least {MIN_PASSWORD} characters")
    if len(password) > MAX_PASSWORD:
        raise ValueError(f"Password must be at most {MAX_PASSWORD} characters")
    lowered = password.lower()
    if lowered in COMMON or (username and username.lower() in lowered) or len(set(password)) < 5:
        raise ValueError("Password is too easy to guess")
    return password


# --- queries ----------------------------------------------------------------

THEMES = ("auto", "light", "dark")


def set_theme(user_id: int, theme: str) -> None:
    if theme not in THEMES:
        raise ValueError("Choose auto, light or dark")
    db.execute("UPDATE users SET theme=? WHERE id=?", (theme, user_id))


def get(user_id: int) -> dict | None:
    return db.one("SELECT * FROM users WHERE id=?", (user_id,))


def _lookup_name(username: str) -> str:
    """The name by_name() looks up for `username`. Login limits are keyed on it too, so
    every spelling that reaches one account counts against that account's limits."""
    return username.strip().lower()


def by_name(username: str) -> dict | None:
    return db.one("SELECT * FROM users WHERE username=?", (_lookup_name(username),))


def all_users() -> list[dict]:
    return db.query(
        "SELECT u.*, (SELECT COUNT(*) FROM vms v WHERE v.owner_id=u.id AND v.status NOT IN ('destroyed', 'forgotten')) AS vm_count"
        " FROM users u ORDER BY u.username")


def create(username: str, password: str, role: str) -> int:
    username = validate_username(username)
    validate_password(password, username)
    if role not in ROLES:
        raise ValueError("Unknown role")
    if by_name(username):
        raise ValueError(f"User {username!r} already exists")
    return db.create_user(username, hash_password(password), role)


def set_password(user_id: int, password: str) -> None:
    """Change a password and log out every existing session of that user."""
    u = get(user_id)
    validate_password(password, u["username"] if u else "")
    db.execute("UPDATE users SET password_hash=?, session_version=session_version+1 WHERE id=?",
               (hash_password(password), user_id))


def authenticate(username: str, password: str) -> dict | None:
    """The user if the credentials are valid and the account is enabled. Constant work either way."""
    u = by_name(username) if len(password) <= MAX_PASSWORD else None
    if u is None:
        verify_password(password[:MAX_PASSWORD], _dummy())  # same cost as a real check
        return None
    if not verify_password(password, u["password_hash"]) or u["disabled"]:
        return None
    db.execute("UPDATE users SET last_login_at=? WHERE id=?", (db.now(), u["id"]))
    return u


# --- login throttling --------------------------------------------------------

class Throttle:
    """Sliding-window failure counter per key (client IP, username)."""

    def __init__(self, limit: int, window: float):
        self.limit, self.window = limit, window
        # Ordered by each key's latest failure, oldest first, so expired keys sit at the front.
        self._fails: OrderedDict[str, list[float]] = OrderedDict()
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> list[float]:
        ts = [t for t in self._fails.get(key, []) if now - t < self.window]
        if ts:
            self._fails[key] = ts
        else:
            self._fails.pop(key, None)
        return ts

    def retry_after(self, key: str) -> int:
        with self._lock:
            now = time.monotonic()
            ts = self._recent(key, now)
            return int(self.window - (now - ts[0])) + 1 if len(ts) >= self.limit else 0

    def fail(self, key: str) -> float:
        """Record a failure; returns its time, which forget() takes."""
        with self._lock:
            now = time.monotonic()
            # Drop keys whose latest failure is out of the window, from the front only: each
            # key is dropped once, so a failure never walks the live keys, however many.
            while self._fails:
                oldest, ts = next(iter(self._fails.items()))
                if now - ts[-1] < self.window:
                    break
                del self._fails[oldest]
            self._fails.setdefault(key, []).append(now)
            self._fails.move_to_end(key)
            return now

    def forget(self, key: str, t: float) -> None:
        """Take back the one failure recorded at time t."""
        with self._lock:
            ts = self._fails.get(key)
            if ts and t in ts:
                ts.remove(t)
                if not ts:
                    del self._fails[key]

    def reset(self, key: str) -> None:
        with self._lock:
            self._fails.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._fails.clear()


ip_throttle = Throttle(limit=10, window=15 * 60)
# Password re-checks by a logged-in user (step-up confirmation, password change), per username.
user_throttle = Throttle(limit=5, window=15 * 60)
# Logins. Five failures for a username lock out only the IPs they came from, so one
# attacker can't lock the real owner out; the per-username cap still bounds guessing
# spread over many IPs (each also limited by ip_throttle).
login_pair_throttle = Throttle(limit=5, window=15 * 60)
login_user_cap = Throttle(limit=25, window=15 * 60)


# Makes login_begin's check and count one step.
_login_lock = threading.Lock()


def _pair(username: str, ip: str) -> str:
    return f"{username}\0{ip}"


def login_retry_after(username: str, ip: str) -> int:
    username = _lookup_name(username)
    return max(ip_throttle.retry_after(ip), login_pair_throttle.retry_after(_pair(username, ip)),
               login_user_cap.retry_after(username))


def login_begin(username: str, ip: str) -> tuple[int, float | None]:
    """Start a login: (seconds to wait, None) if a limit is reached, else (0, attempt).
    The attempt is counted as a failure right away, before the slow password check, so
    concurrent guesses can't all pass the check before any of them is recorded. Pass the
    attempt to login_succeeded if the password turns out right."""
    with _login_lock:
        wait = login_retry_after(username, ip)
        if wait:
            return wait, None
        username = _lookup_name(username)
        ip_throttle.fail(ip)
        login_pair_throttle.fail(_pair(username, ip))
        return 0, login_user_cap.fail(username)


def login_failed(username: str, ip: str) -> None:
    username = _lookup_name(username)
    ip_throttle.fail(ip)
    login_pair_throttle.fail(_pair(username, ip))
    login_user_cap.fail(username)


def login_succeeded(username: str, ip: str, attempt: float | None = None) -> None:
    username = _lookup_name(username)
    ip_throttle.reset(ip)
    login_pair_throttle.reset(_pair(username, ip))
    if attempt is not None:  # take back what login_begin counted for this login
        login_user_cap.forget(username, attempt)


def clear_throttles() -> None:
    for t in (ip_throttle, user_throttle, login_pair_throttle, login_user_cap):
        t.clear()


# --- first run ---------------------------------------------------------------

setup_token: str | None = None


def ensure_bootstrap() -> None:
    """With no users yet: create the admin from ADMIN_PASSWORD, or require a setup token."""
    global setup_token
    b = get_bootstrap()
    if db.user_count():
        setup_token = None
        if b.admin_password:
            log.warning("ADMIN_PASSWORD is only used to create the first admin. You can remove it from the environment.")
        return
    if b.admin_password:
        username = validate_username(b.admin_username)
        if len(b.admin_password) < MIN_PASSWORD:
            log.warning("ADMIN_PASSWORD is shorter than %d characters. Change it under Account.", MIN_PASSWORD)
        db.create_user(username, hash_password(b.admin_password), "admin", only_if_first=True)
        db.audit("user.bootstrap", f"created admin {username!r} from ADMIN_PASSWORD")
        log.info("Created admin user %r from ADMIN_PASSWORD", username)
        return
    setup_token = secrets.token_urlsafe(18)
    log.warning("No users yet. Open /setup and enter this setup token: %s", setup_token)


def check_setup_token(token: str) -> bool:
    return setup_token is not None and hmac.compare_digest(token.strip().encode(), setup_token.encode())

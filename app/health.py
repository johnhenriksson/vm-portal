"""Whether each backend can be reached, so that one that's down doesn't slow every page.

Without this, every page that lists VMs or templates waited for every backend: an unreachable
host cost the full connection timeout on each request (the VM list refreshes every 10 s), and
the waiting calls held threads that other pages needed.

After a call fails with a network error the backend counts as offline: pages don't call it
for a while (30 s, doubling to 5 min) and say so instead, and a background check (a plain TCP
connection, nothing sent) clears it as soon as the host answers again. Any other error (a
wrong password, a missing permission, an API error) says nothing about reachability and
doesn't count.
"""
import asyncio
import logging
import socket
import ssl
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone

log = logging.getLogger("vm-portal.health")

FIRST_BACKOFF = 30          # seconds pages skip a backend after it failed
MAX_BACKOFF = 300
PROBE_EVERY = 10            # seconds between background checks of offline backends
PROBE_TIMEOUT = 3


@dataclass
class Offline:
    since: float            # time.time() of the first failure in a row
    failures: int
    retry_at: float         # time.monotonic(): pages try again from then
    error: str


_offline: dict[int, Offline] = {}
_lock = threading.Lock()


def is_network_error(e: BaseException) -> bool:
    """A failure to reach the host: refused, unreachable, timed out, reset. Not TLS
    verification (an SSLError is an OSError too), which is a configuration problem."""
    if isinstance(e, ssl.SSLError | ssl.CertificateError):
        return False
    return isinstance(e, OSError | TimeoutError)


def offline(b) -> Offline | None:
    with _lock:
        return _offline.get(b.id)


def blocked(b) -> str | None:
    """Why a page shouldn't call the backend now, or None to go ahead."""
    with _lock:
        o = _offline.get(b.id)
        if o is None or time.monotonic() >= o.retry_at:
            return None
    return message(b, o)


def message(b, o: Offline) -> str:
    since = datetime.fromtimestamp(o.since, timezone.utc).strftime("%H:%M UTC")
    return f"{b.name} is unreachable since {since} ({o.error}); retrying"


def failed(b, e: BaseException) -> bool:
    """Record a failed call; True when it made the backend count as offline."""
    if not is_network_error(e):
        return False
    with _lock:
        o = _offline.get(b.id)
        n = (o.failures if o else 0) + 1
        wait = min(FIRST_BACKOFF * 2 ** (n - 1), MAX_BACKOFF)
        _offline[b.id] = Offline(since=o.since if o else time.time(), failures=n,
                                 retry_at=time.monotonic() + wait, error=describe(e))
    if n == 1:
        log.warning("backend %s is unreachable: %s", b.name, describe(e))
    return True


def succeeded(b) -> None:
    with _lock:
        if _offline.pop(b.id, None) is not None:
            log.info("backend %s is reachable again", b.name)


def forget(b=None) -> None:
    """Settings changed (another server, perhaps): start over."""
    with _lock:
        if b is None:
            _offline.clear()
        else:
            _offline.pop(b.id, None)


def describe(e: BaseException) -> str:
    if isinstance(e, TimeoutError | socket.timeout):
        return "timed out"
    return getattr(e, "strerror", None) or str(e) or type(e).__name__


def reachable(host: str, port: int, timeout: float = PROBE_TIMEOUT) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


async def probe_offline() -> None:
    """One round of background checks: an offline backend whose host accepts a connection is
    online again (pages call it from the next request)."""
    from . import backends
    with _lock:
        ids = list(_offline)
    for bid in ids:
        b = backends.get(bid)
        if b is None or not b.configured:
            with _lock:
                _offline.pop(bid, None)
            continue
        host, port = b.platform.address(b)
        if await asyncio.to_thread(reachable, host, port):
            succeeded(b)


async def probe_loop() -> None:
    while True:
        await asyncio.sleep(PROBE_EVERY)
        try:
            await probe_offline()
        except Exception:  # noqa: BLE001 - keep checking
            log.exception("backend health check failed")

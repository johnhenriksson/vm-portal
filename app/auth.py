"""Sessions, roles and CSRF protection.

The session cookie (signed, not encrypted) holds only the user id, the user's
session_version, a random session id and a CSRF token. The user is re-read on
every request, so disabling a user or changing their password ends their other
sessions; logging out revokes that one session id on the server, so a copy of
the cookie stops working too. A full restore starts a new session epoch, which ends
every session from before it (user ids in the restored database may now belong to
someone else), even when SECRET_KEY comes from the environment.
"""
import hmac
import secrets

from fastapi import Depends, HTTPException, Request
from markupsafe import Markup
from starlette.requests import HTTPConnection
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import db, users

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
SESSION_MAX_AGE = 60 * 60 * 12   # seconds a session cookie stays valid without use
FORM_MAX_BYTES = 2 * 1024 * 1024  # any request body but a backup upload (forms are parsed into memory)
# The routes that take a backup file (routes_backup.py): only a multipart POST to one of them may be
# larger than FORM_MAX_BYTES, up to BACKUP_MAX_MB (check_upload_size).
UPLOAD_PATHS = frozenset({"/settings/backup/open", "/setup/restore"})
# Their forms hold one file and three short fields. Starlette's defaults (1000 fields and 1000 files,
# each kept in memory up to 1 MB) would let a body of BACKUP_MAX_MB sit in memory before any check runs.
UPLOAD_FORM_LIMITS = {"max_files": 1, "max_fields": 8, "max_part_size": 64 * 1024}


class LoginRequired(Exception):
    pass


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


_epoch: str | None = None
_SUSPENDED = "suspended:"   # stored epochs are token_urlsafe, so none starts with this


def session_epoch() -> str:
    global _epoch
    if _epoch is None:
        _epoch = db.get_meta("session_epoch", "")
    return _epoch


def reset_session_epoch() -> None:
    """Forget the cached epoch (after a restore wrote a new one)."""
    global _epoch
    _epoch = None


def suspend_sessions() -> None:
    """Refuse every session, HTTP and WebSocket, until reset_session_epoch(): a full restore calls
    this before it swaps the data in, as from then on a user id may belong to someone else. The
    epoch becomes a fresh value no cookie holds; the cookies are kept in case the restore rolls back."""
    global _epoch
    _epoch = _SUSPENDED + secrets.token_urlsafe(16)


def sessions_suspended() -> bool:
    return str(_epoch).startswith(_SUSPENDED)


def session_user(session: dict) -> dict | None:
    """The session's user if it still exists, is enabled and the session wasn't revoked."""
    uid, sv, sid = session.get("uid"), session.get("sv"), session.get("sid")
    if session.get("ep", "") != session_epoch():
        return None
    u = users.get(uid) if isinstance(uid, int) else None
    if u and (u["disabled"] or u["session_version"] != sv):
        u = None
    if u and isinstance(sid, str) and db.session_revoked(sid):
        u = None
    return u


def current_user(request: HTTPConnection) -> dict | None:
    if hasattr(request.state, "user"):
        return request.state.user
    suspended = sessions_suspended()
    u = session_user(request.session)
    if u is None and request.session.get("uid") is not None and not (suspended or sessions_suspended()):
        for k in ("uid", "sv", "sid", "ep"):
            request.session.pop(k, None)
    elif u is not None and "sid" not in request.session:
        request.session["sid"] = secrets.token_urlsafe(16)  # cookie from before session ids
    request.state.user = u
    return u


def end_session(request: Request) -> None:
    """Log out: revoke this session id server-side, then clear the cookie."""
    sid = request.session.get("sid")
    if isinstance(sid, str):
        db.revoke_session(sid, SESSION_MAX_AGE)
    request.session.clear()


def require_user(request: Request) -> dict:
    u = current_user(request)
    if u is None:
        raise LoginRequired()
    return u


def require_admin(user: dict = Depends(require_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Only admins can do that")
    return user


def start_session(request: Request, user: dict) -> None:
    request.session.clear()
    request.session.update({"uid": user["id"], "sv": user["session_version"], "sid": secrets.token_urlsafe(16),
                            "ep": session_epoch(), "csrf": secrets.token_urlsafe(32)})
    request.state.user = user


def csrf_token(request: Request) -> str:
    tok = request.session.get("csrf")
    if not tok:
        tok = request.session["csrf"] = secrets.token_urlsafe(32)
    return tok


def csrf_field(request: Request) -> Markup:
    return Markup('<input type="hidden" name="csrf_token" value="{}">').format(csrf_token(request))


def check_upload_size(request: HTTPConnection) -> None:
    """File uploads (backups) are spooled to disk while the form is parsed, before any route
    runs: refuse ones without a declared size or larger than BACKUP_MAX_MB up front."""
    if not request.headers.get("content-type", "").startswith("multipart/"):
        return
    from .config import get_bootstrap
    limit = get_bootstrap().backup_max_mb * 1024 * 1024 + 64 * 1024
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        raise HTTPException(411, "Uploads need a Content-Length")
    if int(length) > limit:
        raise HTTPException(413, f"The file is larger than the limit ({get_bootstrap().backup_max_mb} MB, BACKUP_MAX_MB)")


class BodyLimit:
    """ASGI middleware: caps every request body before anything parses it.

    Route Form() parameters and csrf_protect's form are parsed before any login or CSRF check,
    and Starlette puts no total limit on a form. So the limit is checked when the body is first
    read: against the declared Content-Length, then against the bytes actually received. A body
    may be FORM_MAX_BYTES, except a multipart POST to UPLOAD_PATHS, which must declare its length
    and may be up to BACKUP_MAX_MB (check_upload_size). The errors are raised from the read, inside
    the app, so its error page reports them. Keep this inside the @app.middleware("http") one.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        conn = HTTPConnection(scope)
        path, root = scope["path"], scope.get("root_path", "")
        if root and path.startswith(root + "/"):
            path = path[len(root):]
        upload = scope["method"] == "POST" and path in UPLOAD_PATHS \
            and conn.headers.get("content-type", "").startswith("multipart/")
        too_large = "The request is longer than its Content-Length" if upload else \
            f"The request is larger than the limit ({FORM_MAX_BYTES // 2**20} MB)"
        limit: int | None = None
        received = 0

        async def limited_receive() -> Message:
            nonlocal limit, received
            if limit is None:   # first read: nothing of the body has been parsed yet
                if upload:
                    check_upload_size(conn)   # 411 without a Content-Length, 413 over BACKUP_MAX_MB
                    limit = int(conn.headers["content-length"])
                else:
                    limit = FORM_MAX_BYTES
                    length = conn.headers.get("content-length", "")
                    if length.isdigit() and int(length) > limit:
                        raise HTTPException(413, too_large)
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise HTTPException(413, too_large)
            return message

        await self.app(scope, limited_receive, send)


async def csrf_protect(request: HTTPConnection) -> None:
    """App-wide dependency: every state-changing request must carry the session's CSRF token.

    WebSockets are checked by Origin in their handlers instead (browsers send no CSRF token there).
    """
    if request.scope["type"] != "http" or request.method in SAFE_METHODS:
        return
    check_upload_size(request)
    sent = request.headers.get("X-CSRF-Token")
    if not sent:
        form = await request.form()  # cached by Starlette; route Form() params still work
        sent = form.get("csrf_token")
    expected = request.session.get("csrf")
    if not (isinstance(sent, str) and expected and hmac.compare_digest(sent, expected)):
        raise HTTPException(403, "Your session expired or the form is stale. Reload the page and try again.")

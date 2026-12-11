import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import ApiToken, User, UserSession

COOKIE_NAME = "muz_session"
MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15

_hasher = PasswordHasher()
# used to keep timing similar when the username does not exist
_DUMMY_HASH = _hasher.hash("muzplayer-dummy-password")


def now() -> datetime:
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def dummy_verify(password: str) -> None:
    verify_password(_DUMMY_HASH, password)


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user_id: int) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    expires_at = now() + timedelta(days=settings.session_days)
    db.execute(delete(UserSession).where(UserSession.expires_at < now()))
    db.add(UserSession(id=_token_hash(token), user_id=user_id, expires_at=expires_at))
    return token, expires_at


def delete_session(db: Session, token: str) -> None:
    db.execute(delete(UserSession).where(UserSession.id == _token_hash(token)))


def delete_user_sessions(db: Session, user_id: int) -> None:
    db.execute(delete(UserSession).where(UserSession.user_id == user_id))


def api_error(status: int, code: str) -> HTTPException:
    """Errors carry only a code; the frontend translates it."""
    return HTTPException(status_code=status, detail=code)


def session_user(db: Session, token: str) -> User | None:
    """The active user a session token belongs to, or None (unknown, expired, disabled)."""
    row = db.execute(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(UserSession.id == _token_hash(token), UserSession.expires_at > now())
    ).scalar_one_or_none()
    return row if row is not None and row.is_active else None


SEEN_EVERY = timedelta(minutes=1)
BACK_AFTER = timedelta(minutes=30)  # away this long, then a request again: a "visit" in the admin's log


# ---- personal API tokens (Settings → connect; api/tokens.py) ----
TOKEN_PREFIX = "muz_"
TOKEN_SCOPES = ("read", "control", "write")
API_PREFIX = "/api/v1"


def make_api_token() -> tuple[str, str]:
    """(the token, given once; its hash, kept)."""
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    return token, _token_hash(token)


def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header[:7].lower() != "bearer ":
        return None
    return header[7:].strip() or None


def token_allows(scopes: list[str], method: str, path: str) -> str | None:
    """None when a token with these scopes may make this request, else the error code. A token never
    signs in, makes tokens, deletes anything or reaches the admin's pages; GET needs read, the remote
    commands control, any other change write."""
    rel = path.removeprefix(API_PREFIX)
    if method == "DELETE" or rel.startswith(("/admin", "/me/tokens")) or (rel.startswith("/auth") and rel != "/auth/me"):
        return "token_forbidden"
    if method in ("GET", "HEAD"):
        need = "read"
    elif rel.startswith("/remote/"):
        need = "control"
    else:
        need = "write"
    return None if need in scopes else "token_scope"


def token_user(db: Session, request: Request, token: str) -> User:
    row = db.execute(
        select(ApiToken, User).join(User, User.id == ApiToken.user_id).where(ApiToken.token_hash == _token_hash(token), ApiToken.expires_at > now())
    ).first()
    if row is None or not row[1].is_active:
        raise api_error(401, "not_authenticated")
    api_token, user = row
    refused = token_allows(list(api_token.scopes or []), request.method, request.url.path)
    if refused:
        raise api_error(403, refused)
    if api_token.last_used_at is None or api_token.last_used_at < now() - SEEN_EVERY:
        api_token.last_used_at = now()
    user.via_token = True  # (not a column) never an admin this way: is_admin(user)
    db.commit()
    return user


def is_admin(user: User) -> bool:
    """An admin, signed in as one: a request with an API token never acts as an admin."""
    return user.is_admin and not getattr(user, "via_token", False)


def current_user(request: Request, db: Session = Depends(get_db, scope="function")) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token and (bearer := _bearer(request)):
        return token_user(db, request, bearer)
    row = session_user(db, token) if token else None
    if row is None:
        raise api_error(401, "not_authenticated")
    # online on the admin page: written at most once a minute, not on every request. The update
    # is conditional, so of the requests an opened app sends at once only one counts the visit.
    visit = False
    if row.last_seen_at is None or row.last_seen_at < now() - SEEN_EVERY:
        away = row.last_seen_at is None or row.last_seen_at < now() - BACK_AFTER
        won = db.execute(
            update(User)
            .where(User.id == row.id, or_(User.last_seen_at.is_(None), User.last_seen_at < now() - SEEN_EVERY))
            .values(last_seen_at=now())
        ).rowcount
        visit = away and bool(won)
    # Hand the connection back now: the endpoint runs in another worker thread, and holding a
    # connection while waiting for a thread deadlocks under load (a page of covers takes every
    # thread, each waiting for a connection that a request queued behind them holds). The session
    # stays usable and the user stays in it; the endpoint's first query takes a connection again.
    db.commit()
    if visit:
        from . import activity  # noqa: PLC0415 - activity imports this module

        activity.record("visit", row, request=request)
    return row


def admin_user(user: User = Depends(current_user)) -> User:
    if not is_admin(user):
        raise api_error(403, "forbidden")
    return user

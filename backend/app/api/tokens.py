"""Personal API tokens (Settings → connect): made, listed and revoked by their owner, signed in
with the app (never with a token: security.token_allows). The token itself is shown once, when
made; only its hash is kept."""

from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ApiToken, User
from ..security import TOKEN_PREFIX, api_error, current_user, make_api_token, now

router = APIRouter()

TOKENS_MAX = 20  # per person
DAYS = (30, 90, 365)


def token_out(t: ApiToken) -> dict:
    return {
        "id": t.id, "name": t.name, "prefix": t.prefix, "scopes": t.scopes,
        "created_at": t.created_at, "expires_at": t.expires_at, "last_used_at": t.last_used_at,
        "expired": t.expires_at <= now(),
    }


@router.get("/me/tokens")
def list_tokens(user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    rows = db.scalars(select(ApiToken).where(ApiToken.user_id == user.id).order_by(ApiToken.created_at.desc()))
    return {"items": [token_out(t) for t in rows]}


class TokenIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    scopes: list[Literal["read", "control", "write"]] = Field(min_length=1)
    days: Literal[30, 90, 365] = 90


@router.post("/me/tokens", status_code=201)
def make_token(body: TokenIn, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """A new token: {"token": shown this once, ...the listing}."""
    if db.scalar(select(func.count()).select_from(ApiToken).where(ApiToken.user_id == user.id)) >= TOKENS_MAX:
        raise api_error(409, "token_limit")
    token, hashed = make_api_token()
    scopes = sorted(set(body.scopes) | {"read"})  # what can do anything can look
    row = ApiToken(
        user_id=user.id, name=body.name, token_hash=hashed, prefix=token[: len(TOKEN_PREFIX) + 6],
        scopes=scopes, expires_at=now() + timedelta(days=body.days),
    )
    db.add(row)
    db.commit()
    return {**token_out(row), "token": token}


@router.delete("/me/tokens/{token_id}", status_code=204)
def revoke_token(token_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    row = db.get(ApiToken, token_id)
    if row is None or row.user_id != user.id:
        raise api_error(404, "not_found")
    db.delete(row)
    db.commit()

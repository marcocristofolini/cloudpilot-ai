"""Demo identity. NOT production authentication.

`Authorization: Bearer demo:<username>` selects a seeded demo user. This module is the single
seam where OIDC token validation would replace the demo lookup.
"""

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Team, User


def user_by_name(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username))


def current_user(
    authorization: str = Header(default=""), db: Session = Depends(get_db)
) -> User:
    if get_settings().auth_mode != "demo":
        raise HTTPException(501, "only AUTH_MODE=demo is implemented; OIDC is a planned phase")
    if not authorization.startswith("Bearer demo:"):
        raise HTTPException(401, "missing demo credentials (Authorization: Bearer demo:<user>)")
    user = user_by_name(db, authorization.removeprefix("Bearer demo:").strip())
    if user is None:
        raise HTTPException(401, "unknown demo user")
    return user


def team_of(db: Session, user: User) -> Team:
    return db.get(Team, user.team_id)  # type: ignore[return-value]

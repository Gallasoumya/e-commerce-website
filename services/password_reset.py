import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import PasswordResetToken, User
from app.security import hash_password


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_reset_token(db: Session, email: str) -> str | None:
    user = db.scalar(select(User).where(User.email == email.lower(), User.is_active))
    if user is None:
        return None
    token = secrets.token_urlsafe(32)
    db.add(PasswordResetToken(
        user_id=user.id,
        token_hash=_hash(token),
        expires_at=_now() + timedelta(minutes=30),
    ))
    db.commit()
    return token


def reset_password(db: Session, token: str, new_password: str) -> bool:
    query = select(PasswordResetToken).where(
        PasswordResetToken.token_hash == _hash(token)
    ).with_for_update()
    row = db.scalar(query)
    if row is None or row.used_at or row.expires_at < _now():
        return False

        user = db.get(User, row.user_id)
    user.password_hash = hash_password(new_password)
    user.password_changed_at = _now()  # signs out every old session
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == row.user_id,
               PasswordResetToken.used_at.is_(None))
        .values(used_at=_now())
    )
    db.commit()
    return True
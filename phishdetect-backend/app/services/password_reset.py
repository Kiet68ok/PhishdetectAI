"""Secure password recovery without account enumeration or raw-token storage."""
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.email import EmailDeliveryError, send_password_reset_email
from app.core.security import hash_password
from app.models.enums import UserStatus
from app.models.password_reset import PasswordResetToken
from app.models.user import AuthSession, User

logger = logging.getLogger("phishdetect.password_reset")


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


async def issue_password_reset(db: AsyncSession, user: User) -> bool:
    """Create a single-use token and send it before invalidating older links.

    Caller holds the user row lock and commits or rolls back. If SMTP rejects
    the message, the unusable new row is revoked and earlier working links are
    intentionally left intact.
    """
    raw = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    row = PasswordResetToken(
        user_id=user.id,
        token_hash=token_digest(raw),
        expires_at=now + timedelta(seconds=settings.RESET_PASSWORD_TOKEN_TTL_SECONDS),
    )
    db.add(row)
    await db.flush()
    try:
        await send_password_reset_email(user.email, user.username, raw)
    except EmailDeliveryError as exc:
        row.revoked_at = now
        logger.warning("Password-reset email was not accepted by the configured transport (reason=%s).", exc.reason_code)
        return False

    # A newer link accepted by SMTP supersedes every active older link.
    await db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.id != row.id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    return True


async def deliver_password_reset(email: str) -> None:
    """Background delivery with a uniform public response for every email."""
    try:
        async with AsyncSessionLocal() as db:
            user = (
                await db.execute(
                    select(User)
                    .where(func.lower(User.email) == email.lower())
                    .with_for_update()
                )
            ).scalar_one_or_none()
            # Google-only accounts intentionally cannot obtain a password through
            # this route. The caller receives the same response in all cases.
            if user is not None and user.status == UserStatus.active and user.has_password:
                await issue_password_reset(db, user)
                await db.commit()
    except Exception as exc:
        # No recipient, token, provider response, or exception text in logs.
        logger.warning("Password-reset delivery could not be completed (%s).", type(exc).__name__)


def invalid_reset_link() -> HTTPException:
    return HTTPException(400, "Liên kết đặt lại mật khẩu không hợp lệ, đã hết hạn hoặc đã được sử dụng.")


async def consume_password_reset(db: AsyncSession, token: str, new_password: str) -> User:
    """Atomically change password, consume token, and revoke refresh sessions.

    Refresh sessions are revoked. Existing access JWTs also stop working because
    authenticated requests check the associated session's revocation status.
    """
    hashed = token_digest(token)
    # Preserve lock order with issuance: user first, then token. The first read
    # is not a decision and avoids a deadlock with a concurrent resend.
    user_id = (
        await db.execute(select(PasswordResetToken.user_id).where(PasswordResetToken.token_hash == hashed))
    ).scalar_one_or_none()
    if user_id is None:
        raise invalid_reset_link()

    user = await db.get(User, user_id, with_for_update=True, populate_existing=True)
    row = (
        await db.execute(
            select(PasswordResetToken)
            .where(PasswordResetToken.token_hash == hashed)
            .with_for_update()
        )
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if (
        user is None
        or row is None
        or row.user_id != user.id
        or row.used_at is not None
        or row.revoked_at is not None
        or row.expires_at <= now
        or user.status != UserStatus.active
        or not user.has_password
    ):
        raise invalid_reset_link()

    user.password_hash = hash_password(new_password)
    row.used_at = now
    await db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.id != row.id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    await db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    return user

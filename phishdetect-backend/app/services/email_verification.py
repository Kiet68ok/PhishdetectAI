import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.email import EmailDeliveryError, send_verification_email
from app.core.database import AsyncSessionLocal
from app.models.email_verification import EmailVerificationToken
from app.models.enums import UserStatus
from app.models.user import User

logger = logging.getLogger("phishdetect.email")


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


async def deliver_resend(email: str) -> None:
    try:
        async with AsyncSessionLocal() as db:
            user = (await db.execute(select(User).where(func.lower(User.email) == email.lower())
                                     .with_for_update())).scalar_one_or_none()
            if user is not None and user.status == UserStatus.pending:
                await issue_verification(db, user)
                await db.commit()
    except Exception as exc:
        # A 202 response only acknowledges the request, never promises delivery.
        # Do not put SQL parameters, tokens, recipients or provider replies into logs.
        logger.warning("Verification resend could not be completed (%s).", type(exc).__name__)


async def issue_verification(db: AsyncSession, user: User) -> bool:
    """Caller holds the user lock (or is creating it). Commit in caller.

    SMTP failure leaves older links usable; only the failed new token is revoked.
    All tokens for the account are revoked after successful verification.
    """
    raw = secrets.token_urlsafe(32)
    row = EmailVerificationToken(
        user_id=user.id, 
        token_hash=token_digest(raw),
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=settings.VERIFICATION_TOKEN_TTL_SECONDS)
    )
    db.add(row)
    await db.flush()
    try:
        await send_verification_email(user.email, user.username, raw)
        # 🟢 Thêm log khi gửi email thành công
        logger.info("Verification email successfully sent to %s (user_id=%s).", user.email, user.id)
    except EmailDeliveryError as exc:
        row.revoked_at = datetime.now(timezone.utc)
        # 🔴 Log khi gửi email thất bại (đã có sẵn)
        logger.warning("Verification email was not accepted by the configured transport for %s (reason=%s).", user.email, exc.reason_code)
        return False
    return True


async def consume_verification(db: AsyncSession, token: str) -> None:
    hashed = token_digest(token)
    user_id = (await db.execute(select(EmailVerificationToken.user_id).where(
        EmailVerificationToken.token_hash == hashed))).scalar_one_or_none()
    if user_id is None:
        raise HTTPException(400, "Liên kết xác minh không hợp lệ. Hãy yêu cầu gửi lại email.")
    # Lock user before token: resend and concurrent verification use the same order.
    user = await db.get(User, user_id, with_for_update=True, populate_existing=True)
    row = (await db.execute(select(EmailVerificationToken).where(
        EmailVerificationToken.token_hash == hashed).with_for_update())).scalar_one()
    now = datetime.now(timezone.utc)
    if row.used_at is not None:
        raise HTTPException(409, "Liên kết này đã được sử dụng. Bạn có thể đăng nhập.")
    if row.revoked_at is not None:
        raise HTTPException(400, "Liên kết không còn hiệu lực. Hãy yêu cầu gửi lại email.")
    if row.expires_at <= now:
        raise HTTPException(410, "Liên kết đã hết hạn. Hãy yêu cầu gửi lại email xác minh.")
    if user is None or user.status not in (UserStatus.pending, UserStatus.active):
        raise HTTPException(403, "Tài khoản không thể được kích hoạt. Vui lòng liên hệ quản trị viên.")
    row.used_at = now
    user.email_verified_at = user.email_verified_at or now
    user.email_verified_via = user.email_verified_via or "email_link"
    user.status = UserStatus.active
    await db.execute(update(EmailVerificationToken).where(
        EmailVerificationToken.user_id == user_id, EmailVerificationToken.id != row.id,
        EmailVerificationToken.used_at.is_(None), EmailVerificationToken.revoked_at.is_(None),
    ).values(revoked_at=now))
    await db.commit()

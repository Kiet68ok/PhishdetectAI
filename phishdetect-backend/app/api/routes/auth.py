import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.api.deps import get_client_ip, get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.models.enums import UserStatus
from app.models.user import AuthSession, User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
    RegistrationOut,
    EmailRequest,
    ForgotPasswordMessage,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
    VerificationMessage,
)
from app.services.audit_service import write_audit_log
from app.services.auth_rate_limit import enforce_auth_limit, enforce_auth_email_limit
from app.services.email_verification import consume_verification, deliver_resend, issue_verification
from app.services.password_reset import consume_password_reset, deliver_password_reset

router = APIRouter(prefix="/api/auth", tags=["auth"])

REFRESH_TOKEN_EXPIRE_DAYS = 30


def _hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def func_lower_eq(column, value: str):
    return func.lower(column) == value.lower()


async def _get_user_by_email(db: AsyncSession, email: str) -> User | None:
    stmt = select(User).where(func_lower_eq(User.email, email))
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


@router.post("/register", response_model=RegistrationOut, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, request: Request, db: AsyncSession = Depends(get_db)):
    await enforce_auth_limit(request, "register", payload.email, reserve_email=False)
    existing_email = await _get_user_by_email(db, payload.email)
    if existing_email:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")

    stmt = select(User).where(func_lower_eq(User.username, payload.username))
    if (await db.execute(stmt)).scalar_one_or_none():
        raise HTTPException(status.HTTP_409_CONFLICT, "Username is already taken")

    user = User(
        email=payload.email,
        username=payload.username,
        password_hash=hash_password(payload.password),
        status=UserStatus.pending,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Email or username is already registered") from None

    await enforce_auth_email_limit(payload.email)
    sent = await issue_verification(db, user)

    await write_audit_log(
        db,
        actor_user_id=user.id,
        action="user_register",
        resource_type="user",
        resource_id=str(user.id),
        client_ip=get_client_ip(request),
    )
    await db.commit()
    await db.refresh(user)
    return RegistrationOut(**UserOut.model_validate(user).model_dump(),
        delivery_status="sent" if sent else "failed",
        resend_after_seconds=settings.VERIFICATION_COOLDOWN_SECONDS)


@router.post("/verify-email", response_model=VerificationMessage)
async def verify_email(payload: VerifyEmailRequest, request: Request, db: AsyncSession = Depends(get_db)):
    await enforce_auth_limit(request, "verify")
    await consume_verification(db, payload.token)
    return VerificationMessage(message="Xác minh email thành công. Bạn có thể đăng nhập.")


@router.post("/resend-verification", response_model=VerificationMessage, status_code=202)
async def resend_verification(payload: EmailRequest, request: Request, background_tasks: BackgroundTasks):
    await enforce_auth_limit(request, "resend", payload.email)
    background_tasks.add_task(deliver_resend, payload.email)
    return VerificationMessage(
        message="Yêu cầu đã được tiếp nhận. Nếu tài khoản đang chờ xác minh và dịch vụ gửi thư khả dụng, bạn sẽ nhận được email. Hãy kiểm tra cả thư mục Spam.",
        resend_after_seconds=settings.VERIFICATION_COOLDOWN_SECONDS,
    )


@router.post("/forgot-password", response_model=ForgotPasswordMessage, status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    background_tasks: BackgroundTasks,
):
    """Accept recovery requests without disclosing account/provider state."""
    await enforce_auth_limit(request, "forgot_password", payload.email, namespace="password_reset")
    background_tasks.add_task(deliver_password_reset, payload.email)
    return ForgotPasswordMessage(
        message=(
            "Nếu email đã được đăng ký bằng mật khẩu PhishDetect và dịch vụ gửi thư khả dụng, "
            "chúng tôi sẽ gửi hướng dẫn đặt lại mật khẩu."
        ),
        retry_after_seconds=settings.VERIFICATION_COOLDOWN_SECONDS,
    )


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    user = await consume_password_reset(db, payload.token, payload.new_password)
    await write_audit_log(
        db,
        actor_user_id=user.id,
        action="password_reset",
        resource_type="user",
        resource_id=str(user.id),
        client_ip=get_client_ip(request),
    )
    await db.commit()


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    user = await _get_user_by_email(db, payload.email)
    if not user or not verify_password(payload.password, user.password_hash):
        await write_audit_log(
            db, actor_user_id=None, action="user_login", outcome="failure", client_ip=get_client_ip(request)
        )
        await db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    if user.status != UserStatus.active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Account is {user.status.value}")

    refresh_token = secrets.token_urlsafe(48)
    session = AuthSession(
        user_id=user.id,
        refresh_token_hash=_hash_refresh_token(refresh_token),
        expires_at=datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(session)
    await db.flush()
    access_token = create_access_token(user.id, user.role.value, session.id)

    await write_audit_log(
        db, actor_user_id=user.id, action="user_login", resource_type="user",
        resource_id=str(user.id), client_ip=get_client_ip(request),
    )
    await db.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_hours=settings.ACCESS_TOKEN_EXPIRE_HOURS,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(payload: RefreshRequest, db: AsyncSession = Depends(get_db)):
    """Lets the frontend restore a session after a page reload without
    forcing the person to log in again, as long as the refresh token
    (kept in localStorage) is still valid and not revoked."""
    token_hash = _hash_refresh_token(payload.refresh_token)
    stmt = select(AuthSession).where(AuthSession.refresh_token_hash == token_hash)
    session = (await db.execute(stmt)).scalar_one_or_none()

    if (
        session is None
        or session.revoked_at is not None
        or session.expires_at <= datetime.now(timezone.utc)
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh token is invalid, expired, or revoked")

    user = await db.get(User, session.user_id)
    if user is None or user.status != UserStatus.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account is not active")

    access_token = create_access_token(user.id, user.role.value, session.id)
    return TokenResponse(
        access_token=access_token,
        refresh_token=payload.refresh_token,  # not rotated in this pass
        expires_in_hours=settings.ACCESS_TOKEN_EXPIRE_HOURS,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    payload: LogoutRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    token_hash = _hash_refresh_token(payload.refresh_token)
    stmt = select(AuthSession).where(
        AuthSession.refresh_token_hash == token_hash, AuthSession.user_id == current_user.id
    )
    session = (await db.execute(stmt)).scalar_one_or_none()
    if session and session.revoked_at is None:
        session.revoked_at = datetime.now(timezone.utc)

    await write_audit_log(
        db, actor_user_id=current_user.id, action="user_logout",
        resource_type="user", resource_id=str(current_user.id), client_ip=get_client_ip(request),
    )
    await db.commit()


@router.get("/me", response_model=UserOut)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.put("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")

    current_user.password_hash = hash_password(payload.new_password)

    # Đổi mật khẩu thì các phiên đăng nhập khác (máy khác, tab bị lộ token...) phải bị thu hồi.
    # Riêng phiên đang dùng (keep_refresh_token) được giữ lại để người dùng không bị đá ra.
    keep_hash = _hash_refresh_token(payload.keep_refresh_token) if payload.keep_refresh_token else None
    now = datetime.now(timezone.utc)
    active_sessions = await db.execute(
        select(AuthSession).where(AuthSession.user_id == current_user.id, AuthSession.revoked_at.is_(None))
    )
    for session in active_sessions.scalars().all():
        if session.refresh_token_hash != keep_hash:
            session.revoked_at = now

    await write_audit_log(
        db, actor_user_id=current_user.id, action="password_change",
        resource_type="user", resource_id=str(current_user.id), client_ip=get_client_ip(request),
    )
    await db.commit()

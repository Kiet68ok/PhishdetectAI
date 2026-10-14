import ipaddress
from datetime import datetime, timezone
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_token
from app.models.enums import UserRole, UserStatus
from app.models.user import AuthSession, User

_bearer = HTTPBearer(auto_error=False)


def _valid_ip_or_none(value: str | None) -> str | None:
    """Trả về chuỗi IP nếu hợp lệ, ngược lại trả None.
    Cột client_ip trong DB có kiểu INET — ghi chuỗi rác như "unknown" vào là PostgreSQL báo lỗi 500."""
    if not value:
        return None
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def get_client_ip(request: Request) -> str | None:
    """Lấy IP của client (giống req.ip trong Express).

    Header X-Forwarded-For do client tự gửi được, nên chỉ tin nó khi app chạy sau
    một reverse proxy thật (TRUST_PROXY_HEADERS=true). Nếu tin bừa, người dùng có thể
    đổi header mỗi lần gửi để né rate limit, hoặc gửi giá trị rác làm lỗi 500.
    """
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            forwarded_ip = _valid_ip_or_none(forwarded.split(",")[0])
            if forwarded_ip:
                return forwarded_ip
    return _valid_ip_or_none(request.client.host if request.client else None)


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
    request: Request = None,
) -> User | None:
    """Guest-friendly only when no Bearer token is supplied; invalid sessions fail.
    Used by endpoints Guests may call (UC06/UC07/UC08)."""
    if credentials is None:
        if request is not None and "authorization" in request.headers:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid authorization header. Please sign in again.")
        return None
    payload = decode_token(credentials.credentials)
    if not payload or payload.get("purpose") != "access":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired. Please sign in again.")
    try:
        user_id = UUID(payload["sub"])
        session_id = UUID(payload["sid"])
    except (KeyError, ValueError, TypeError, AttributeError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired. Please sign in again.")
    session = await db.get(AuthSession, session_id)
    if (session is None or session.user_id != user_id or session.revoked_at is not None
            or session.expires_at <= datetime.now(timezone.utc)):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired. Please sign in again.")
    user = await db.get(User, user_id)
    if user is None or user.status != UserStatus.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account is not active")
    return user


async def get_current_user(
    user: User | None = Depends(get_optional_user),
) -> User:
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    return user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return user

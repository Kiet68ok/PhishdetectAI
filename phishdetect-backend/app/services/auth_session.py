"""Shared issuance only; existing refresh lifetime, storage and revocation stay unchanged."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from app.api.deps import get_client_ip
from app.core.config import settings
from app.core.security import create_access_token
from app.models.user import AuthSession
from app.schemas.auth import TokenResponse
from app.services.audit_service import write_audit_log


async def issue_session(db, user, request, action="user_login") -> TokenResponse:
    refresh_token = secrets.token_urlsafe(48)
    session = AuthSession(user_id=user.id,
        refresh_token_hash=hashlib.sha256(refresh_token.encode("utf-8")).hexdigest(),
        expires_at=datetime.now(timezone.utc) + timedelta(days=30))
    db.add(session)
    await db.flush()
    access_token = create_access_token(user.id, user.role.value, session.id)
    await write_audit_log(db, actor_user_id=user.id, action=action, resource_type="user",
                         resource_id=str(user.id), client_ip=get_client_ip(request))
    await db.commit()
    return TokenResponse(access_token=access_token, refresh_token=refresh_token,
                         expires_in_hours=settings.ACCESS_TOKEN_EXPIRE_HOURS)

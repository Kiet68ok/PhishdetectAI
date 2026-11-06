"""Transactional Google identity resolution. Email equality never grants account access."""
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth_identity import AuthIdentity
from app.models.enums import UserRole, UserStatus
from app.models.user import AuthSession, User
from app.services.google_oauth import OAuthFailure


async def active_link_user(db: AsyncSession, link: dict) -> User:
    # User before session matches password-change lock order and avoids a deadlock.
    # Logout/status changes invalidate a pending link.
    user = await db.get(User, UUID(link["uid"]), with_for_update=True, populate_existing=True)
    if not user or user.status != UserStatus.active or not user.password_hash:
        raise OAuthFailure("account_unavailable")
    session = await db.get(AuthSession, UUID(link["sid"]), with_for_update=True, populate_existing=True)
    if (not session or str(session.user_id) != link["uid"] or session.revoked_at is not None
            or session.expires_at <= datetime.now(timezone.utc)):
        raise OAuthFailure("reauth_required")
    return user


async def resolve_identity(db: AsyncSession, identity: dict, link: dict | None) -> User:
    # An identity row cannot be locked before it exists.  Serialize only
    # callbacks for the same provider subject so that concurrent first logins
    # see the committed identity rather than racing the unique constraint.
    # PostgreSQL is the supported production/test database for this service.
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {
        "key": "google:" + identity["sub"],
    })
    stmt = select(AuthIdentity).where(AuthIdentity.provider == "google", AuthIdentity.provider_subject == identity["sub"])
    try:
        linked_user = await active_link_user(db, link) if link else None
        existing = (await db.execute(stmt)).scalar_one_or_none()
        if existing:
            if link and existing.user_id != linked_user.id:
                raise OAuthFailure("identity_in_use")
            user = linked_user or await db.get(User, existing.user_id, with_for_update=True, populate_existing=True)
            if not user or user.status != UserStatus.active:
                raise OAuthFailure("account_unavailable")
            return user
        email_owner = (await db.execute(select(User).where(func.lower(User.email) == identity["email"]))).scalar_one_or_none()
        if link:
            if email_owner and email_owner.id != linked_user.id:
                raise OAuthFailure("email_exists")
            if (await db.execute(select(AuthIdentity.id).where(AuthIdentity.user_id == linked_user.id,
                     AuthIdentity.provider == "google"))).first():
                raise OAuthFailure("already_linked")
            user = linked_user  # Never replace email, password, verification status or role.
        else:
            if email_owner:
                raise OAuthFailure("email_exists")
            user = User(email=identity["email"], username="google_" + uuid4().hex,
                password_hash=None, role=UserRole.user, status=UserStatus.active,
                email_verified_at=datetime.now(timezone.utc), email_verified_via="google")
            db.add(user)
            await db.flush()
        db.add(AuthIdentity(user_id=user.id, provider="google", provider_subject=identity["sub"],
                            provider_email_snapshot=identity["email"]))
        await db.flush()
        return user
    except IntegrityError:
        # Unique constraints remain the final safety boundary (for example if
        # data was inserted outside this code path).  The callback maps it to a
        # safe generic OAuth result without leaking account information.
        await db.rollback()
        raise OAuthFailure("account_conflict") from None

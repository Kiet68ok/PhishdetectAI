from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import MetaData, text

from app.core.config import settings

# async_database_url tự chuyển link Neon/Render sang dạng asyncpg (xem config.py)
engine = create_async_engine(settings.async_database_url, echo=False, pool_pre_ping=True)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Shared declarative base for every ORM model."""


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    """Create all tables. Fine for a capstone project; swap for Alembic
    migrations if the schema needs to evolve after data exists."""
    # Import models so they are registered on Base.metadata before create_all.
    from app.models import (  # noqa: F401
        audit,
        feedback,
        scan,
        shap,
        threat,
        user,
        password_reset,
    )

    async with engine.begin() as conn:
        # The email verification table requires an explicitly approved Alembic migration.
        # Importing the auth router must never silently migrate an existing database.
        def create_legacy_tables(sync):
            legacy = MetaData()
            for table in Base.metadata.sorted_tables:
                if table.name not in {"email_verification_tokens", "auth_identities"}:
                    table.to_metadata(legacy)
            # A fresh installation starts at the legacy shape; only Alembic may add auth schema.
            users = legacy.tables["users"]
            if "email_verified_via" in users.c:
                users._columns.remove(users.c.email_verified_via)
            users.c.password_hash.nullable = False
            legacy.create_all(sync)
        await conn.run_sync(create_legacy_tables)
    # Additive, idempotent upgrade for existing PostgreSQL installations.
    # Commit the enum addition before any request can use the new value.
    async with engine.begin() as conn:
        await conn.execute(text("ALTER TYPE result_label ADD VALUE IF NOT EXISTS 'malicious'"))
    # Legacy feed rows cannot recover the case lost by the old normalizer.
    # Retain them as v1; the scheduler reimports original URLs into v2.
    async with engine.begin() as conn:
        await conn.execute(text(
            "ALTER TABLE threat_indicators ADD COLUMN IF NOT EXISTS "
            "normalization_version INTEGER NOT NULL DEFAULT 1"
        ))
        await conn.execute(text(
            "ALTER TABLE threat_feed_sync_runs ADD COLUMN IF NOT EXISTS "
            "normalization_version INTEGER NOT NULL DEFAULT 1"
        ))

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
    """Create all tables and columns dynamically without filtering out auth tables/columns."""
    # Import models so they are registered on Base.metadata before create_all.
    from app.models import (  # noqa: F401
        audit,
        feedback,
        scan,
        shap,
        threat,
        user,
        password_reset,
        auth_identity,       # Đảm bảo bạn có import các model auth nếu có file riêng
        email_verification,  # (Hoặc tuỳ theo tên file mô hình trong app/models/ của bạn)
    )

    async with engine.begin() as conn:
        def create_all_tables(sync):
            # Dùng trực tiếp Base.metadata để tạo tất cả các bảng được định nghĩa trong mô hình ORM,
            # không bỏ sót bảng nào và không xóa cột nào.
            Base.metadata.create_all(sync)
            
        await conn.run_sync(create_all_tables)

    # Additive, idempotent upgrade for existing PostgreSQL installations.
    async with engine.begin() as conn:
        await conn.execute(text("ALTER TYPE result_label ADD VALUE IF NOT EXISTS 'malicious'"))

    async with engine.begin() as conn:
        await conn.execute(text(
            "ALTER TABLE threat_indicators ADD COLUMN IF NOT EXISTS "
            "normalization_version INTEGER NOT NULL DEFAULT 1"
        ))
        await conn.execute(text(
            "ALTER TABLE threat_feed_sync_runs ADD COLUMN IF NOT EXISTS "
            "normalization_version INTEGER NOT NULL DEFAULT 1"
        ))
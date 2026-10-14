import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.enums import SyncRunStatus, ThreatFeedSource


class ThreatFeedSyncRun(Base):
    __tablename__ = "threat_feed_sync_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source: Mapped[ThreatFeedSource] = mapped_column(Enum(ThreatFeedSource, name="threat_feed_source"), nullable=False)
    status: Mapped[SyncRunStatus] = mapped_column(Enum(SyncRunStatus, name="sync_run_status"), nullable=False)
    records_received: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_upserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    normalization_version: Mapped[int] = mapped_column(Integer, nullable=False, default=2, server_default="1")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ThreatIndicator(Base):
    __tablename__ = "threat_indicators"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sync_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("threat_feed_sync_runs.id", ondelete="CASCADE"), nullable=False
    )
    source: Mapped[ThreatFeedSource] = mapped_column(Enum(ThreatFeedSource, name="threat_feed_source"), nullable=False)
    normalized_url: Mapped[str] = mapped_column(Text, nullable=False)
    url_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # SHA-256 hex
    normalization_version: Mapped[int] = mapped_column(Integer, nullable=False, default=2, server_default="1")
    external_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("source", "url_hash", name="uq_threat_indicator_source_hash"),
        Index(
            "ix_threat_indicators_active_hash",
            "url_hash",
            postgresql_where=text("is_active = true"),  # partial index, BR-04 lookup path
        ),
    )

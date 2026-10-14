import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import INET, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.enums import DetectionMethod, ResultLabel, RiskLevel, ScanSource, ScanType


class ScanHistory(Base):
    __tablename__ = "scan_history"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # null = guest scan. ON DELETE SET NULL: deleting a user preserves the
    # scan as operational evidence instead of losing it (SRS Integrity rules).
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    scan_type: Mapped[ScanType] = mapped_column(Enum(ScanType, name="scan_type"), nullable=False)
    source: Mapped[ScanSource] = mapped_column(Enum(ScanSource, name="scan_source"), nullable=False)
    input_data: Mapped[str] = mapped_column(Text, nullable=False)  # sensitive: encrypt at rest in production
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # SHA-256 hex
    result_label: Mapped[ResultLabel] = mapped_column(Enum(ResultLabel, name="result_label"), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Numeric(7, 6), nullable=False)
    risk_level: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel, name="risk_level"), nullable=False)
    detection_method: Mapped[DetectionMethod] = mapped_column(
        Enum(DetectionMethod, name="detection_method"), nullable=False
    )
    model_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    client_ip: Mapped[str | None] = mapped_column(INET, nullable=True)
    processing_time_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("confidence_score >= 0 AND confidence_score <= 1", name="ck_scan_confidence_range"),
        CheckConstraint("processing_time_ms >= 0", name="ck_scan_processing_time_nonneg"),
        Index("ix_scan_history_user_created", "user_id", "created_at"),
        Index("ix_scan_history_type_label_created", "scan_type", "result_label", "created_at"),
        Index("ix_scan_history_input_hash", "input_hash"),
    )

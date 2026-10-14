from datetime import datetime
from uuid import UUID as PyUUID

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.enums import ShapStatus


class ShapExplanation(Base):
    __tablename__ = "shap_explanations"

    # scan_id is BOTH the primary key and the FK -> scan_history.id (at most
    # one explanation per scan, per SRS ERD). ON DELETE CASCADE: deleting a
    # scan removes its explanation too (SRS Integrity rules).
    scan_id: Mapped[PyUUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scan_history.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[ShapStatus] = mapped_column(
        Enum(ShapStatus, name="shap_status"), nullable=False, default=ShapStatus.pending
    )
    explainer_type: Mapped[str | None] = mapped_column(String(50), nullable=True)  # TreeExplainer, DeepExplainer...
    explanation_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

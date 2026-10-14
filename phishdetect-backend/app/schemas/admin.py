from datetime import datetime

from pydantic import BaseModel, Field


class AdminStatsOut(BaseModel):
    """Backs UC22/UC23 (Admin Dashboard + System Statistics).

    Every field here is computed from real rows in scan_history /
    user_feedbacks; inference is delegated to the connected C3 services.
    """

    scans_last_24h: int
    phishing_detected_rate_pct: float
    cache_hit_ratio_pct: float
    mean_processing_time_ms: float
    pending_feedback_count: int
    harmful_detected_rate_pct: float = 0
    verdict_counts: dict[str, int] = Field(default_factory=dict)
    method_counts: dict[str, int] = Field(default_factory=dict)


class AuditLogOut(BaseModel):
    id: int
    actor_user_id: str | None
    action: str
    resource_type: str | None
    resource_id: str | None
    outcome: str
    client_ip: str | None
    created_at: datetime
    metadata_json: dict | None

    model_config = {"from_attributes": True}

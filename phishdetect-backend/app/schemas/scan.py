from datetime import datetime
from uuid import UUID
from typing import Literal
import ipaddress
import re

from pydantic import BaseModel, Field, field_validator, model_validator
from urllib.parse import urlsplit

from app.models.enums import DetectionMethod, ResultLabel, RiskLevel, ScanType, ShapStatus


class URLScanRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048)

    @field_validator("url")
    @classmethod
    def valid_url(cls, value: str) -> str:
        try:
            value.encode("utf-8")
        except UnicodeError:
            raise ValueError("URL must contain valid Unicode text") from None
        value = value.strip()
        if not value or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value) or "\\" in value:
            raise ValueError("Enter a valid HTTP or HTTPS URL without spaces")
        if "://" not in value:
            value = "https://" + value
        if len(value) > 2048:
            raise ValueError("URL must be at most 2048 characters including the scheme")
        try:
            parsed = urlsplit(value)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                raise ValueError()
            if parsed.port == 0 or parsed.username is not None or parsed.password is not None:
                raise ValueError()
            host = parsed.hostname
            try:
                ipaddress.ip_address(host)
            except ValueError:
                host = host.rstrip(".").encode("idna").decode("ascii")
                if len(host) > 253 or any(not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label) for label in host.split(".")):
                    raise ValueError()
        except ValueError:
            raise ValueError("Enter a valid HTTP or HTTPS URL with a valid port")
        return value


class EmailScanRequest(BaseModel):
    subject: str = Field(default="", max_length=998)  # RFC 5322 practical subject limit
    body: str = Field(default="", max_length=100000)
    sender: str = Field(default="", max_length=998)
    raw: str | None = Field(default=None, max_length=5 * 1024 * 1024)
    model: Literal["c3-ft", "c3"] | None = None

    @model_validator(mode="after")
    def non_empty_email(self):
        try:
            for value in (self.subject, self.body, self.sender, self.raw or ""):
                value.encode("utf-8")
        except UnicodeError:
            raise ValueError("Email must contain valid Unicode text") from None
        if any("\x00" in value for value in (self.subject, self.body, self.sender, self.raw or "")):
            raise ValueError("Email text must not contain null bytes; use .eml upload for binary MIME content")
        if not (self.raw and self.raw.strip()) and not self.body.strip():
            raise ValueError("Email body cannot be empty")
        if self.raw is not None and not self.raw.strip():
            self.raw = None
        return self


class ScanResultOut(BaseModel):
    model_config = {"protected_namespaces": ()}  # allow a field literally named model_version

    scan_id: UUID
    scan_type: ScanType
    result_label: ResultLabel
    confidence_score: float
    risk_level: RiskLevel
    detection_method: DetectionMethod
    model_version: str | None
    processing_time_ms: int
    created_at: datetime
    shap_status: ShapStatus
    input_data: str | None = None
    can_feedback: bool = False
    # True nếu người dùng hiện tại đã gửi feedback cho lượt quét này (frontend ẩn nút báo cáo).
    has_feedback: bool = False
    # Extension guest responses may include redacted, model-returned explanation fields.
    analysis: dict | None = None
    guest_share_token: str | None = None


class GuestScanViewRequest(BaseModel):
    token: str = Field(..., min_length=20, max_length=4096)


class GuestScanViewOut(BaseModel):
    model_config = {"protected_namespaces": ()}

    scan_id: UUID
    scan_type: ScanType
    result_label: ResultLabel
    confidence_score: float
    risk_level: RiskLevel
    detection_method: DetectionMethod
    model_version: str | None
    processing_time_ms: int
    created_at: datetime
    analysis: dict | None = None


class ShapExplanationOut(BaseModel):
    scan_id: UUID
    status: ShapStatus
    explainer_type: str | None
    explanation_data: dict | None
    error_message: str | None
    completed_at: datetime | None


class ScanHistoryItemOut(BaseModel):
    model_version: str | None = None
    id: UUID
    scan_type: ScanType
    source: str
    result_label: ResultLabel
    confidence_score: float
    risk_level: RiskLevel
    detection_method: DetectionMethod
    processing_time_ms: int
    created_at: datetime
    # Preview only; full input_data is available via the scan detail endpoint.
    input_preview: str

    model_config = {"from_attributes": True, "protected_namespaces": ()}


class ScanHistoryPage(BaseModel):
    items: list[ScanHistoryItemOut]
    total: int
    page: int
    page_size: int


class BulkDeleteRequest(BaseModel):
    scan_ids: list[UUID] = Field(..., min_length=1, max_length=200)

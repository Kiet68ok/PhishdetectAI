"""HTTP adapter for the unchanged C3 URL learner exposed by the SE wrapper."""
from typing import Literal

from fastapi import HTTPException
from pydantic import Field, ValidationError, model_validator

from app.core.config import settings
from app.services.c3_service import StrictPayload, request_c3


class Factor(StrictPayload):
    feature: str
    shap_value: float


class Details(StrictPayload):
    provider: Literal["c3_url"]
    score_kind: Literal["url_channel_score"]
    scope: Literal["url_channel"]
    calibrated: Literal[False]
    fetches_url: Literal[False]
    threshold: float = Field(gt=0, lt=1)
    model: str
    model_revision: str = Field(max_length=30, pattern=r"^[A-Za-z0-9._-]+$")
    # Older C3 deployments can still predict, but their responses cannot be cached.
    inference_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    note: str
    features: dict[str, float]
    top_factors: list[Factor]
    base_value: float
    explanation_units: str


class URLPrediction(StrictPayload):
    url: str
    is_phishing: bool
    risk_score: float = Field(ge=0, le=1)
    details: Details

    @model_validator(mode="after")
    def consistent(self):
        if self.is_phishing != (self.risk_score >= self.details.threshold):
            raise ValueError("Prediction does not agree with its decision threshold")
        return self


async def predict_url(url: str):
    data = await request_c3("POST", "/api/v1/scan", json={"url": url})
    try:
        parsed = URLPrediction.model_validate(data)
        if parsed.url != url:
            raise ValueError("Unexpected URL in response")
        if settings.C3_MODEL_REVISION != "unversioned" and parsed.details.model_revision != settings.C3_MODEL_REVISION:
            raise ValueError("Model revision does not match backend configuration")
        return parsed.model_dump()
    except (ValueError, ValidationError):
        raise HTTPException(502, "URL model returned an invalid prediction or unexpected version. No scan was saved.") from None


def public_analysis(prediction: dict):
    details = prediction["details"]
    # Feature explanations stay behind scan ownership checks, like email SHAP.
    return {**{k: v for k, v in details.items() if k not in {"features", "top_factors", "base_value"}},
            "url": prediction["url"], "is_phishing": prediction["is_phishing"], "risk_score": prediction["risk_score"]}


class RuntimeInfo(StrictPayload):
    status: Literal["ready"]
    provider: Literal["c3_url"]
    model_revision: str = Field(max_length=30, pattern=r"^[A-Za-z0-9._-]+$")
    threshold: float = Field(gt=0, lt=1)
    inference_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


async def runtime_info() -> RuntimeInfo:
    data = await request_c3("GET", "/api/v1/url-info", timeout=5)
    try:
        info = RuntimeInfo.model_validate(data)
        if settings.C3_MODEL_REVISION != "unversioned" and info.model_revision != settings.C3_MODEL_REVISION:
            raise ValueError("Unexpected model revision")
        return info
    except (ValueError, ValidationError):
        raise HTTPException(502, "URL model information is incomplete or has an unexpected version.") from None


async def connection_status():
    base = {"provider": settings.URL_PROVIDER, "default_model": "c3-url"}
    if not settings.C3_BASE_URL.strip():
        return {**base, "status": "not_configured", "message": "URL model is not connected."}
    try:
        info = await runtime_info()
        return {**base, **info.model_dump(), "message": "C3 XGBoost URL channel is connected. Analysis does not visit the URL."}
    except HTTPException as exc:
        return {**base, "status": "unavailable", "message": exc.detail}

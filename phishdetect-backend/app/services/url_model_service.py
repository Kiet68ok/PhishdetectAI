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


async def connection_status():
    base = {"provider": settings.URL_PROVIDER, "default_model": "c3-url"}
    if not settings.C3_BASE_URL.strip():
        return {**base, "status": "not_configured", "message": "URL model is not connected."}
    try:
        data = await request_c3("GET", "/api/v1/url-info", timeout=5)
        if data.get("provider") != "c3_url" or data.get("status") != "ready":
            raise HTTPException(502, "URL model information is incomplete.")
        return {**base, "status": "ready", "message": "C3 XGBoost URL channel is connected. Analysis does not visit the URL."}
    except HTTPException as exc:
        return {**base, "status": "unavailable", "message": exc.detail}

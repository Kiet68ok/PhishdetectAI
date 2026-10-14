"""Adapter for the supplied webapp/app.py API; never imports model/pickle code.

The C3 service owns preprocessing, thresholds and inference. PhishDetect owns
authentication, history and feedback. No heuristic fallback on upstream errors.
"""
import json
import math
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.core.config import settings
from app.schemas.c3_research import ModelInfo


class StrictPayload(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False, strict=True, protected_namespaces=())


class TextTerm(StrictPayload):
    term: str
    weight: float


class URLFactor(StrictPayload):
    feature: str
    contrib: float


class Explanation(StrictPayload):
    channels: dict[str, float] = Field(default_factory=dict)
    text_terms: list[TextTerm] = Field(default_factory=list)
    urls: list[str] = Field(default_factory=list)
    url_factors: list[URLFactor] = Field(default_factory=list)


class Decision(StrictPayload):
    zone: Literal[0, 1, 2]
    label: str
    score: float = Field(ge=0, le=1)
    p_stage1: float = Field(ge=0, le=1)
    p_stage2: float | None = Field(ge=0, le=1)
    decided_by: str
    flag_main: bool = Field(alias="flag_alpha_1pct")
    flag_strict: bool = Field(alias="flag_alpha_0.1pct")
    has_url: bool
    has_header: bool
    n_urls: int = Field(ge=0)
    explain: Explanation | None = None

    @model_validator(mode="after")
    def consistent_zone(self):
        if self.zone != (2 if self.flag_strict else 1 if self.flag_main else 0):
            raise ValueError("Inconsistent C3 zone")
        if self.flag_strict and (not self.flag_main or self.p_stage2 is None):
            raise ValueError("Strict decision requires stage two")
        if self.flag_main and self.p_stage2 is None:
            raise ValueError("Flagged emails must run stage two")
        # The teacher can retain a stage-one score even after running stage two
        # for the stricter policy. Never guess the score from decided_by.
        if self.score not in (self.p_stage1, self.p_stage2):
            raise ValueError("Score must match a returned cascade stage")
        if self.has_url != (self.n_urls > 0):
            raise ValueError("URL presence does not agree with the URL count")
        return self


class Meta(StrictPayload):
    model: Literal["c3-ft", "c3"]
    ms_total: float = Field(ge=0)
    ms_stage1: float = Field(ge=0)
    n: Literal[1]
    n_stage2: Literal[0, 1]


class Prediction(StrictPayload):
    result: Decision
    meta: Meta


def configured_url():
    url = settings.C3_BASE_URL.strip().rstrip("/")
    if not url:
        raise HTTPException(503, "C3-Phish is not connected yet. Ask the administrator to configure the model service.")
    try:
        parsed = urlsplit(url)
        _ = parsed.port
    except ValueError:
        raise HTTPException(503, "C3-Phish service configuration is invalid.") from None
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise HTTPException(503, "C3-Phish service configuration is invalid.")
    return url


def _finite_json(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite upstream number")
    if isinstance(value, dict):
        for v in value.values():
            _finite_json(v)
    elif isinstance(value, list):
        for v in value:
            _finite_json(v)


async def request_c3(method: str, path: str, *, timeout=None, **kwargs) -> dict:
    base = configured_url()
    headers = {"X-API-Key": settings.C3_API_KEY} if settings.C3_API_KEY else {}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout or settings.C3_TIMEOUT_SECONDS, connect=5),
                                     follow_redirects=False) as client:
            response = await client.request(method, base + path, headers=headers, **kwargs)
    except httpx.TimeoutException:
        raise HTTPException(504, "C3-Phish took too long to respond. Please try again shortly.") from None
    except (httpx.RequestError, httpx.InvalidURL):
        raise HTTPException(503, "Cannot reach C3-Phish. Please try again when the model service is available.") from None
    if response.status_code in (401, 403):
        raise HTTPException(503, "C3-Phish rejected the service credentials. Please contact the administrator.")
    if response.status_code in (400, 413, 422):
        raise HTTPException(response.status_code, "C3-Phish could not process this input. Check the URL, email or CSV format and size.")
    if response.status_code == 504:
        raise HTTPException(504, "C3-Phish took too long to respond. Please try again shortly.")
    if response.status_code in (429, 503):
        raise HTTPException(503, "C3-Phish is busy. Please try again shortly.")
    if response.status_code != 200:
        raise HTTPException(502, "C3-Phish could not complete the request. No replacement prediction was generated.")
    try:
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError()
        _finite_json(data)
        if data.get("error"):
            raise ValueError()
        return data
    except (ValueError, json.JSONDecodeError):
        raise HTTPException(502, "C3-Phish returned an invalid result. Please contact the administrator.") from None


async def predict_email(*, model: str, subject="", body="", sender="", raw=None, eml: bytes | None = None) -> dict:
    if eml is not None:
        data = await request_c3("POST", "/api/predict-eml", data={"model": model, "explain": "true"},
                                files={"file": ("message.eml", eml, "message/rfc822")})
    else:
        payload = {"model": model, "explain": True}
        payload.update({"raw": raw} if raw is not None else {"subject": subject, "body": body, "sender": sender})
        data = await request_c3("POST", "/api/predict", json=payload)
    try:
        parsed = Prediction.model_validate(data)
        if parsed.meta.model != model or (parsed.result.p_stage2 is not None) != bool(parsed.meta.n_stage2):
            raise ValueError()
        return parsed.model_dump(by_alias=True)
    except (ValidationError, ValueError):
        raise HTTPException(502, "C3-Phish returned an incomplete or inconsistent prediction. No scan was saved.") from None


def decision_summary(prediction: dict) -> dict:
    result = prediction["result"]
    return {"provider": "c3", **{k: v for k, v in result.items() if k != "explain"},
            "meta": prediction["meta"], "score_kind": "cascade_score"}


async def connection_status() -> dict:
    base = {"provider": settings.EMAIL_PROVIDER, "default_model": settings.C3_MODEL}
    if not settings.C3_BASE_URL.strip():
        return {**base, "status": "not_configured", "message": "C3-Phish has not been connected yet."}
    try:
        # /info checks both service credentials and loaded model contracts.
        info = await request_c3("GET", "/api/info", timeout=5)
        try:
            ModelInfo.model_validate(info)
        except ValidationError:
            raise HTTPException(502, "C3-Phish model information is incomplete.") from None
        if not isinstance(info.get("models"), dict) or not all(isinstance(info["models"].get(k), dict) for k in ("c3", "c3-ft")):
            raise HTTPException(502, "C3-Phish model information is incomplete.")
        return {**base, "status": "ready", "message": "C3-Phish is connected."}
    except HTTPException as exc:
        return {**base, "status": "unavailable", "message": exc.detail}

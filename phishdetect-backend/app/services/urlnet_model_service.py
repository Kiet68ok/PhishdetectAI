"""Strict HTTP adapter for the local URLNet inference service.

URLNet owns URL preprocessing, saved thresholds and the binary flagged decision.
The backend owns authentication, persistence and cache isolation.  This module
never imports the supplied PyTorch package into the FastAPI process.
"""
from __future__ import annotations

import json
import math
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from pydantic import Field, ValidationError, model_validator

from app.core.config import settings
from app.services.c3_service import StrictPayload


class Limits(StrictPayload):
    char_cut: bool
    word_cut: bool
    subword_cut: bool


class URLNetPrediction(StrictPayload):
    status: Literal["ready"]
    provider: Literal["urlnet"]
    model: Literal["E240", "C120"]
    model_revision: str = Field(max_length=30, pattern=r"^[A-Za-z0-9._-]+$")
    inference_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    input_url: str
    flagged: bool
    raw_margin: float
    threshold: float
    sigmoid_score: float = Field(ge=0, le=1)
    sigmoid_threshold: float = Field(ge=0, le=1)
    score_type: Literal["logit1_minus_logit0_not_probability"]
    limits: Limits
    scheme: str = Field(max_length=32)
    processing_time_ms: int = Field(ge=1)
    fetches_url: Literal[False]

    @model_validator(mode="after")
    def decision_is_consistent(self):
        if self.flagged != (self.raw_margin > self.threshold):
            raise ValueError("URLNet flagged decision does not match its saved threshold")
        return self


class URLNetRuntimeInfo(StrictPayload):
    status: Literal["ready"]
    provider: Literal["urlnet"]
    model: Literal["E240", "C120"]
    model_revision: str = Field(max_length=30, pattern=r"^[A-Za-z0-9._-]+$")
    threshold: float
    score_type: Literal["logit1_minus_logit0_not_probability"]
    inference_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    fetches_url: Literal[False]


class URLNetAnalysis(StrictPayload):
    provider: Literal["urlnet"]
    score_kind: Literal["logit_margin"]
    scope: Literal["url_only"]
    calibrated: Literal[False]
    fetches_url: Literal[False]
    model: Literal["E240", "C120"]
    model_revision: str = Field(max_length=30, pattern=r"^[A-Za-z0-9._-]+$")
    inference_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    url: str
    flagged: bool
    raw_margin: float
    decision_threshold: float
    risk_score: float = Field(ge=0, le=1)
    threshold: float = Field(ge=0, le=1)
    score_type: Literal["logit1_minus_logit0_not_probability"]
    limits: Limits
    scheme: str = Field(max_length=32)
    note: str

    @model_validator(mode="after")
    def decision_is_consistent(self):
        if self.flagged != (self.raw_margin > self.decision_threshold):
            raise ValueError("Stored URLNet decision does not match its threshold")
        return self


def configured_urlnet_url() -> str:
    url = settings.URLNET_BASE_URL.strip().rstrip("/")
    if not url:
        raise HTTPException(503, "URLNet is not connected yet. Ask the administrator to configure the model service.")
    try:
        parsed = urlsplit(url)
        _ = parsed.port
    except ValueError:
        raise HTTPException(503, "URLNet service configuration is invalid.") from None
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise HTTPException(503, "URLNet service configuration is invalid.")
    return url


def _finite_json(value) -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite upstream number")
    if isinstance(value, dict):
        for nested in value.values():
            _finite_json(nested)
    elif isinstance(value, list):
        for nested in value:
            _finite_json(nested)


async def _request(method: str, path: str, *, timeout: float | None = None, **kwargs) -> dict:
    base = configured_urlnet_url()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout or settings.URLNET_TIMEOUT_SECONDS, connect=5),
                                     follow_redirects=False) as client:
            response = await client.request(method, base + path, **kwargs)
    except httpx.TimeoutException:
        raise HTTPException(504, "URLNet took too long to respond. Please try again shortly.") from None
    except (httpx.RequestError, httpx.InvalidURL):
        raise HTTPException(503, "Cannot reach URLNet. Please try again when the model service is available.") from None
    if response.status_code in (400, 413, 422):
        raise HTTPException(response.status_code, "URLNet could not process this URL.")
    if response.status_code == 504:
        raise HTTPException(504, "URLNet took too long to respond. Please try again shortly.")
    if response.status_code in (429, 503):
        raise HTTPException(503, "URLNet is busy or unavailable. Please try again shortly.")
    if response.status_code != 200:
        raise HTTPException(502, "URLNet could not complete the request. No replacement prediction was generated.")
    try:
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError()
        _finite_json(data)
        return data
    except (ValueError, json.JSONDecodeError):
        raise HTTPException(502, "URLNet returned an invalid result. Please contact the administrator.") from None


async def predict_url(url: str) -> dict:
    data = await _request("POST", "/api/predict", json={"url": url})
    try:
        prediction = URLNetPrediction.model_validate(data)
        if prediction.input_url != url or prediction.model != settings.URLNET_MODEL:
            raise ValueError("Unexpected URLNet prediction identity")
        if prediction.model_revision != settings.URLNET_MODEL_REVISION:
            raise ValueError("Unexpected URLNet model revision")
        return prediction.model_dump()
    except (ValidationError, ValueError):
        raise HTTPException(502, "URLNet returned an invalid prediction or unexpected model version. No scan was saved.") from None


async def runtime_info() -> URLNetRuntimeInfo:
    data = await _request("GET", "/api/info", timeout=5)
    try:
        info = URLNetRuntimeInfo.model_validate(data)
        if info.model != settings.URLNET_MODEL or info.model_revision != settings.URLNET_MODEL_REVISION:
            raise ValueError("Unexpected URLNet model identity")
        return info
    except (ValidationError, ValueError):
        raise HTTPException(502, "URLNet model information is incomplete or has an unexpected version.") from None


def public_analysis(prediction: dict) -> dict:
    parsed = URLNetPrediction.model_validate(prediction)
    return URLNetAnalysis(
        provider="urlnet",
        score_kind="logit_margin",
        scope="url_only",
        calibrated=False,
        fetches_url=False,
        model=parsed.model,
        model_revision=parsed.model_revision,
        inference_fingerprint=parsed.inference_fingerprint,
        url=parsed.input_url,
        flagged=parsed.flagged,
        raw_margin=parsed.raw_margin,
        decision_threshold=parsed.threshold,
        risk_score=parsed.sigmoid_score,
        threshold=parsed.sigmoid_threshold,
        score_type=parsed.score_type,
        limits=parsed.limits,
        scheme=parsed.scheme,
        note=("URLNet evaluates the submitted URL string only. The score is a sigmoid display of the raw logit margin, "
              "not a calibrated phishing probability; an unflagged URL is not certified safe."),
    ).model_dump()


async def connection_status() -> dict:
    base = {"provider": "urlnet", "default_model": settings.URLNET_MODEL}
    if not settings.URLNET_BASE_URL.strip():
        return {**base, "status": "not_configured", "message": "URLNet is not connected."}
    try:
        info = await runtime_info()
        return {**base, **info.model_dump(), "message": "URLNet is connected. Analysis does not visit the URL destination."}
    except HTTPException as exc:
        return {**base, "status": "unavailable", "message": exc.detail}

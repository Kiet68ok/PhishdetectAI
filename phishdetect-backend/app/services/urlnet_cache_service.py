"""Redis cache isolated from the legacy C3 URL-channel cache."""
from __future__ import annotations

import hashlib
import json
import logging
import math

import redis.asyncio as redis
from fastapi import HTTPException

from app.core.config import settings
from app.services.cache_service import get_redis
from app.services.urlnet_model_service import URLNetAnalysis, runtime_info

logger = logging.getLogger("phishdetect.urlnet_cache")


def _cache_key(url: str) -> str:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
    engine = f"urlnet:{settings.URLNET_BASE_URL}:{settings.URLNET_MODEL}:{settings.URLNET_MODEL_REVISION}"
    namespace = hashlib.sha256(engine.encode("utf-8")).hexdigest()[:16]
    return f"urlnet_cache:v1:{namespace}:{digest}"


async def get_cached_urlnet_result(url: str) -> dict | None:
    try:
        raw = await get_redis().get(_cache_key(url))
        data = json.loads(raw) if raw else None
        if not isinstance(data, dict):
            return None
        if data.get("label") not in {"safe", "phishing"} or data.get("risk_level") not in {"low", "high"}:
            return None
        score = data.get("confidence")
        if isinstance(score, bool) or not isinstance(score, (float, int)) or not math.isfinite(score) or not 0 <= score <= 1:
            return None
        analysis = URLNetAnalysis.model_validate(data.get("analysis"))
        if analysis.url != url or data.get("model_version") != f"urlnet:{analysis.model}:{analysis.model_revision}":
            return None
        if score != analysis.risk_score or (data["label"] == "phishing") != analysis.flagged:
            return None
        current = await runtime_info()
        if (current.inference_fingerprint != analysis.inference_fingerprint
                or current.model != analysis.model
                or current.model_revision != analysis.model_revision
                or current.threshold != analysis.decision_threshold):
            return None
        return data
    except (redis.RedisError, OSError, ValueError, TypeError, HTTPException):
        logger.warning("URLNet cache unavailable; proceeding with live analysis.")
        return None


async def set_cached_urlnet_result(url: str, result: dict) -> None:
    try:
        analysis = URLNetAnalysis.model_validate(result.get("analysis"))
        if not analysis.inference_fingerprint:
            return
        await get_redis().set(_cache_key(url), json.dumps(result, separators=(",", ":")), ex=settings.URL_CACHE_TTL_SECONDS)
    except (redis.RedisError, OSError, ValueError, TypeError):
        logger.warning("URLNet cache write unavailable; scan remains valid.")

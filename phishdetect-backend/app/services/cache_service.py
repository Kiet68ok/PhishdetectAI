import hashlib
import json
import logging
import math
from datetime import datetime, timezone

import redis.asyncio as redis
from fastapi import HTTPException

from app.core.config import settings

_redis_client: redis.Redis | None = None
logger = logging.getLogger("phishdetect.cache")


class RateLimitUnavailable(RuntimeError):
    """The shared quota cannot be checked; inference must wait for recovery."""


# Increment and attach expiry as one Redis operation. Repair a counter left
# without an expiry by an older deployment as well.
_RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if redis.call('TTL', KEYS[1]) < 0 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


def get_redis() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)
    return _redis_client


def _cache_key(normalized_url: str) -> str:
    # BR-03 explicitly specifies MD5 for the cache key. This is a
    # non-cryptographic lookup key, distinct from the SHA-256 hashes
    # used for security-sensitive tokens/DB lookups (input_hash, etc.).
    # The learner sees the exact URL text, including fragment, case and length.
    # Browser-equivalent URLs can have different features and explanations.
    digest = hashlib.md5(normalized_url.encode("utf-8")).hexdigest()
    engine_key = f"{settings.URL_PROVIDER}:{settings.C3_MODEL_REVISION}:{settings.C3_BASE_URL}"
    namespace = hashlib.sha256(engine_key.encode()).hexdigest()[:16]
    return f"url_cache:v6:{namespace}:{digest}"


async def get_cached_url_result(normalized_url: str) -> dict | None:
    try:
        raw = await get_redis().get(_cache_key(normalized_url))
        data = json.loads(raw) if raw else None
        if not isinstance(data, dict):
            return None
        if data.get("label") not in {"safe", "suspicious", "phishing"} or data.get("risk_level") not in {"low", "medium", "high", "critical"}:
            return None
        score = data.get("confidence")
        if isinstance(score, bool) or not isinstance(score, (float, int)) or not math.isfinite(score) or not 0 <= score <= 1:
            return None
        from app.services.url_model_service import URLPrediction, public_analysis, runtime_info
        explanation = data.get("explanation") or {}
        if explanation.get("explainer_type") != "url_xgboost_treeshap":
            return None
        analysis = explanation.get("analysis") or {}
        parsed = URLPrediction.model_validate({
            "url": normalized_url, "is_phishing": data["label"] == "phishing", "risk_score": score,
            "details": {**analysis, "top_factors": explanation.get("top_factors"), "base_value": explanation.get("base_value")},
        })
        if analysis.get("url") != normalized_url or data.get("model_version") != f"c3-url:{parsed.details.model_revision}":
            return None
        if analysis.get("risk_score") != score or analysis.get("is_phishing") is not parsed.is_phishing:
            return None
        if settings.C3_MODEL_REVISION != "unversioned" and parsed.details.model_revision != settings.C3_MODEL_REVISION:
            return None
        if not parsed.details.inference_fingerprint:
            return None
        # Query the current process on every cache hit. A locally cached /info
        # response would leave a stale window after a model or threshold change.
        current = await runtime_info()
        if (current.inference_fingerprint != parsed.details.inference_fingerprint
                or current.threshold != parsed.details.threshold
                or current.model_revision != parsed.details.model_revision):
            return None
        # A corrupt summary must never show a different score/threshold than
        # the validated explanation and verdict. Rebuild it from one source.
        data["analysis"] = public_analysis(parsed.model_dump())
        expected_risk = "high" if parsed.is_phishing else "low"
        if data["risk_level"] != expected_risk or data["label"] not in {"safe", "phishing"}:
            return None
        return data
    except (redis.RedisError, OSError, ValueError, TypeError, AttributeError, HTTPException):
        logger.warning("URL cache unavailable; proceeding with live analysis.")
        return None


async def set_cached_url_result(normalized_url: str, result: dict) -> None:
    analysis = (result.get("explanation") or {}).get("analysis") or {}
    if not analysis.get("inference_fingerprint"):
        return
    payload = json.dumps(result, default=str)
    try:
        await get_redis().set(_cache_key(normalized_url), payload, ex=settings.URL_CACHE_TTL_SECONDS)
    except (redis.RedisError, OSError):
        logger.warning("URL cache write unavailable; scan remains valid.")


async def check_rate_limit(client_ip: str) -> bool:
    """BR-02: configured combined URL/email quota per IP per calendar minute.

    Returns True if the request is allowed, False if the limit was
    already hit (caller should respond 429). Raise RateLimitUnavailable if
    the shared counter is unavailable (caller should respond 503).
    """
    bucket = datetime.now(timezone.utc).strftime("%Y%m%d%H%M")
    key = f"ratelimit:{client_ip}:{bucket}"
    r = get_redis()
    try:
        count = await r.eval(_RATE_LIMIT_SCRIPT, 1, key, 60)
    except (redis.RedisError, OSError):
        logger.warning("Rate-limit store unavailable; scan temporarily restricted.")
        raise RateLimitUnavailable() from None
    return count <= settings.RATE_LIMIT_PER_MINUTE

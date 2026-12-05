"""Unit coverage for URLNet backend integration without live DB/Redis."""
from __future__ import annotations

import asyncio
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import Request

from app.api.routes import scan
from app.core.config import settings
from app.models.enums import ResultLabel, ShapStatus
from app.schemas.scan import URLScanRequest
from app.services import urlnet_cache_service as cache
from app.services import urlnet_model_service as urlnet


FINGERPRINT = "a" * 64


def prediction(url: str) -> dict:
    return {
        "status": "ready", "provider": "urlnet", "model": "E240", "model_revision": "portable-v2",
        "inference_fingerprint": FINGERPRINT, "input_url": url, "flagged": False,
        "raw_margin": -2.0, "threshold": 1.6048879623413086,
        "sigmoid_score": 0.119202922, "sigmoid_threshold": 0.832700000,
        "score_type": "logit1_minus_logit0_not_probability",
        "limits": {"char_cut": False, "word_cut": False, "subword_cut": False},
        "scheme": "http", "processing_time_ms": 4, "fetches_url": False,
    }


def runtime(fingerprint: str = FINGERPRINT):
    return urlnet.URLNetRuntimeInfo.model_validate({
        "status": "ready", "provider": "urlnet", "model": "E240", "model_revision": "portable-v2",
        "threshold": 1.6048879623413086, "score_type": "logit1_minus_logit0_not_probability",
        "inference_fingerprint": fingerprint, "fetches_url": False,
    })


class FakeRedis:
    def __init__(self):
        self.values: dict[str, str] = {}

    async def get(self, key):
        return self.values.get(key)

    async def set(self, key, value, ex):
        self.values[key] = value


class FakeDB:
    async def commit(self):
        return None


class URLNetCacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_cache_is_invalidated_when_fingerprint_changes(self):
        url = "https://example.test/"
        analysis = urlnet.public_analysis(prediction(url))
        result = {
            "label": "safe", "confidence": analysis["risk_score"], "risk_level": "low",
            "model_version": "urlnet:E240:portable-v2", "analysis": analysis,
        }
        redis = FakeRedis()
        with patch.object(cache, "get_redis", return_value=redis), patch.object(cache, "runtime_info", new=AsyncMock(return_value=runtime())):
            await cache.set_cached_urlnet_result(url, result)
            cached = await cache.get_cached_urlnet_result(url)
        self.assertIsNotNone(cached)
        with patch.object(cache, "get_redis", return_value=redis), patch.object(cache, "runtime_info", new=AsyncMock(return_value=runtime("b" * 64))):
            self.assertIsNone(await cache.get_cached_urlnet_result(url))


class URLNetRouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_url_route_preserves_binary_decision_without_shap(self):
        url = "https://example.test/"
        request = Request({"type": "http", "method": "POST", "path": "/api/check-url", "headers": [], "client": ("127.0.0.1", 1)})
        stored = SimpleNamespace(id=uuid4(), created_at=datetime.now(timezone.utc))

        async def record(*args, **kwargs):
            return stored

        original_provider = settings.URL_PROVIDER
        settings.URL_PROVIDER = "urlnet"
        try:
            with patch.object(scan, "get_cached_urlnet_result", new=AsyncMock(return_value=None)), \
                 patch.object(scan.urlnet_model_service, "predict_url", new=AsyncMock(return_value=prediction(url))), \
                 patch.object(scan.urlnet_model_service, "public_analysis", wraps=urlnet.public_analysis), \
                 patch.object(scan, "set_cached_urlnet_result", new=AsyncMock()), \
                 patch.object(scan, "_record_scan", new=record), \
                 patch.object(scan, "_init_shap_row", new=AsyncMock(return_value=ShapStatus.completed)):
                result = await scan.check_url(URLScanRequest(url=url), request, FakeDB(), None, None)
        finally:
            settings.URL_PROVIDER = original_provider

        self.assertEqual(result.result_label, ResultLabel.safe)
        self.assertEqual(result.model_version, "urlnet:E240:portable-v2")
        self.assertEqual(result.analysis["provider"], "urlnet")
        self.assertFalse(result.analysis["calibrated"])
        self.assertNotIn("top_factors", result.analysis)


if __name__ == "__main__":
    unittest.main()

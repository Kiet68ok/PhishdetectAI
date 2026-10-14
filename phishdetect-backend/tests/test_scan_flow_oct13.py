"""Cross-boundary regressions: shared scores, cache integrity and scan quotas."""
import json
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from fastapi import FastAPI, Depends
from pydantic import ValidationError
from redis.exceptions import ConnectionError as RedisConnectionError
from starlette.requests import Request

from app.api.rate_limit import enforce_scan_rate_limit
from app.api.routes.scan import view_guest_scan
from app.core.config import settings
from app.schemas.scan import GuestScanViewRequest, URLScanRequest, EmailScanRequest
from app.services import cache_service
from test_result_consistency import cache_payload, url_prediction


class ScanFlowRegressions(unittest.IsolatedAsyncioTestCase):
    async def test_invalid_unicode_is_rejected_without_echoing_email_input(self):
        from app.main import app
        # Keep this HTTP-level validation check independent of DB/Redis.
        @app.post("/validation-fixture-oct13", include_in_schema=False)
        async def validate_email(payload: EmailScanRequest):
            return {"ok": True}
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
                response = await http.post("/validation-fixture-oct13", content=b'{"body":"private-email-\\ud800"}', headers={"Content-Type": "application/json"})
            self.assertEqual(response.status_code, 422)
            self.assertNotIn("private-email", response.text)
            self.assertNotIn("input", response.json()["detail"][0])
        finally:
            app.router.routes[:] = [route for route in app.router.routes if getattr(route, "path", "") != "/validation-fixture-oct13"]

    async def test_scan_schemas_reject_unencodable_text_and_oversized_final_url(self):
        with self.assertRaises(ValidationError):
            URLScanRequest(url="https://example.com/\ud800")
        # A bare URL previously passed the 2048 input limit before https:// was added.
        with self.assertRaises(ValidationError):
            URLScanRequest(url="example.com/" + "a" * 2036)
        for field in ("subject", "body", "sender", "raw"):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                EmailScanRequest(**{"body": "valid body", field: "\ud800"})

    async def test_shared_url_score_keeps_original_side_of_threshold(self):
        scan = SimpleNamespace(id=uuid4(), user_id=None, scan_type="url", result_label="safe",
            confidence_score=Decimal("0.500000"), risk_level="low", detection_method="ml",
            model_version="c3-url:seed0-v2", processing_time_ms=10, created_at=datetime.now(timezone.utc))
        explanation = SimpleNamespace(explanation_data=cache_payload()["explanation"])
        db = SimpleNamespace(get=AsyncMock(side_effect=[scan, explanation]))
        request = Request({"type": "http", "headers": [], "client": ("127.0.0.1", 1234)})
        with patch("app.api.routes.scan.decode_token", return_value={"purpose": "guest_scan_view", "sub": str(scan.id)}):
            response = await view_guest_scan(GuestScanViewRequest(token="valid-fixture-token-123456"), request, db, None)
        self.assertEqual(response.confidence_score, url_prediction()["risk_score"])
        self.assertLess(response.confidence_score, response.analysis["threshold"])
        self.assertNotIn("input_data", response.model_dump())
        self.assertNotIn("url", response.analysis)

    async def test_cache_without_matching_explainer_is_a_miss(self):
        client = AsyncMock()
        for kind in (None, "c3_channels_v1"):
            payload = cache_payload()
            payload["explanation"].pop("explainer_type", None)
            if kind is not None:
                payload["explanation"]["explainer_type"] = kind
            client.get.return_value = json.dumps(payload)
            with patch.object(cache_service, "get_redis", return_value=client):
                self.assertIsNone(await cache_service.get_cached_url_result(url_prediction()["url"]))

    async def test_quota_outage_stops_before_scan_work(self):
        app = FastAPI()
        scan_work = AsyncMock()

        @app.post("/scan", dependencies=[Depends(enforce_scan_rate_limit)])
        async def scan():
            await scan_work()
            return {"ok": True}

        client = AsyncMock()
        client.incr.side_effect = client.eval.side_effect = RedisConnectionError("private connection data")
        with patch.object(cache_service, "get_redis", return_value=client):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
                response = await http.post("/scan")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private", response.text)
        scan_work.assert_not_awaited()

    async def test_quota_rejection_uses_configured_limit(self):
        app = FastAPI()

        @app.post("/scan", dependencies=[Depends(enforce_scan_rate_limit)])
        async def scan():
            return {"ok": True}

        with patch("app.api.rate_limit.check_rate_limit", AsyncMock(return_value=False)), patch.object(settings, "RATE_LIMIT_PER_MINUTE", 5):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
                response = await http.post("/scan")
        self.assertEqual(response.status_code, 429)
        self.assertIn("5 scans", response.json()["detail"])
        self.assertIn("Retry-After", response.headers)

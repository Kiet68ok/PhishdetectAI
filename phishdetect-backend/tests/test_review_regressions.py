import json
import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import httpx
import redis.exceptions
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.config import settings
from app.core.security import hash_password, validate_password_strength
from app.schemas.scan import URLScanRequest
from app.schemas.auth import RegisterRequest
from app.services import cache_service, c3_service
from app.api.routes.history import validate_dates


class InputRegressions(unittest.TestCase):
    def test_url_rejects_credentials_controls_invalid_dns_and_port_zero(self):
        for url in ["https://name:secret@example.com", "https://x.com:0", "https://x.com/\x7f", "https://x.com\\evil", "https://-bad.com", "https://a..com"]:
            with self.subTest(url=url), self.assertRaises(ValidationError):
                URLScanRequest(url=url)
        for url in ["https://[::1]/", "https://vídụ.vn/", "https://example.com/a#fragment"]:
            self.assertEqual(URLScanRequest(url=url).url, url)

    def test_new_passwords_cannot_silently_truncate_unicode_or_suffix(self):
        for password in ["A1!" + "a" * 70, "A1!" + "ế" * 25]:
            self.assertFalse(validate_password_strength(password))
            with self.assertRaises(ValueError):
                hash_password(password)
            with self.assertRaises(ValidationError):
                RegisterRequest(email="check@example.com", username="check", password=password, confirm_password=password)
        self.assertTrue(validate_password_strength("A1!" + "a" * 69))

    def test_dates_reject_reversed_ranges_and_accept_mixed_offsets(self):
        with self.assertRaises(HTTPException) as raised:
            validate_dates(datetime(2026, 10, 10), datetime(2026, 10, 1, tzinfo=timezone.utc))
        self.assertEqual(raised.exception.status_code, 422)
        self.assertIsNotNone(validate_dates(datetime(2026, 10, 1), None)[0].tzinfo)


class DependencyRegressions(unittest.IsolatedAsyncioTestCase):
    async def test_database_connection_failure_is_recoverable_service_error(self):
        from app.main import app
        from app.core.database import get_db
        async def unavailable_db():
            raise ConnectionError("private connection data")
            yield
        app.dependency_overrides[get_db] = unavailable_db
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.get("/api/history")
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private", response.text)
        finally:
            app.dependency_overrides.pop(get_db, None)

    async def test_cache_failure_is_optional_but_quota_failure_is_explicit(self):
        failed = AsyncMock(side_effect=redis.exceptions.ConnectionError("fixture"))
        client = AsyncMock()
        client.get = client.set = client.eval = failed
        with patch.object(cache_service, "get_redis", return_value=client):
            self.assertIsNone(await cache_service.get_cached_url_result("https://example.com"))
            await cache_service.set_cached_url_result("https://example.com", {})
            with self.assertRaises(cache_service.RateLimitUnavailable):
                await cache_service.check_rate_limit("127.0.0.1")

    async def test_bad_cache_is_ignored_and_input_text_has_distinct_keys(self):
        client = AsyncMock()
        for value in [{}, {"label": "safe", "risk_level": "low", "confidence": float("nan")},
                      {"label": "safe", "risk_level": "low", "confidence": .1, "explanation": []}]:
            client.get.return_value = json.dumps(value)
            with patch.object(settings, "URL_PROVIDER", "c3_url"), patch.object(cache_service, "get_redis", return_value=client):
                self.assertIsNone(await cache_service.get_cached_url_result("https://example.com"))
        urls = ["https://example.com", "https://example.com/", "https://EXAMPLE.com/", "https://example.com/#login"]
        self.assertEqual(len({cache_service._cache_key(u) for u in urls}), len(urls))

    async def test_upstream_timeout_and_busy_keep_actionable_status(self):
        for code in [503, 504]:
            client = AsyncMock()
            client.request.return_value = httpx.Response(code, json={"detail": "private upstream error"})
            with patch.object(settings, "C3_BASE_URL", "http://localhost:8001"), patch("app.services.c3_service.httpx.AsyncClient") as factory:
                factory.return_value.__aenter__.return_value = client
                with self.assertRaises(HTTPException) as raised:
                    await c3_service.request_c3("POST", "/api/v1/scan")
                self.assertEqual(raised.exception.status_code, code)
                self.assertNotIn("private", raised.exception.detail)

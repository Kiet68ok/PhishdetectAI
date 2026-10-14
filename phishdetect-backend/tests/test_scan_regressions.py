import unittest
from pydantic import ValidationError

from app.schemas.scan import URLScanRequest, EmailScanRequest
from app.services.cache_service import _cache_key


class ScanInputRegressionTests(unittest.TestCase):
    def test_invalid_urls_are_validation_errors_not_server_errors(self):
        for url in ["   ", "https://", "https://example.com:bad", "https://example.com:99999", "file:///tmp/a", "https://[broken", "https://exa mple.com"]:
            with self.subTest(url=url), self.assertRaises(ValidationError):
                URLScanRequest(url=url)

    def test_bare_domain_is_explicit_https(self):
        request = URLScanRequest(url=" example.com/path ")
        self.assertEqual(request.url, "https://example.com/path")

    def test_blank_email_is_rejected(self):
        with self.assertRaises(ValidationError):
            EmailScanRequest(body=" \n ")

    def test_cache_preserves_case_sensitive_paths_and_queries(self):
        self.assertNotEqual(_cache_key("https://example.com/Login"), _cache_key("https://example.com/login"))
        self.assertNotEqual(_cache_key("https://example.com/?token=A"), _cache_key("https://example.com/?token=a"))
        self.assertNotEqual(_cache_key("https://EXAMPLE.com/"), _cache_key("https://example.com/"))
        self.assertNotEqual(_cache_key("https://example.com/#login"), _cache_key("https://example.com/#safe"))


class FeedbackTransitionTests(unittest.IsolatedAsyncioTestCase):
    async def test_reopening_feedback_clears_resolution_timestamp(self):
        from datetime import datetime, timezone
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from uuid import uuid4
        from starlette.requests import Request
        from app.api.routes.feedback import update_feedback_status
        from app.models.enums import FeedbackStatus
        from app.schemas.feedback import FeedbackStatusUpdate

        row = SimpleNamespace(status=FeedbackStatus.resolved, resolved_at=datetime.now(timezone.utc))
        db = SimpleNamespace(get=AsyncMock(return_value=row), commit=AsyncMock(), refresh=AsyncMock())
        admin = SimpleNamespace(id=uuid4())
        request = Request({"type": "http", "headers": [], "client": ("127.0.0.1", 1234)})
        with patch("app.api.routes.feedback.write_audit_log", new_callable=AsyncMock):
            await update_feedback_status(uuid4(), FeedbackStatusUpdate(status=FeedbackStatus.reviewed), request, db, admin)
        self.assertEqual(row.status, FeedbackStatus.reviewed)
        self.assertIsNone(row.resolved_at)
        db.commit.assert_awaited_once()


class AuditFixRegressionTests(unittest.TestCase):
    """Các lỗi tìm thấy khi chạy thử API thật (2026-09-26)."""

    def test_spoofed_forwarded_for_is_ignored_and_never_crashes(self):
        from starlette.requests import Request
        from app.api.deps import get_client_ip
        for header in [b"not-an-ip", b"unknown", b"1.2.3.4"]:
            request = Request({"type": "http", "headers": [(b"x-forwarded-for", header)], "client": ("127.0.0.1", 1234)})
            self.assertEqual(get_client_ip(request), "127.0.0.1")
        no_client = Request({"type": "http", "headers": [], "client": None})
        self.assertIsNone(get_client_ip(no_client))

    def test_username_longer_than_db_column_is_a_validation_error(self):
        from app.schemas.auth import RegisterRequest
        with self.assertRaises(ValidationError):
            RegisterRequest(email="a@example.com", username="u" * 51, password="DemoPass123!", confirm_password="DemoPass123!")

    def test_blacklist_normalization_ignores_scheme(self):
        from app.services.blacklist_service import normalize_url
        self.assertEqual(normalize_url("http://Evil.com/x"), normalize_url("https://evil.com/x"))
        self.assertEqual(normalize_url("evil.com/x"), normalize_url("https://evil.com/x"))


if __name__ == "__main__":
    unittest.main()

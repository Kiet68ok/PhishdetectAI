"""Auth quota regressions with mocked Redis/DB; never touches live accounts."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from fastapi import HTTPException
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from starlette.requests import Request
from sqlalchemy.exc import IntegrityError

from app.api.routes import auth
from app.schemas.auth import RegisterRequest
from app.services import auth_rate_limit as limits


class AuthRateLimitTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.request = Request({"type": "http", "headers": [], "client": ("192.0.2.4", 1)})
        self.client = Mock(spec=Redis)
        self.client.eval = AsyncMock(side_effect=[[1, 60], [1, 0]])

    async def test_preflight_checks_without_reserving_email_quota(self):
        with patch.object(limits, "auth_redis", return_value=self.client):
            await limits.enforce_auth_limit(self.request, "register", "fixture@example.com", reserve_email=False)
        email_call = self.client.eval.await_args_list[1]
        self.assertEqual(email_call.args[1], 2)
        self.assertEqual(email_call.args[-1], 0)
        self.assertNotIn("fixture@example.com", str(self.client.mock_calls))

    async def test_longest_wait_is_returned_when_ip_and_email_are_both_blocked(self):
        self.client.eval.side_effect = [[21, 42], [0, 1200]]
        with patch.object(limits, "auth_redis", return_value=self.client):
            with self.assertRaises(HTTPException) as caught:
                await limits.enforce_auth_limit(self.request, "resend", "fixture@example.com")
        self.assertEqual(caught.exception.status_code, 429)
        self.assertEqual(caught.exception.headers["Retry-After"], "1200")
        self.assertEqual(self.client.eval.await_args_list[1].args[-2], 42)

    async def test_ip_limit_without_email_still_blocks(self):
        self.client.eval.side_effect = [[21, 37]]
        with patch.object(limits, "auth_redis", return_value=self.client):
            with self.assertRaises(HTTPException) as caught:
                await limits.enforce_auth_limit(self.request, "verify")
        self.assertEqual(caught.exception.status_code, 429)
        self.assertEqual(caught.exception.headers["Retry-After"], "37")
        self.client.eval.assert_awaited_once()

    async def test_verification_and_recovery_have_separate_email_keys(self):
        self.client.eval.side_effect = [[1, 60], [1, 0], [1, 60], [1, 0]]
        with patch.object(limits, "auth_redis", return_value=self.client):
            await limits.enforce_auth_limit(self.request, "resend", "fixture@example.com")
            await limits.enforce_auth_limit(self.request, "forgot_password", "fixture@example.com", namespace="password_reset")
        calls = self.client.eval.await_args_list
        self.assertIn("auth:verification:v1:cooldown:", calls[1].args[2])
        self.assertIn("auth:password_reset:v1:cooldown:", calls[3].args[2])
        self.assertNotEqual(calls[1].args[2:4], calls[3].args[2:4])

    async def test_email_reservation_failure_fails_closed(self):
        self.client.eval.side_effect = RedisConnectionError("private-redis-details")
        with patch.object(limits, "auth_redis", return_value=self.client):
            with self.assertRaises(HTTPException) as caught:
                await limits.enforce_auth_email_limit("fixture@example.com")
        self.assertEqual(caught.exception.status_code, 503)
        self.assertNotIn("private-redis-details", caught.exception.detail)


class RegistrationConflictQuotaTests(unittest.IsolatedAsyncioTestCase):
    async def check_conflict(self, *, existing_email=False, racing=False):
        request = Request({"type": "http", "headers": [], "client": ("192.0.2.4", 1)})
        payload = RegisterRequest(email="fixture@example.com", username="fixture",
                                  password="FixturePassword1!", confirm_password="FixturePassword1!")
        result = Mock()
        result.scalar_one_or_none.return_value = None if racing else object()
        db = SimpleNamespace(execute=AsyncMock(return_value=result), add=Mock(),
                             flush=AsyncMock(), rollback=AsyncMock())
        if racing:
            db.flush.side_effect = IntegrityError("fixture", None, Exception("fixture"))
        with patch.object(auth, "enforce_auth_limit", new_callable=AsyncMock) as preflight, \
             patch.object(auth, "enforce_auth_email_limit", new_callable=AsyncMock) as reserve, \
             patch.object(auth, "_get_user_by_email", new_callable=AsyncMock,
                          return_value=object() if existing_email else None), \
             patch.object(auth, "issue_verification", new_callable=AsyncMock) as issue:
            with self.assertRaises(HTTPException) as caught:
                await auth.register(payload, request, db)
        self.assertEqual(caught.exception.status_code, 409)
        preflight.assert_awaited_once_with(request, "register", payload.email, reserve_email=False)
        reserve.assert_not_awaited()
        issue.assert_not_awaited()
        if racing:
            db.rollback.assert_awaited_once()

    async def test_existing_email_does_not_spend_email_quota(self):
        await self.check_conflict(existing_email=True)

    async def test_existing_username_does_not_spend_email_quota(self):
        await self.check_conflict()

    async def test_concurrent_uniqueness_conflict_does_not_spend_email_quota(self):
        await self.check_conflict(racing=True)

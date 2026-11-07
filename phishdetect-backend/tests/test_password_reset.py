import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from pydantic import ValidationError

from app.core.config import settings
from app.core.email import EmailDeliveryError, password_reset_message
from app.schemas.auth import ResetPasswordRequest
from app.services import password_reset
from app.services import auth_rate_limit
from fastapi import HTTPException
from starlette.requests import Request
from redis.asyncio import Redis
from app.models.enums import UserStatus


class PasswordResetSchemaTests(unittest.TestCase):
    def test_reset_request_requires_one_url_safe_token_and_strong_matching_password(self):
        request = ResetPasswordRequest(
            token="A" * 43,
            new_password="FixturePassword1!",
            confirm_password="FixturePassword1!",
        )
        self.assertEqual(request.token, "A" * 43)
        for index, kwargs in enumerate((
            {"token": "short", "new_password": "FixturePassword1!", "confirm_password": "FixturePassword1!"},
            {"token": "A" * 43, "new_password": "weak", "confirm_password": "weak"},
            {"token": "A" * 43, "new_password": "FixturePassword1!", "confirm_password": "OtherPassword1!"},
        )):
            with self.subTest(case=index), self.assertRaises(ValidationError):
                ResetPasswordRequest(**kwargs)


class PasswordResetEmailTests(unittest.TestCase):
    def setUp(self):
        self.patches = [patch.object(settings, name, value) for name, value in {
            "SMTP_HOST": "127.0.0.1",
            "SMTP_FROM": "PhishDetect AI <no-reply@phishdetect.test>",
            "VERIFICATION_WEB_ORIGIN": "http://127.0.0.1:18000",
            "RESET_PASSWORD_TOKEN_TTL_SECONDS": 900,
        }.items()]
        for item in self.patches:
            item.start()
        self.addCleanup(lambda: [item.stop() for item in self.patches])

    def test_reset_email_uses_fragment_and_escapes_display_name(self):
        message = password_reset_message("fixture@example.com", "<img src=x>", "A" * 43)
        plain = message.get_body(preferencelist=("plain",)).get_content()
        html = message.get_body(preferencelist=("html",)).get_content()
        self.assertIn("/reset-password#token=", plain)
        self.assertNotIn("/reset-password?token=", plain)
        self.assertIn("15 phút", plain)
        self.assertNotIn("<img src=x>", html)
        self.assertIn("&lt;img", html)


class PasswordResetServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_delivery_failure_only_revokes_new_hash_and_does_not_log_sensitive_values(self):
        db = SimpleNamespace(add=Mock(), flush=AsyncMock())
        user = SimpleNamespace(id=uuid4(), email="fixture@example.com", username="Fixture")
        with patch.object(password_reset, "send_password_reset_email", side_effect=EmailDeliveryError("private-provider-detail")):
            with self.assertLogs("phishdetect.password_reset", level="WARNING") as logs:
                self.assertFalse(await password_reset.issue_password_reset(db, user))
        row = db.add.call_args.args[0]
        self.assertEqual(len(row.token_hash), 64)
        self.assertIsNotNone(row.revoked_at)
        self.assertNotIn(user.email, str(logs.output))
        self.assertNotIn("private-provider-detail", str(logs.output))

    def test_raw_tokens_are_not_recoverable_from_the_database_digest(self):
        raw = "A" * 43
        digest = password_reset.token_digest(raw)
        self.assertEqual(len(digest), 64)
        self.assertNotIn(raw, digest)

    async def test_password_reset_uses_a_separate_delivery_rate_limit_namespace(self):
        request = Request({"type": "http", "headers": [], "client": ("192.0.2.4", 1)})
        client = Mock(spec=Redis)
        client.eval = AsyncMock(return_value=[1, 60])
        with patch.object(auth_rate_limit, "auth_redis", return_value=client):
            await auth_rate_limit.enforce_auth_limit(
                request, "forgot_password", "fixture@example.com", namespace="password_reset"
            )
        keys = [str(call.args[2]) for call in client.eval.call_args_list]
        self.assertTrue(all("auth:password_reset:v1:" in key for key in keys))

    async def test_password_reset_cooldown_returns_retryable_limit(self):
        request = Request({"type": "http", "headers": [], "client": ("192.0.2.5", 1)})
        client = Mock(spec=Redis)
        client.eval = AsyncMock(side_effect=[[1, 60], [0, 42]])
        with patch.object(auth_rate_limit, "auth_redis", return_value=client):
            with self.assertRaises(HTTPException) as caught:
                await auth_rate_limit.enforce_auth_limit(
                    request, "forgot_password", "fixture@example.com", namespace="password_reset"
                )
        self.assertEqual(caught.exception.status_code, 429)
        self.assertEqual(caught.exception.headers["Retry-After"], "42")

    async def test_expired_or_tampered_reset_token_cannot_change_password(self):
        class Result:
            def __init__(self, value): self.value = value
            def scalar_one_or_none(self): return self.value

        invalid_db = SimpleNamespace(execute=AsyncMock(return_value=Result(None)))
        with self.assertRaises(HTTPException) as tampered:
            await password_reset.consume_password_reset(invalid_db, "A" * 43, "FixturePassword1!")
        self.assertEqual(tampered.exception.status_code, 400)

        user_id = uuid4()
        row = SimpleNamespace(
            user_id=user_id,
            used_at=None,
            revoked_at=None,
            expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
        )
        user = SimpleNamespace(id=user_id, status=UserStatus.active, has_password=True)
        db = SimpleNamespace(
            execute=AsyncMock(side_effect=[Result(user_id), Result(row)]),
            get=AsyncMock(return_value=user),
        )
        with self.assertRaises(HTTPException) as expired:
            await password_reset.consume_password_reset(db, "A" * 43, "FixturePassword1!")
        self.assertEqual(expired.exception.status_code, 400)
        self.assertFalse(hasattr(user, "password_hash"))


class PasswordResetEligibilityTests(unittest.IsolatedAsyncioTestCase):
    async def deliver_with_mock_database(self, user):
        lookup = Mock()
        lookup.scalar_one_or_none.return_value = user
        db = SimpleNamespace(execute=AsyncMock(return_value=lookup), commit=AsyncMock())
        session = AsyncMock()
        session.__aenter__.return_value = db
        session.__aexit__.return_value = False
        with patch.object(password_reset, "AsyncSessionLocal", return_value=session) as factory:
            with patch.object(password_reset, "issue_password_reset", new_callable=AsyncMock) as issue:
                result = await password_reset.deliver_password_reset("fixture@example.com")
        factory.assert_called_once_with()
        db.execute.assert_awaited_once()
        session.__aexit__.assert_awaited_once_with(None, None, None)
        self.assertIsNone(result)
        return db, issue

    async def test_active_google_only_account_cannot_acquire_a_password(self):
        user = SimpleNamespace(id=uuid4(), status=UserStatus.active, has_password=False,
                               password_hash=None, role="user")
        original = vars(user).copy()
        db, issue = await self.deliver_with_mock_database(user)
        issue.assert_not_awaited()
        db.commit.assert_not_awaited()
        self.assertEqual(vars(user), original)

    async def test_pending_locked_and_disabled_accounts_do_not_receive_reset_credentials(self):
        for user_status in (UserStatus.pending, UserStatus.locked, UserStatus.disabled):
            with self.subTest(status=user_status.value):
                user = SimpleNamespace(id=uuid4(), status=user_status, has_password=True,
                                       password_hash="fixture-hash", role="user")
                original = vars(user).copy()
                db, issue = await self.deliver_with_mock_database(user)
                issue.assert_not_awaited()
                db.commit.assert_not_awaited()
                self.assertEqual(vars(user), original)

    async def test_unknown_account_has_the_same_no_delivery_result(self):
        db, issue = await self.deliver_with_mock_database(None)
        issue.assert_not_awaited()
        db.commit.assert_not_awaited()

    async def test_active_password_account_is_eligible_for_reset_delivery(self):
        user = SimpleNamespace(id=uuid4(), status=UserStatus.active, has_password=True,
                               password_hash="fixture-hash", role="user")
        db, issue = await self.deliver_with_mock_database(user)
        issue.assert_awaited_once_with(db, user)
        db.commit.assert_awaited_once_with()

"""Password-reset unit tests: mocked SMTP/DB only, never a real inbox."""
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.core.email import EmailDeliveryError, password_reset_message
from app.core.config import settings
from app.models.enums import UserStatus
from app.schemas.auth import ResetPasswordRequest
from app.services import password_reset


class PasswordResetSchemaTests(unittest.TestCase):
    def test_request_requires_urlsafe_token_and_matching_strong_password(self):
        valid = ResetPasswordRequest(token="A" * 43, new_password="FixturePassword1!", confirm_password="FixturePassword1!")
        self.assertEqual(valid.token, "A" * 43)
        for payload in (
            {"token": "short", "new_password": "FixturePassword1!", "confirm_password": "FixturePassword1!"},
            {"token": "A" * 43, "new_password": "weak", "confirm_password": "weak"},
            {"token": "A" * 43, "new_password": "FixturePassword1!", "confirm_password": "OtherPassword1!"},
        ):
            with self.subTest(payload=payload), self.assertRaises(ValidationError):
                ResetPasswordRequest(**payload)


class PasswordResetServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_smtp_failure_revokes_only_new_hash_and_logs_no_recipient_or_token(self):
        db = SimpleNamespace(add=Mock(), flush=AsyncMock())
        user = SimpleNamespace(id=uuid4(), email="private@example.com", username="Fixture")
        with patch.object(password_reset, "send_password_reset_email", side_effect=EmailDeliveryError("authentication")):
            with self.assertLogs("phishdetect.password_reset", level="WARNING") as logs:
                self.assertFalse(await password_reset.issue_password_reset(db, user))
        row = db.add.call_args.args[0]
        self.assertEqual(len(row.token_hash), 64)
        self.assertIsNotNone(row.revoked_at)
        self.assertNotIn("private@example.com", str(logs.output))

    async def test_invalid_or_expired_token_cannot_change_password(self):
        class Result:
            def __init__(self, value): self.value = value
            def scalar_one_or_none(self): return self.value

        db = SimpleNamespace(execute=AsyncMock(return_value=Result(None)))
        with self.assertRaises(HTTPException) as caught:
            await password_reset.consume_password_reset(db, "A" * 43, "FixturePassword1!")
        self.assertEqual(caught.exception.status_code, 400)

        uid = uuid4()
        user = SimpleNamespace(id=uid, status=UserStatus.active, has_password=True)
        row = SimpleNamespace(user_id=uid, used_at=None, revoked_at=None, expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
        db = SimpleNamespace(execute=AsyncMock(side_effect=[Result(uid), Result(row)]), get=AsyncMock(return_value=user))
        with self.assertRaises(HTTPException):
            await password_reset.consume_password_reset(db, "A" * 43, "FixturePassword1!")
        self.assertFalse(hasattr(user, "password_hash"))

    async def test_google_only_account_never_receives_a_reset_email(self):
        user = SimpleNamespace(status=UserStatus.active, has_password=False)
        result = Mock(); result.scalar_one_or_none.return_value = user
        db = SimpleNamespace(execute=AsyncMock(return_value=result), commit=AsyncMock())
        context = AsyncMock(); context.__aenter__.return_value = db; context.__aexit__.return_value = False
        with patch.object(password_reset, "AsyncSessionLocal", return_value=context), \
             patch.object(password_reset, "issue_password_reset", new_callable=AsyncMock) as issue:
            await password_reset.deliver_password_reset("fixture@example.com")
        issue.assert_not_awaited(); db.commit.assert_not_awaited()


class PasswordResetEmailTests(unittest.TestCase):
    def test_email_uses_fragment_not_query_token(self):
        with patch.multiple(
            settings,
            VERIFICATION_WEB_ORIGIN="http://127.0.0.1:18010",
            SMTP_HOST="smtp.test.invalid",
            SMTP_FROM="PhishDetect AI <no-reply@phishdetect.test>",
        ):
            message = password_reset_message("fixture@example.com", "Fixture", "A" * 43)
        plain = message.get_body(preferencelist=("plain",)).get_content()
        self.assertIn("/reset-password#token=", plain)
        self.assertNotIn("/reset-password?token=", plain)

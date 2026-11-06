import asyncio
import logging
import smtplib
import unittest
from email.message import EmailMessage
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from fastapi import HTTPException
from redis.exceptions import ConnectionError as RedisConnectionError
from starlette.requests import Request

from app.core.config import Settings, settings
from app.core.email import EmailDeliveryError, _send, send_verification_email, verification_message
from app.main import _ensure_admin_account
from app.schemas.auth import RegisterRequest
from app.services import auth_rate_limit, email_verification


class EmailTemplateTests(unittest.TestCase):
    def setUp(self):
        self.patches = [patch.object(settings, name, value) for name, value in {
            'SMTP_HOST': '127.0.0.1', 'SMTP_FROM': 'PhishDetect AI <no-reply@phishdetect.test>',
            'VERIFICATION_WEB_ORIGIN': 'http://127.0.0.1:18010'}.items()]
        for p in self.patches: p.start()
        self.addCleanup(lambda: [p.stop() for p in self.patches])

    def test_multipart_escapes_html_and_uses_fragment_token(self):
        message = verification_message('fixture@example.com', '<img src=x onerror=alert(1)>', 'A' * 43)
        plain = message.get_body(preferencelist=('plain',)).get_content()
        html = message.get_body(preferencelist=('html',)).get_content()
        self.assertIn('/verify-email#token=', plain)
        self.assertNotIn('?token=', plain)
        self.assertNotIn('<img src=x', html)
        self.assertIn('&lt;img', html)
        self.assertNotIn('JWT', html)

    def test_no_host_header_or_arbitrary_http_origin(self):
        for origin in ['http://example.com', 'https://name:password@example.com', 'https://example.com/path', '']:
            with patch.object(settings, 'VERIFICATION_WEB_ORIGIN', origin), self.assertRaises(EmailDeliveryError):
                verification_message('fixture@example.com', 'Fixture', 'A' * 43)

    def test_recipient_header_injection_is_rejected(self):
        with self.assertRaises(ValueError):
            verification_message('fixture@example.com\r\nBcc: second@example.com', 'Fixture', 'A' * 43)

    def test_production_plain_smtp_is_rejected(self):
        with patch.object(settings, 'ENV', 'production'), patch.object(settings, 'SMTP_SECURITY', 'plain'), self.assertRaises(EmailDeliveryError):
            _send(EmailMessage())

    def test_admin_password_default_is_empty(self):
        self.assertEqual(Settings.model_fields['ADMIN_PASSWORD'].default, '')

    def test_normalization_keeps_plus_tags_and_dots(self):
        model = RegisterRequest(email='First.Last+TAG@EXAMPLE.COM', username='Fixture',
            password='FixturePassword1!', confirm_password='FixturePassword1!')
        self.assertEqual(model.email, 'first.last+tag@example.com')


class EmailFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_smtp_failure_does_not_expose_provider_text(self):
        with patch('app.core.email.verification_message', return_value=EmailMessage()), patch('app.core.email._send', side_effect=OSError('private-provider-password')):
            with self.assertRaises(EmailDeliveryError) as caught:
                await send_verification_email('fixture@example.com', 'Fixture', 'A' * 43)
            self.assertNotIn('private-provider-password', str(caught.exception))

    async def test_issue_failure_revokes_new_hash_without_logging_credentials(self):
        db = SimpleNamespace(add=Mock(), flush=AsyncMock())
        user = SimpleNamespace(id=uuid4(), email='fixture@example.com', username='Fixture')
        with patch.object(email_verification, 'send_verification_email', side_effect=EmailDeliveryError('private-password')):
            with self.assertLogs('phishdetect.email', level='WARNING') as logs:
                self.assertFalse(await email_verification.issue_verification(db, user))
        row = db.add.call_args.args[0]
        self.assertEqual(len(row.token_hash), 64)
        self.assertIsNotNone(row.revoked_at)
        self.assertNotIn(user.email, str(logs.output))
        self.assertNotIn('private-password', str(logs.output))

    async def test_redis_failure_fails_closed_and_cooldown_has_retry_after(self):
        req = Request({'type':'http', 'headers':[], 'client':('192.0.2.1',1)})
        client = AsyncMock()
        client.eval.side_effect = RedisConnectionError('private-redis-url')
        with patch.object(auth_rate_limit, 'auth_redis', return_value=client):
            with self.assertRaises(HTTPException) as caught:
                await auth_rate_limit.enforce_auth_limit(req, 'register', 'fixture@example.com')
            self.assertEqual(caught.exception.status_code, 503)
            self.assertNotIn('private-redis-url', caught.exception.detail)
        client.eval.side_effect = None
        client.eval.side_effect = [[1, 60], [0, 42]]
        with patch.object(auth_rate_limit, 'auth_redis', return_value=client):
            with self.assertRaises(HTTPException) as caught:
                await auth_rate_limit.enforce_auth_limit(req, 'resend', 'fixture@example.com')
            self.assertEqual(caught.exception.status_code, 429)
            self.assertEqual(caught.exception.headers['Retry-After'], '42')
        self.assertNotIn('fixture@example.com', str(client.mock_calls))

    async def test_weak_admin_password_is_not_logged_or_written(self):
        with patch.object(settings, 'ADMIN_EMAIL', 'admin@example.com'), patch.object(settings, 'ADMIN_PASSWORD', 'private-weak-fixture'), patch('app.main.AsyncSessionLocal') as factory:
            with self.assertLogs('phishdetect', level='ERROR') as logs:
                await _ensure_admin_account()
            factory.assert_not_called()
            self.assertNotIn('private-weak-fixture', str(logs.output))

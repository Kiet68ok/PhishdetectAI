"""SMTP configuration and password-reset mail tests use mocks only."""
import json
import smtplib
import unittest
from email.message import EmailMessage
from unittest.mock import Mock, patch

from app.core.config import settings
from app.core.email import EmailDeliveryError, _send
from app.services.email_diagnostics import email_configuration_status


class SMTPTransportTests(unittest.TestCase):
    def setUp(self):
        values = {
            "ENV": "development", "SMTP_HOST": "smtp.example.com", "SMTP_PORT": 587,
            "SMTP_SECURITY": "starttls", "SMTP_USERNAME": "fixture@example.com",
            "SMTP_PASSWORD": "fixture-app-password", "SMTP_TIMEOUT_SECONDS": 10,
            "SMTP_FROM": "PhishDetect AI <fixture@example.com>", "VERIFICATION_WEB_ORIGIN": "http://127.0.0.1:18010",
        }
        self.settings_patch = patch.multiple(settings, **values); self.settings_patch.start(); self.addCleanup(self.settings_patch.stop)
        self.connection = Mock(); self.connection.send_message.return_value = {}
        self.smtp = patch("app.core.email.smtplib.SMTP", return_value=self.connection); self.smtp.start(); self.addCleanup(self.smtp.stop)
        self.context = patch("app.core.email.ssl.create_default_context", return_value=Mock()); self.context.start(); self.addCleanup(self.context.stop)
        self.message = EmailMessage(); self.message["From"] = "fixture@example.com"; self.message["To"] = "recipient@example.com"; self.message.set_content("Fixture")

    def test_starttls_precedes_login_and_delivery(self):
        _send(self.message)
        self.connection.starttls.assert_called_once()
        self.connection.login.assert_called_once_with("fixture@example.com", "fixture-app-password")
        self.connection.send_message.assert_called_once_with(self.message)

    def test_auth_failure_is_sanitized(self):
        self.connection.login.side_effect = smtplib.SMTPAuthenticationError(535, b"provider-private-detail")
        with self.assertRaises(EmailDeliveryError) as caught:
            _send(self.message)
        self.assertEqual(caught.exception.reason_code, "authentication")
        self.assertNotIn("provider-private-detail", str(caught.exception))

    def test_diagnostics_never_include_credentials(self):
        result = email_configuration_status()
        rendered = json.dumps(result)
        self.assertEqual(result["configuration"], "valid")
        self.assertNotIn("fixture-app-password", rendered)
        self.assertNotIn("fixture@example.com", rendered)

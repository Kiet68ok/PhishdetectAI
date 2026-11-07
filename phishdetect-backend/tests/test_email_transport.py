"""Transport tests use mocks only: no network, inbox, or database access."""
import json
import smtplib
import ssl
import unittest
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call, patch
from uuid import uuid4

from app.core.config import settings
from app.core.email import EmailDeliveryError, _send, verification_message, password_reset_message
from app.services import email_verification, password_reset
from app.services.email_diagnostics import email_configuration_status


class SMTPTransportTests(unittest.TestCase):
    def setUp(self):
        values = {
            "ENV": "development", "SMTP_HOST": "smtp.example.com", "SMTP_PORT": 587,
            "SMTP_SECURITY": "starttls", "SMTP_USERNAME": "fixture@example.com",
            "SMTP_PASSWORD": "fixture-app-password", "SMTP_TIMEOUT_SECONDS": 10,
            "SMTP_FROM": "PhishDetect AI <fixture@example.com>",
        }
        for name, value in values.items():
            item = patch.object(settings, name, value)
            item.start()
            self.addCleanup(item.stop)
        self.connection = Mock()
        self.connection.send_message.return_value = {}
        smtp_patch = patch("app.core.email.smtplib.SMTP", return_value=self.connection)
        ssl_patch = patch("app.core.email.smtplib.SMTP_SSL", return_value=self.connection)
        context_patch = patch("app.core.email.ssl.create_default_context", return_value=Mock())
        self.smtp, self.smtp_ssl, self.context = smtp_patch.start(), ssl_patch.start(), context_patch.start()
        for item in (smtp_patch, ssl_patch, context_patch):
            self.addCleanup(item.stop)
        self.message = EmailMessage()
        self.message["From"] = "fixture@example.com"
        self.message["To"] = "recipient@example.com"
        self.message.set_content("Fixture")

    def test_starttls_happens_before_login_and_data(self):
        _send(self.message)
        self.smtp.assert_called_once_with("smtp.example.com", 587, timeout=10)
        self.smtp_ssl.assert_not_called()
        self.assertEqual(self.connection.mock_calls, [
            call.ehlo(), call.starttls(context=self.context.return_value), call.ehlo(),
            call.login("fixture@example.com", "fixture-app-password"),
            call.send_message(self.message), call.close(),
        ])

    def test_ssl_connects_with_verified_context_without_starttls(self):
        with patch.object(settings, "SMTP_SECURITY", "ssl"), patch.object(settings, "SMTP_PORT", 465):
            _send(self.message)
        self.smtp_ssl.assert_called_once_with("smtp.example.com", 465, timeout=10,
                                             context=self.context.return_value)
        self.smtp.assert_not_called()
        self.connection.starttls.assert_not_called()
        self.connection.login.assert_called_once()

    def test_unauthenticated_plain_mailpit_is_allowed(self):
        with patch.object(settings, "SMTP_SECURITY", "plain"), patch.object(settings, "SMTP_USERNAME", ""), patch.object(settings, "SMTP_PASSWORD", ""):
            _send(self.message)
        self.connection.starttls.assert_not_called()
        self.connection.login.assert_not_called()
        self.connection.send_message.assert_called_once()

    def test_invalid_or_partial_configuration_fails_before_connecting(self):
        cases = [
            {"SMTP_HOST": ""}, {"SMTP_HOST": "smtp://smtp.example.com"},
            {"SMTP_HOST": "smtp.example.com\r\n"}, {"SMTP_FROM": ""},
            {"SMTP_FROM": "not-an-address"}, {"SMTP_FROM": "one@example.com, two@example.com"},
            {"SMTP_FROM": "fixture@example.com\r\nBcc: other@example.com"},
            {"SMTP_USERNAME": ""}, {"SMTP_PASSWORD": ""},
            {"SMTP_SECURITY": "plain"},
            {"ENV": "production", "SMTP_SECURITY": "plain", "SMTP_USERNAME": "", "SMTP_PASSWORD": ""},
        ]
        for values in cases:
            with self.subTest(fields=sorted(values)), patch.multiple(settings, **values):
                with self.assertRaises(EmailDeliveryError) as caught:
                    _send(self.message)
                self.assertEqual(caught.exception.reason_code, "configuration")
        self.smtp.assert_not_called()
        self.smtp_ssl.assert_not_called()

    def test_provider_failures_have_only_allowlisted_codes_and_no_provider_context(self):
        cases = [
            ("login", smtplib.SMTPAuthenticationError(535, b"private-provider-detail"), "authentication"),
            ("starttls", smtplib.SMTPNotSupportedError("private-provider-detail"), "tls"),
            ("starttls", ssl.SSLError("private-provider-detail"), "tls"),
            ("send_message", smtplib.SMTPRecipientsRefused({"private-recipient": (550, b"private-provider-detail")}), "recipient"),
            ("send_message", smtplib.SMTPSenderRefused(550, b"private-provider-detail", "private-sender"), "sender"),
            ("send_message", smtplib.SMTPDataError(554, b"private-provider-detail"), "data"),
            ("send_message", smtplib.SMTPServerDisconnected("private-provider-detail"), "connection"),
            ("send_message", OSError("private-provider-detail"), "connection"),
        ]
        for method, error, reason in cases:
            with self.subTest(method=method, reason=reason):
                self.connection.reset_mock(side_effect=True)
                self.connection.send_message.return_value = {}
                getattr(self.connection, method).side_effect = error
                with self.assertRaises(EmailDeliveryError) as caught:
                    _send(self.message)
                safe = caught.exception
                self.assertEqual(safe.reason_code, reason)
                self.assertNotIn("private-", str(safe))
                self.assertIsNone(safe.__context__)
                self.assertIsNone(safe.__cause__)
                self.connection.close.assert_called_once()

    def test_connection_failure_is_sanitized(self):
        self.smtp.side_effect = TimeoutError("private-provider-detail")
        with self.assertRaises(EmailDeliveryError) as caught:
            _send(self.message)
        self.assertEqual(caught.exception.reason_code, "connection")
        self.assertIsNone(caught.exception.__context__)
        self.connection.close.assert_not_called()

    def test_gmail_authentication_failure_never_falls_back_to_mailpit(self):
        with patch.object(settings, "SMTP_HOST", "smtp.gmail.com"):
            self.connection.login.side_effect = smtplib.SMTPAuthenticationError(535, b"private-provider-detail")
            with self.assertRaises(EmailDeliveryError) as caught:
                _send(self.message)
        self.assertEqual(caught.exception.reason_code, "authentication")
        self.smtp.assert_called_once_with("smtp.gmail.com", 587, timeout=10)
        self.smtp_ssl.assert_not_called()
        self.connection.send_message.assert_not_called()
        self.assertNotIn("private-", str(caught.exception))

    def test_gmail_requires_credentials_and_sender_matching_the_authenticated_account(self):
        for changes in (
            {"SMTP_USERNAME": "", "SMTP_PASSWORD": ""},
            {"SMTP_FROM": "PhishDetect AI <no-reply@phishdetect.local>"},
        ):
            with self.subTest(fields=sorted(changes)), patch.multiple(settings, SMTP_HOST="smtp.gmail.com", **changes):
                with self.assertRaises(EmailDeliveryError) as caught:
                    _send(self.message)
                self.assertEqual(caught.exception.reason_code, "configuration")
        self.smtp.assert_not_called()
        self.smtp_ssl.assert_not_called()

    def test_returned_recipient_refusal_is_failure(self):
        self.connection.send_message.return_value = {"private-recipient": (550, b"private-provider-detail")}
        with self.assertRaises(EmailDeliveryError) as caught:
            _send(self.message)
        self.assertEqual(caught.exception.reason_code, "recipient")
        self.assertNotIn("private-", str(caught.exception))

    def test_cleanup_disconnect_does_not_undo_smtp_acceptance(self):
        self.connection.close.side_effect = smtplib.SMTPServerDisconnected("private-provider-detail")
        _send(self.message)
        self.connection.send_message.assert_called_once()

    def test_cleanup_disconnect_does_not_mask_authentication_failure(self):
        self.connection.login.side_effect = smtplib.SMTPAuthenticationError(535, b"private-provider-detail")
        self.connection.close.side_effect = OSError("private-cleanup-detail")
        with self.assertRaises(EmailDeliveryError) as caught:
            _send(self.message)
        self.assertEqual(caught.exception.reason_code, "authentication")

    def test_unknown_error_details_are_discarded(self):
        error = EmailDeliveryError("private-provider-detail")
        self.assertEqual(error.reason_code, "transport")
        self.assertNotIn("private-", str(error))
        self.assertNotIn("private-", repr(error.__dict__))


class SafeDeliveryLogTests(unittest.IsolatedAsyncioTestCase):
    async def test_both_services_log_a_safe_reason_without_sensitive_details(self):
        for service, sender, issue, logger in [
            (email_verification, "send_verification_email", "issue_verification", "phishdetect.email"),
            (password_reset, "send_password_reset_email", "issue_password_reset", "phishdetect.password_reset"),
        ]:
            with self.subTest(service=service.__name__):
                db = SimpleNamespace(add=Mock(), flush=AsyncMock())
                user = SimpleNamespace(id=uuid4(), email="private-recipient@example.com", username="Fixture")
                with patch.object(service, sender, side_effect=EmailDeliveryError("authentication")):
                    with self.assertLogs(logger, level="WARNING") as logs:
                        self.assertFalse(await getattr(service, issue)(db, user))
                self.assertIn("reason=authentication", str(logs.output))
                self.assertNotIn("private-recipient", str(logs.output))
                self.assertIsNotNone(db.add.call_args.args[0].revoked_at)


class EmailConfigurationDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        item = patch.multiple(settings, ENV="development", SMTP_HOST="smtp.example.com", SMTP_PORT=587,
                              SMTP_SECURITY="starttls", SMTP_USERNAME="fixture@example.com",
                              SMTP_PASSWORD="fixture-app-password", SMTP_FROM="Fixture <fixture@example.com>",
                              VERIFICATION_WEB_ORIGIN="http://127.0.0.1:18000")
        item.start()
        self.addCleanup(item.stop)

    def test_mailpit_reports_local_capture_without_claiming_delivery(self):
        with patch.multiple(settings, SMTP_HOST="mailpit", SMTP_PORT=1025,
                            SMTP_SECURITY="plain", SMTP_USERNAME="", SMTP_PASSWORD=""):
            result = email_configuration_status()
        self.assertEqual(result["configuration"], "valid")
        self.assertEqual(result["transport"], "mailpit")
        self.assertEqual(result["delivery_scope"], "local_capture_only")
        for name in ("smtp_acceptance", "provider_delivery", "gmail_inbox_receipt"):
            self.assertEqual(result[name], "not_tested")

    def test_external_smtp_reports_configuration_without_connecting_or_exposing_values(self):
        with patch("app.core.email.smtplib.SMTP") as smtp, patch("app.core.email.smtplib.SMTP_SSL") as smtp_ssl:
            result = email_configuration_status()
        smtp.assert_not_called()
        smtp_ssl.assert_not_called()
        self.assertEqual(result["configuration"], "valid")
        self.assertEqual(result["transport"], "smtp")
        self.assertEqual(result["gmail_inbox_receipt"], "not_tested")
        self.assertNotIn("fixture-app-password", json.dumps(result))
        self.assertNotIn("fixture@example.com", json.dumps(result))

    def test_gmail_selection_is_identifiable_without_printing_credentials(self):
        with patch.object(settings, "SMTP_HOST", "smtp.gmail.com"), patch("app.core.email.smtplib.SMTP") as smtp:
            result = email_configuration_status()
        self.assertEqual(result["smtp_service"], "gmail")
        self.assertEqual(result["transport"], "smtp")
        self.assertEqual(result["smtp_security"], "starttls")
        self.assertNotIn("fixture-app-password", json.dumps(result))
        smtp.assert_not_called()

    def test_invalid_configuration_reports_only_a_safe_reason(self):
        with patch.object(settings, "SMTP_PASSWORD", ""):
            result = email_configuration_status()
        self.assertEqual(result["configuration"], "invalid")
        self.assertEqual(result["reason_code"], "configuration")

    def test_malformed_origin_does_not_produce_traceback_or_leak_url(self):
        for origin in ("https://private-user:private-password@[invalid", "https://example.com:invalid"):
            with self.subTest(kind="invalid-origin"), patch.object(settings, "VERIFICATION_WEB_ORIGIN", origin):
                result = email_configuration_status()
                self.assertEqual(result["configuration"], "invalid")
                self.assertEqual(result["reason_code"], "configuration")
                self.assertNotIn("private-", json.dumps(result))

    def test_both_templates_have_date_and_unique_message_ids_without_tokens(self):
        ids = []
        for builder in (verification_message, password_reset_message):
            message = builder("recipient@example.com", "Fixture", "A" * 43)
            self.assertIsNotNone(parsedate_to_datetime(str(message["Date"])).tzinfo)
            message_id = str(message["Message-ID"])
            self.assertTrue(message_id.endswith("@example.com>"))
            self.assertNotIn("A" * 43, message_id)
            ids.append(message_id)
        self.assertNotEqual(ids[0], ids[1])

    def test_branded_multipart_templates_accept_gmail_outlook_and_school_recipients(self):
        for domain in ("gmail.com", "outlook.com", "fpt.edu.vn"):
            for builder in (verification_message, password_reset_message):
                with self.subTest(domain=domain, template=builder.__name__):
                    message = builder("fixture@" + domain, "Fixture", "A" * 43)
                    self.assertEqual(str(message["To"]), "fixture@" + domain)
                    plain = message.get_body(preferencelist=("plain",)).get_content()
                    markup = message.get_body(preferencelist=("html",)).get_content()
                    self.assertIn("PhishDetect AI", plain)
                    self.assertIn("PhishDetect AI", markup)
                    expected = "Xác minh tài khoản" if builder is verification_message else "Đặt lại mật khẩu"
                    self.assertIn(expected, markup)
                    for phrase in ("đồ án tốt nghiệp", "bản demo", "nghiên cứu thử nghiệm", "mailpit", "local test"):
                        self.assertNotIn(phrase, (plain + markup).casefold())

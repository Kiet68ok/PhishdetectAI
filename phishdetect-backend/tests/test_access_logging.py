import logging
import unittest

from app.core.logging import AccessQueryFilter


class AccessLoggingTests(unittest.TestCase):
    def test_sensitive_query_is_removed_but_route_method_status_are_retained(self):
        for target in (
            "/api/auth/verify-email?token=fixture-activation-secret",
            "/api/history?keyword=private-email-subject&page=1",
        ):
            original = ("127.0.0.1:1000", "GET", target, "1.1", 200)
            record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0,
                                       '%s - "%s %s HTTP/%s" %d', original, None)
            self.assertTrue(AccessQueryFilter().filter(record))
            message = record.getMessage()
            self.assertIn(target.split("?")[0] + "?[redacted]", message)
            self.assertNotIn(target.split("?")[1], message)
            self.assertIn("HTTP/1.1", message)
            self.assertIn("200", message)
            self.assertEqual(original[2], target)

    def test_non_query_and_other_log_shapes_are_unchanged(self):
        for args in (("local", "POST", "/api/check-email", "1.1", 200), ("message",), None):
            record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, "%s", args, None)
            AccessQueryFilter().filter(record)
            self.assertEqual(record.args, args)

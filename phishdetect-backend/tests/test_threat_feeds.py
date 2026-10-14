import bz2
import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import httpx

from app.models.enums import SyncRunStatus
from app.services.blacklist_service import hash_url, normalize_url
from app.services.threat_feed_service import (
    PHISHTANK_USER_AGENT,
    _parse_phishtank_entries,
    _phishtank_feed_url,
    _sync_error,
    _valid_urls,
    next_sync_time,
    sync_due_feeds,
    sync_phishtank,
)


class FeedMatchingTests(unittest.TestCase):
    def test_distinct_resources_do_not_merge(self):
        for a, b in [
            ("/Login", "/login"), ("/?token=A", "/?token=a"),
            ("/login/", "/login"), ("/#Login", "/#login"),
            ("/a%2Fb", "/a/b"), ("/login?", "/login"),
            ("/?a=1&b=2", "/?b=2&a=1"),
        ]:
            with self.subTest(a=a, b=b):
                self.assertNotEqual(hash_url(normalize_url("https://example.com" + a)),
                                    hash_url(normalize_url("https://example.com" + b)))

    def test_host_case_and_root_slash_are_equivalent(self):
        for url in ["example.com", "http://EXAMPLE.com", "https://example.com/"]:
            self.assertEqual(normalize_url(url), "example.com/")
        self.assertEqual(normalize_url("HTTPS://EXAMPLE.COM/Ab?X=Y#Z"), "example.com/Ab?X=Y#Z")

    def test_invalid_feed_entries_never_become_indicators(self):
        urls = ["https://example.com/A", "http://EXAMPLE.com/A", "file:///x", "<html>error</html>",
                "https://example.com:bad", None, "https://u:p@example.com/", "https://example.com/a\nB"]
        self.assertEqual(_valid_urls(urls), ["example.com/A"])
        with self.assertRaises(ValueError):
            _valid_urls(["<html>service unavailable</html>"])
        with self.assertRaises(ValueError):
            _valid_urls([])

    def test_legacy_hash_cannot_match_new_hash(self):
        url = "example.com/login"
        self.assertNotEqual(hash_url(url), hashlib.sha256(url.encode()).hexdigest())

    def test_error_message_does_not_expose_feed_credentials(self):
        req = httpx.Request("GET", "https://example.com/feed?app_key=private-key")
        error = httpx.HTTPStatusError("private-key", request=req, response=httpx.Response(403, request=req))
        self.assertIn("403", _sync_error(error))
        self.assertNotIn("private-key", _sync_error(error))
        self.assertNotIn("private-key", _sync_error(ValueError("private-key")))

    def test_phishtank_key_uses_documented_compressed_feed_path(self):
        self.assertEqual(
            _phishtank_feed_url(
                "https://data.phishtank.com/data/online-valid.json",
                "app/key",
            ),
            "https://data.phishtank.com/data/app%2Fkey/online-valid.json.bz2",
        )
        self.assertEqual(
            _phishtank_feed_url(
                "https://data.phishtank.com/data",
                "",
            ),
            "https://data.phishtank.com/data",
        )

    def test_phishtank_parser_accepts_json_and_bzip2_json(self):
        entries = [{"url": "https://example.com", "verified": "yes"}]
        content = json.dumps(entries).encode()
        self.assertEqual(_parse_phishtank_entries(content), entries)
        self.assertEqual(_parse_phishtank_entries(bz2.compress(content)), entries)
        with self.assertRaises(ValueError):
            _parse_phishtank_entries(json.dumps({"url": "https://example.com"}).encode())

class _AsyncNullContext:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return False


class FeedScheduleTests(unittest.IsolatedAsyncioTestCase):
    async def test_phishtank_request_uses_descriptive_user_agent_and_key_path(self):
        response = httpx.Response(200, json=[], request=httpx.Request("GET", "https://data.phishtank.com"))
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.get.return_value = response
        db = SimpleNamespace(
            add=Mock(),
            flush=AsyncMock(),
            begin_nested=Mock(return_value=_AsyncNullContext()),
            commit=AsyncMock(),
        )
        with patch("app.services.threat_feed_service.settings.PHISHTANK_API_KEY", "sample-key"), \
             patch("app.services.threat_feed_service.settings.PHISHTANK_FEED_URL",
                   "https://data.phishtank.com/data/online-valid.json"), \
             patch("app.services.threat_feed_service.httpx.AsyncClient", return_value=client) as client_factory, \
             patch("app.services.threat_feed_service._upsert_indicators", new_callable=AsyncMock, return_value=0):
            await sync_phishtank(db)

        self.assertEqual(
            client_factory.call_args.kwargs["headers"]["User-Agent"],
            PHISHTANK_USER_AGENT,
        )
        client.get.assert_awaited_once_with(
            "https://data.phishtank.com/data/sample-key/online-valid.json.bz2"
        )

    def test_each_success_waits_12_hours_and_failure_retries_after_one(self):
        now = datetime.now(timezone.utc)
        run = SimpleNamespace(normalization_version=2, completed_at=now, started_at=now,
                              status=SyncRunStatus.completed)
        self.assertEqual(next_sync_time(run, now), now + timedelta(hours=12))
        run.status = SyncRunStatus.failed
        self.assertEqual(next_sync_time(run, now), now + timedelta(hours=1))
        run.status, run.completed_at = SyncRunStatus.running, None
        self.assertEqual(next_sync_time(run, now), now + timedelta(hours=1))

    def test_empty_or_legacy_database_refreshes_immediately(self):
        now = datetime.now(timezone.utc)
        self.assertEqual(next_sync_time(None, now), now)
        self.assertEqual(next_sync_time(SimpleNamespace(normalization_version=1), now), now)

    async def test_recent_success_of_one_source_does_not_suppress_the_other(self):
        now = datetime.now(timezone.utc)
        recent = SimpleNamespace(normalization_version=2, completed_at=now, started_at=now,
                                 status=SyncRunStatus.completed)
        db = SimpleNamespace(execute=AsyncMock(side_effect=[
            SimpleNamespace(scalar_one_or_none=lambda: recent),
            SimpleNamespace(scalar_one_or_none=lambda: None),
        ]))
        with patch("app.services.threat_feed_service.settings.PHISHTANK_ENABLED", True), \
             patch("app.services.threat_feed_service.sync_openphish", new_callable=AsyncMock) as op, \
             patch("app.services.threat_feed_service.sync_phishtank", new_callable=AsyncMock) as pt:
            await sync_due_feeds(db)
        op.assert_not_awaited()
        pt.assert_awaited_once_with(db)


if __name__ == "__main__":
    unittest.main()

"""Offline OIDC verification with locally generated test signing keys, never Google credentials."""
import hashlib
import base64
import logging
import time
import unittest
from urllib.parse import parse_qs, urlsplit
from unittest.mock import AsyncMock, patch

import httpx
from joserfc import jwt
from joserfc.jwk import RSAKey
from starlette.requests import Request

from app.core.config import settings
from app.core.security import verify_password
from app.core.logging import AccessQueryFilter
from app.services import google_oauth as oauth


class GoogleOIDCUnit(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = RSAKey.generate_key(2048, parameters={"kid": "unit-test-key"})
        cls.jwks = {"keys": [cls.key.as_dict()]}

    def setUp(self):
        self.config = patch.multiple(settings, GOOGLE_OAUTH_ENABLED=True,
            GOOGLE_CLIENT_ID="unit-test-client", GOOGLE_CLIENT_SECRET="unit-test-only",
            GOOGLE_REDIRECT_URI="http://127.0.0.1:18010/api/auth/google/callback")
        self.config.start()
        self.addCleanup(self.config.stop)

    def claims(self, **changes):
        now = int(time.time())
        return {"iss": "https://accounts.google.com", "aud": "unit-test-client", "sub": "unit-sub",
            "iat": now, "exp": now + 300, "nonce": "unit-nonce", "email": "fixture@example.com",
            "email_verified": True, **changes}

    def token(self, claims=None, key=None):
        return jwt.encode({"alg": "RS256", "kid": "unit-test-key"}, claims or self.claims(), key or self.key)

    def test_real_signature_and_verified_identity(self):
        identity = oauth.verify_id_token(self.token(), self.jwks, "unit-nonce", "")
        self.assertEqual(identity, {"sub": "unit-sub", "email": "fixture@example.com"})

    def test_bad_signature_is_rejected(self):
        other = RSAKey.generate_key(2048, parameters={"kid": "unit-test-key"})
        raw_token = self.token(key=other)
        with self.assertLogs("phishdetect.oauth", level="WARNING") as logs, \
             self.assertRaises(oauth.OAuthFailure):
            oauth.verify_id_token(raw_token, self.jwks, "unit-nonce", "")
        message = "\n".join(logs.output)
        self.assertIn("stage=signature_or_token_decode", message)
        self.assertNotIn(raw_token, message)

    def test_invalid_audience_logs_claim_name_without_value(self):
        raw_token = self.token(self.claims(aud="attacker"))
        with self.assertLogs("phishdetect.oauth", level="WARNING") as logs, \
             self.assertRaises(oauth.OAuthFailure):
            oauth.verify_id_token(raw_token, self.jwks, "unit-nonce", "")
        message = "\n".join(logs.output)
        self.assertIn("stage=oidc_claim_validation", message)
        self.assertIn("claim=aud", message)
        self.assertNotIn("attacker", message)

    def test_invalid_claims_fail_closed(self):
        for changes in ({"aud": "attacker"}, {"iss": "https://evil.example"}, {"exp": int(time.time()) - 60},
                        {"nonce": "wrong"}, {"email_verified": False}, {"email_verified": "true"},
                        {"sub": ""}, {"email": "not-an-email"}, {"azp": "wrong"}, {"iat": int(time.time()) + 3600}):
            with self.subTest(changes=changes), self.assertRaises(oauth.OAuthFailure):
                oauth.verify_id_token(self.token(self.claims(**changes)), self.jwks, "unit-nonce", "")

    def test_missing_required_claims(self):
        for name in ("nonce", "email", "sub", "iss", "aud", "exp", "iat", "email_verified"):
            claims = self.claims(); del claims[name]
            with self.subTest(name=name), self.assertRaises(oauth.OAuthFailure):
                oauth.verify_id_token(self.token(claims), self.jwks, "unit-nonce", "")

    def test_null_password_never_authenticates(self):
        self.assertFalse(verify_password("Anything123!", None))

    async def test_link_locks_user_before_session_and_rejects_revoked_session(self):
        from datetime import datetime, timedelta, timezone
        from types import SimpleNamespace
        from uuid import uuid4
        from app.models.user import User, AuthSession
        from app.models.enums import UserStatus
        from app.services.google_accounts import active_link_user
        uid, sid = uuid4(), uuid4()
        account = SimpleNamespace(id=uid, status=UserStatus.active, password_hash="fixture-hash")
        session = SimpleNamespace(user_id=uid, revoked_at=None, expires_at=datetime.now(timezone.utc) + timedelta(minutes=5))
        db = SimpleNamespace(get=AsyncMock(side_effect=[account, session]))
        result = await active_link_user(db, {"uid": str(uid), "sid": str(sid)})
        self.assertIs(result, account)
        self.assertEqual([call.args[0] for call in db.get.await_args_list], [User, AuthSession])
        self.assertTrue(all(call.kwargs["with_for_update"] for call in db.get.await_args_list))
        session.revoked_at = datetime.now(timezone.utc)
        db.get = AsyncMock(side_effect=[account, session])
        with self.assertRaises(oauth.OAuthFailure) as caught:
            await active_link_user(db, {"uid": str(uid), "sid": str(sid)})
        self.assertEqual(caught.exception.code, "reauth_required")

    def test_configuration_and_origin_restrictions(self):
        self.assertTrue(oauth.configured())
        for uri in ("http://example.com/api/auth/google/callback", "https://x.test/wrong",
                    "https://u:p@x.test/api/auth/google/callback", "https://x.test/api/auth/google/callback?next=evil"):
            with self.subTest(uri=uri), patch.object(settings, "GOOGLE_REDIRECT_URI", uri):
                self.assertFalse(oauth.configured())
        with patch.object(settings, "ENV", "production"):
            self.assertFalse(oauth.configured())
        with patch.object(settings, "GOOGLE_CLIENT_SECRET", ""):
            self.assertFalse(oauth.configured())

    def test_origin_is_required_for_post(self):
        from fastapi import HTTPException
        for headers in ([], [(b"origin", b"https://evil.example")]):
            with self.assertRaises(HTTPException):
                oauth.check_origin(Request({"type": "http", "headers": headers}))

    async def test_start_sends_pkce_nonce_and_fixed_redirect(self):
        captured = {}
        async def save(kind, browser, data, ttl):
            captured.update(data); return "S" * 43
        with patch.object(oauth, "store_ticket", side_effect=save):
            url = await oauth.start_transaction("B" * 43, "/")
        query = parse_qs(urlsplit(url).query)
        self.assertEqual(query["response_type"], ["code"])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        expected = base64.urlsafe_b64encode(hashlib.sha256(captured["verifier"].encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(query["code_challenge"], [expected])
        self.assertEqual(query["nonce"], [captured["nonce"]])
        self.assertNotIn(captured["verifier"], url)
        self.assertNotIn("client_secret", query)
        self.assertEqual(query["redirect_uri"], [settings.GOOGLE_REDIRECT_URI])

    async def test_open_redirect_rejected_before_store(self):
        with patch.object(oauth, "store_ticket", new_callable=AsyncMock) as save:
            for target in ("https://evil.example", "//evil.example", "/\\evil.example", "/profile?next=evil"):
                with self.assertRaises(oauth.OAuthFailure):
                    await oauth.start_transaction("B" * 43, target)
            save.assert_not_called()

    async def test_redis_failure_does_not_bypass_oauth_guards(self):
        from redis.exceptions import ConnectionError
        from fastapi import HTTPException
        broken = AsyncMock()
        broken.set.side_effect = ConnectionError("private connection details")
        broken.eval.side_effect = ConnectionError("private connection details")
        with patch.object(oauth, "oauth_redis", return_value=broken):
            with self.assertRaises(oauth.OAuthFailure) as caught:
                await oauth.store_ticket("state", "B" * 43, {}, 60)
            self.assertEqual(str(caught.exception), "unavailable")
            with self.assertRaises(oauth.OAuthFailure):
                await oauth.consume_ticket("state", "S" * 43, "B" * 43)
            with self.assertRaises(HTTPException) as caught_http:
                await oauth.rate_limit(Request({"type": "http", "headers": [], "client": ("192.0.2.1", 1)}), "start")
            self.assertEqual(caught_http.exception.status_code, 503)

    async def test_code_exchange_uses_pkce_and_signature_verification(self):
        requests = []
        def provider(request):
            requests.append(request.url.host)
            if str(request.url) == oauth.JWKS_URL:
                return httpx.Response(200, json=self.jwks)
            self.assertEqual(str(request.url), oauth.TOKEN_URL)
            body = parse_qs(request.content.decode())
            if body.get("code_verifier") != ["expected-verifier"]:
                return httpx.Response(400, json={"error": "invalid_grant", "error_description": "DO-NOT-LOG-TOKEN"})
            return httpx.Response(200, json={"token_type": "Bearer", "access_token": "unit-access",
                "expires_in": 300, "id_token": self.token()})
        transport = httpx.MockTransport(provider)
        original_oauth = oauth.client
        with patch.object(oauth, "client", side_effect=lambda **kw: original_oauth(transport=transport, **kw)), \
             patch.object(oauth, "fetch_jwks", new_callable=AsyncMock, return_value=self.jwks):
            self.assertEqual((await oauth.exchange_identity("unit-code", {"verifier": "expected-verifier", "nonce": "unit-nonce"}))["sub"], "unit-sub")
            with self.assertLogs("phishdetect.oauth", level="WARNING") as logs, self.assertRaises(oauth.OAuthFailure):
                await oauth.exchange_identity("unit-code", {"verifier": "wrong", "nonce": "unit-nonce"})
            self.assertNotIn("DO-NOT-LOG-TOKEN", "".join(logs.output))
            self.assertNotIn("unit-code", "".join(logs.output))
        self.assertEqual(set(requests), {"oauth2.googleapis.com"})

    def test_access_log_removes_callback_code_and_state(self):
        record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, "%s %s %s %s %s",
            ("client", "GET", "/api/auth/google/callback?code=secret-code&state=secret-state", "1.1", 303), None)
        AccessQueryFilter().filter(record)
        self.assertNotIn("secret-code", record.getMessage())
        self.assertNotIn("secret-state", record.getMessage())

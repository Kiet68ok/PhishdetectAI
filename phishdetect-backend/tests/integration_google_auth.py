"""Isolated PostgreSQL/Redis integration; Google exchange is explicitly mocked."""
import asyncio
import hashlib
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
from sqlalchemy import func, select, text

from auth_test_local import assert_isolated
assert_isolated()  # Refuse collection against main DB, Redis or C3.

from app.core.config import settings
from app.core.database import AsyncSessionLocal, Base, engine
from app.core.security import hash_password
from app.main import app
from app.models.auth_identity import AuthIdentity
from app.models.user import User, AuthSession
from app.models.enums import UserStatus, UserRole
from app.services import google_oauth as oauth

ORIGIN = "http://127.0.0.1:18010"


class GoogleIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        asyncio.get_running_loop().slow_callback_duration = 1
        self.config = patch.multiple(settings, GOOGLE_OAUTH_ENABLED=True, GOOGLE_CLIENT_ID="integration-fixture-client",
            GOOGLE_CLIENT_SECRET="integration-fixture-only", GOOGLE_REDIRECT_URI=ORIGIN + "/api/auth/google/callback",
            GOOGLE_OAUTH_REQUESTS_PER_MINUTE=100)
        self.config.start()
        self.name = "oauth_" + uuid4().hex
        self.identity = {"sub": self.name, "email": self.name + "@example.com"}
        self.client = self.browser()
        self.exchange = patch.object(oauth, "exchange_identity", new_callable=AsyncMock, return_value=self.identity)
        self.provider = self.exchange.start()

    def browser(self):
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app,
            client=("2001:db8::" + uuid4().hex[:4] + ":" + uuid4().hex[:4], 1234)),
            base_url=ORIGIN, headers={"Origin": ORIGIN})

    async def asyncTearDown(self):
        self.exchange.stop(); self.config.stop()
        await self.client.aclose()
        if oauth.oauth_redis.cache_info().currsize:
            await oauth.oauth_redis().aclose(); oauth.oauth_redis.cache_clear()
        await engine.dispose()

    async def begin(self, client=None, link=None):
        client = client or self.client
        r = await client.post("/api/auth/google/link/start" if link else "/api/auth/google/start",
            json={"current_password": "FixtureGoogle123!"} if link else {"next": "/"}, headers=link or {})
        self.assertEqual(r.status_code, 200)
        self.assertIn("HttpOnly", r.headers["set-cookie"])
        self.assertIn("SameSite=lax", r.headers["set-cookie"])
        return parse_qs(urlsplit(r.json()["authorization_url"]).query)["state"][0]

    async def callback(self, state, client=None, **params):
        return await (client or self.client).get("/api/auth/google/callback", params={"state": state, "code": "fixture-code", **params})

    async def complete(self, client=None):
        return await (client or self.client).post("/api/auth/google/complete", json={})

    async def account(self, role=UserRole.user, status=UserStatus.active):
        async with AsyncSessionLocal() as db:
            user = User(email=self.identity["email"], username=self.name, password_hash=hash_password("FixtureGoogle123!"),
                        role=role, status=status)
            db.add(user); await db.commit()
            return user.id, user.password_hash

    async def password_login(self):
        response = await self.client.post("/api/auth/login", json={"email": self.identity["email"], "password": "FixtureGoogle123!"})
        self.assertEqual(response.status_code, 200)
        return {"Authorization": "Bearer " + response.json()["access_token"]}, response.json()

    async def test_new_google_account_session_and_replay(self):
        state = await self.begin()
        r = await self.callback(state)
        self.assertEqual(r.status_code, 303)
        self.assertEqual(r.headers["location"], ORIGIN + "/auth/google/complete")
        self.assertEqual(r.headers["cache-control"], "no-store")
        complete = await self.complete()
        self.assertEqual(complete.status_code, 200)
        tokens = complete.json()
        headers = {"Authorization": "Bearer " + tokens["access_token"]}
        me = (await self.client.get("/api/auth/me", headers=headers)).json()
        self.assertEqual(me["role"], "user"); self.assertFalse(me["has_password"])
        async with AsyncSessionLocal() as db:
            user = (await db.execute(select(User).where(User.email == self.identity["email"]))).scalar_one()
            self.assertIsNone(user.password_hash); self.assertEqual(user.email_verified_via, "google")
            self.assertIsNotNone(user.email_verified_at)
        self.assertEqual((await self.complete()).status_code, 400)
        self.assertIn("error=expired", (await self.callback(state)).headers["location"])
        self.provider.assert_awaited_once()
        self.assertEqual((await self.client.post("/api/auth/login", json={"email": me["email"], "password": "Anything123!"})).status_code, 401)
        self.assertEqual((await self.client.put("/api/auth/change-password", headers=headers,
            json={"current_password": "Anything123!", "new_password": "NewPassword123!"})).status_code, 400)
        self.assertEqual((await self.client.get("/api/admin/stats", headers=headers)).status_code, 403)
        self.assertEqual((await self.client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})).status_code, 200)
        self.assertEqual((await self.client.post("/api/auth/logout", headers=headers, json={"refresh_token": tokens["refresh_token"]})).status_code, 204)
        self.assertEqual((await self.client.get("/api/auth/me", headers=headers)).status_code, 401)

    async def test_wrong_browser_cannot_consume_state_or_completion(self):
        state = await self.begin()
        async with self.browser() as other:
            self.assertIn("error=expired", (await self.callback(state, other)).headers["location"])
            self.provider.assert_not_awaited()
            self.assertNotIn("error", (await self.callback(state)).headers["location"])
            other.cookies.set(oauth.COMPLETE_COOKIE, self.client.cookies.get(oauth.COMPLETE_COOKIE), domain="127.0.0.1", path=oauth.COOKIE_PATH)
            self.assertEqual((await self.complete(other)).status_code, 400)
            self.assertEqual((await self.complete()).status_code, 200)

    async def test_stale_callback_cannot_clear_new_flow_in_shared_browser(self):
        # Tabs share one cookie jar: the most recently started flow is current.
        old_state = await self.begin()
        current_state = await self.begin()
        current_browser = self.client.cookies.get(oauth.BROWSER_COOKIE)
        stale = await self.callback(old_state)
        self.assertIn("error=expired", stale.headers["location"])
        self.assertNotIn("set-cookie", stale.headers)
        self.assertEqual(self.client.cookies.get(oauth.BROWSER_COOKIE), current_browser)
        self.provider.assert_not_awaited()
        self.assertNotIn("error", (await self.callback(current_state)).headers["location"])
        completion = self.client.cookies.get(oauth.COMPLETE_COOKIE)
        stale = await self.callback(old_state)
        self.assertNotIn("set-cookie", stale.headers)
        self.assertEqual(self.client.cookies.get(oauth.COMPLETE_COOKIE), completion)
        self.assertEqual((await self.complete()).status_code, 200)

    async def test_failed_completion_does_not_clear_new_browser_cookie(self):
        state = await self.begin()
        await self.callback(state)
        browser = self.client.cookies.get(oauth.BROWSER_COOKIE)
        completion = self.client.cookies.get(oauth.COMPLETE_COOKIE)
        failed = await self.client.post("/api/auth/google/complete", json={}, headers={
            "Cookie": oauth.BROWSER_COOKIE + "=" + "A" * 43 + "; " + oauth.COMPLETE_COOKIE + "=" + completion})
        self.assertEqual(failed.status_code, 400)
        self.assertNotIn("set-cookie", failed.headers)
        self.assertEqual(self.client.cookies.get(oauth.BROWSER_COOKIE), browser)
        self.assertEqual((await self.complete()).status_code, 200)

    async def test_wrong_expired_state_and_expired_completion(self):
        state = await self.begin()
        self.assertIn("error=expired", (await self.callback("Z" * 43)).headers["location"])
        state = await self.begin()
        await oauth.oauth_redis().pexpire("auth:google:v1:state:" + oauth.digest(state), 1)
        await asyncio.sleep(.02)
        self.assertIn("error=expired", (await self.callback(state)).headers["location"])
        self.provider.assert_not_awaited()
        state = await self.begin(); await self.callback(state)
        ticket = self.client.cookies.get(oauth.COMPLETE_COOKIE)
        await oauth.oauth_redis().pexpire("auth:google:v1:complete:" + oauth.digest(ticket), 1)
        await asyncio.sleep(.02)
        self.assertEqual((await self.complete()).status_code, 400)

    async def test_cancel_and_provider_failure_do_not_create_users(self):
        state = await self.begin()
        self.assertIn("error=cancelled", (await self.callback(state, error="access_denied")).headers["location"])
        self.provider.assert_not_awaited()
        state = await self.begin(); self.provider.side_effect = oauth.OAuthFailure("invalid_identity")
        self.assertIn("error=invalid_identity", (await self.callback(state)).headers["location"])
        async with AsyncSessionLocal() as db:
            self.assertEqual((await db.execute(select(func.count()).select_from(User).where(User.email == self.identity["email"]))).scalar(), 0)

    async def test_csrf_redirect_disabled_and_rate_limit(self):
        for endpoint, body in (("start", {"next": "/"}), ("complete", {})):
            self.assertEqual((await self.client.post("/api/auth/google/" + endpoint, json=body,
                headers={"Origin": "https://evil.example"})).status_code, 403)
        self.assertEqual((await self.client.post("/api/auth/google/start", json={"next": "https://evil.example"})).status_code, 422)
        with patch.object(settings, "GOOGLE_OAUTH_ENABLED", False):
            self.assertFalse((await self.client.get("/api/auth/google/status")).json()["enabled"])
            self.assertEqual((await self.client.post("/api/auth/google/start", json={})).status_code, 503)
        with patch.object(settings, "GOOGLE_OAUTH_REQUESTS_PER_MINUTE", 1):
            await self.begin()
            r = await self.client.post("/api/auth/google/start", json={})
            self.assertEqual(r.status_code, 429); self.assertIn("retry-after", r.headers)

    async def test_existing_email_never_auto_links_including_pending_or_admin(self):
        uid, original = await self.account(role=UserRole.admin)
        for status in (UserStatus.active, UserStatus.pending, UserStatus.locked, UserStatus.disabled):
            async with AsyncSessionLocal() as db:
                (await db.get(User, uid)).status = status; await db.commit()
            state = await self.begin()
            self.assertIn("error=email_exists", (await self.callback(state)).headers["location"])
        async with AsyncSessionLocal() as db:
            user = await db.get(User, uid)
            self.assertEqual(user.password_hash, original); self.assertEqual(user.role, UserRole.admin)
            self.assertEqual((await db.execute(select(func.count()).select_from(AuthIdentity).where(AuthIdentity.user_id == uid))).scalar(), 0)

    async def test_explicit_link_preserves_user_role_hash_and_existing_session(self):
        uid, original = await self.account(role=UserRole.admin)
        history_id = uuid4()
        async with AsyncSessionLocal() as db:
            await db.execute(text("INSERT INTO scan_history(id,user_id,scan_type,source,input_data,input_hash,result_label,confidence_score,risk_level,detection_method,processing_time_ms) VALUES (:id,:uid,'url','web','link preservation fixture',:hash,'safe',0.1,'low','ml',1)"),
                {"id": history_id, "uid": uid, "hash": "d" * 64})
            await db.commit()
            original_history = (await db.execute(text("SELECT row_to_json(t)::text FROM scan_history t WHERE id=:id"), {"id": history_id})).scalar_one()
        headers, tokens = await self.password_login()
        denied = await self.client.post("/api/auth/google/link/start", headers=headers, json={"current_password": "wrong"})
        self.assertEqual(denied.status_code, 400)
        self.assertEqual((await self.client.post("/api/auth/google/link/start", json={"current_password": "FixtureGoogle123!"})).status_code, 401)
        state = await self.begin(link=headers)
        self.assertNotIn("error", (await self.callback(state)).headers["location"])
        linked = await self.complete()
        self.assertEqual(linked.json(), {"linked": True, "next": "/profile"})
        self.assertTrue((await self.client.get("/api/auth/google/linked", headers=headers)).json()["linked"])
        async with AsyncSessionLocal() as db:
            user = await db.get(User, uid)
            self.assertEqual(user.password_hash, original); self.assertEqual(user.role, UserRole.admin)
            self.assertIsNone(user.email_verified_at); self.assertIsNone(user.email_verified_via)
            self.assertEqual((await db.execute(text("SELECT row_to_json(t)::text FROM scan_history t WHERE id=:id"), {"id": history_id})).scalar_one(), original_history)
        self.assertEqual((await self.client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})).status_code, 200)
        state = await self.begin(); await self.callback(state)
        google_tokens = (await self.complete()).json()
        me = (await self.client.get("/api/auth/me", headers={"Authorization": "Bearer " + google_tokens["access_token"]})).json()
        self.assertEqual(me["id"], str(uid)); self.assertEqual(me["role"], "admin")

    async def test_password_user_link_keeps_account_and_session(self):
        # Positive link coverage without creating or promoting an admin fixture.
        uid, _ = await self.account()
        headers, tokens = await self.password_login()
        async with AsyncSessionLocal() as db:
            before = (await db.execute(text("SELECT md5(row_to_json(u)::text) FROM users u WHERE id=:uid"), {"uid": uid})).scalar_one()
        state = await self.begin(link=headers)
        self.assertNotIn("error", (await self.callback(state)).headers["location"])
        self.assertEqual((await self.complete()).json(), {"linked": True, "next": "/profile"})
        async with AsyncSessionLocal() as db:
            after = (await db.execute(text("SELECT md5(row_to_json(u)::text) FROM users u WHERE id=:uid"), {"uid": uid})).scalar_one()
            self.assertEqual(before, after)
            self.assertEqual((await db.execute(select(func.count()).select_from(AuthIdentity).where(AuthIdentity.user_id == uid))).scalar(), 1)
        self.assertEqual((await self.client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})).status_code, 200)
        state = await self.begin()
        self.assertNotIn("error", (await self.callback(state)).headers["location"])
        google_tokens = (await self.complete()).json()
        me = (await self.client.get("/api/auth/me", headers={"Authorization": "Bearer " + google_tokens["access_token"]})).json()
        self.assertEqual(me["id"], str(uid))
        self.assertEqual(me["role"], "user")
        self.assertTrue(me["has_password"])

    async def test_link_requires_original_session_still_valid(self):
        await self.account(); headers, tokens = await self.password_login()
        state = await self.begin(link=headers)
        await self.client.post("/api/auth/logout", headers=headers, json={"refresh_token": tokens["refresh_token"]})
        self.assertIn("error=reauth_required", (await self.callback(state)).headers["location"])

    async def test_access_token_expiring_during_link_reauthentication_returns_401(self):
        from app.api.routes import google_auth
        await self.account()
        headers, _ = await self.password_login()
        # The dependency validates the real session; only the later decode expires.
        with patch.object(google_auth, "decode_token", return_value=None), \
             patch.object(oauth, "start_transaction", new_callable=AsyncMock) as start:
            response = await self.client.post("/api/auth/google/link/start", headers=headers,
                json={"current_password": "FixtureGoogle123!"})
            self.assertEqual(response.status_code, 401)
            self.assertNotIn("set-cookie", response.headers)
            start.assert_not_awaited()

    async def test_identity_owned_elsewhere_cannot_be_linked(self):
        state = await self.begin(); await self.callback(state); await self.complete()
        self.name = "other_" + uuid4().hex
        self.identity = {**self.identity, "email": self.name + "@example.com"}
        uid, _ = await self.account(); headers, _ = await self.password_login()
        history_id = uuid4()
        async with AsyncSessionLocal() as db:
            await db.execute(text("INSERT INTO scan_history(id,user_id,scan_type,source,input_data,input_hash,result_label,confidence_score,risk_level,detection_method,processing_time_ms) VALUES (:id,:uid,'url','web','rejected link fixture',:hash,'safe',0.1,'low','ml',1)"),
                {"id": history_id, "uid": uid, "hash": "e" * 64})
            await db.commit()
        async def snapshot():
            async with AsyncSessionLocal() as db:
                # Only synthetic accounts used by this case; no personal information in assertions.
                rows = {}
                for table in ("users", "auth_identities", "auth_sessions", "scan_history"):
                    column = "id" if table == "users" else "user_id"
                    rows[table] = (await db.execute(text(
                        f"SELECT md5(COALESCE(string_agg(row_to_json(t)::text, '' ORDER BY id), '')) "
                        f"FROM {table} t WHERE {column}=:uid OR {column} IN "
                        "(SELECT user_id FROM auth_identities WHERE provider='google' AND provider_subject=:sub)"),
                        {"uid": uid, "sub": self.identity["sub"]})).scalar_one()
                return rows
        before = await snapshot()
        self.provider.return_value = {"sub": self.identity["sub"], "email": "another@example.com"}
        state = await self.begin(link=headers)
        self.assertIn("error=identity_in_use", (await self.callback(state)).headers["location"])
        self.assertEqual(await snapshot(), before)
        self.assertFalse((await self.client.get("/api/auth/google/linked", headers=headers)).json()["linked"])
        self.assertEqual((await self.client.get("/api/auth/me", headers=headers)).json()["id"], str(uid))

    async def test_locked_and_disabled_linked_users_cannot_login(self):
        state = await self.begin(); await self.callback(state); await self.complete()
        for status in (UserStatus.locked, UserStatus.disabled, UserStatus.pending):
            async with AsyncSessionLocal() as db:
                user = (await db.execute(select(User).where(User.email == self.identity["email"]))).scalar_one()
                user.status = status; await db.commit()
            state = await self.begin()
            self.assertIn("error=account_unavailable", (await self.callback(state)).headers["location"])

    async def test_status_rechecked_between_callback_and_completion(self):
        state = await self.begin(); await self.callback(state)
        async with AsyncSessionLocal() as db:
            user = (await db.execute(select(User).where(User.email == self.identity["email"]))).scalar_one()
            user.status = UserStatus.disabled; await db.commit()
        self.assertEqual((await self.complete()).status_code, 400)

    async def test_concurrent_callback_same_subject_creates_one_account(self):
        async with self.browser() as second:
            states = await asyncio.gather(self.begin(), self.begin(second))
            responses = await asyncio.gather(self.callback(states[0]), self.callback(states[1], second))
            self.assertTrue(all("error" not in r.headers["location"] for r in responses))
            async with AsyncSessionLocal() as db:
                self.assertEqual((await db.execute(select(func.count()).select_from(User).where(User.email == self.identity["email"]))).scalar(), 1)
                self.assertEqual((await db.execute(select(func.count()).select_from(AuthIdentity).where(AuthIdentity.provider_subject == self.identity["sub"]))).scalar(), 1)
            self.assertEqual((await self.complete()).status_code, 200)
            self.assertEqual((await self.complete(second)).status_code, 200)

    async def test_same_state_and_completion_concurrent_consumption(self):
        state = await self.begin()
        # Copy initiating cookies into separate simulated tabs before requests race.
        async with self.browser() as second:
            second.cookies.update(self.client.cookies)
            responses = await asyncio.gather(self.callback(state), self.callback(state, second))
            self.assertEqual(sum("error" not in r.headers["location"] for r in responses), 1)
            winner = self.client if "error" not in responses[0].headers["location"] else second
            async with self.browser() as third:
                third.cookies.update(winner.cookies)
                results = await asyncio.gather(self.complete(winner), self.complete(third))
                self.assertEqual(sorted(r.status_code for r in results), [200, 400])

    async def test_concurrent_different_subjects_same_email_do_not_leave_orphan_user(self):
        async def choose_identity(code, transaction):
            return {"sub": code, "email": self.identity["email"]}
        self.provider.side_effect = choose_identity
        async with self.browser() as second:
            states = await asyncio.gather(self.begin(), self.begin(second))
            responses = await asyncio.gather(
                self.callback(states[0], code=self.name + "-a"),
                self.callback(states[1], second, code=self.name + "-b"))
            self.assertEqual(sum("error" not in r.headers["location"] for r in responses), 1)
            self.assertTrue(any("error=email_exists" in r.headers["location"] for r in responses))
            async with AsyncSessionLocal() as db:
                users = (await db.execute(select(User).where(User.email == self.identity["email"]))).scalars().all()
                self.assertEqual(len(users), 1)
                self.assertEqual((await db.execute(select(func.count()).select_from(AuthIdentity).where(AuthIdentity.user_id == users[0].id))).scalar(), 1)

    async def test_migration_preserves_legacy_rows_and_guards_rollback(self):
        from alembic import command
        from alembic.config import Config
        schema = "google_migration_probe_" + uuid4().hex
        def probe(conn):
            conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
            conn.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
            Base.metadata.create_all(conn, tables=[t for t in Base.metadata.sorted_tables if t.name not in {"auth_identities", "email_verification_tokens"}])
            conn.exec_driver_sql('ALTER TABLE users DROP COLUMN email_verified_via')
            conn.exec_driver_sql('ALTER TABLE users ALTER COLUMN password_hash SET NOT NULL')
            uid = uuid4()
            conn.execute(text("INSERT INTO users(id,email,username,password_hash,role,status) VALUES (:id,'legacy@example.com','legacy','unchanged-hash','admin','active')"), {"id": uid})
            conn.execute(text("INSERT INTO auth_sessions(id,user_id,refresh_token_hash,expires_at) VALUES (:id,:uid,:hash,now()+interval '1 day')"), {"id": uuid4(), "uid": uid, "hash": "e" * 64})
            conn.execute(text("INSERT INTO scan_history(id,user_id,scan_type,source,input_data,input_hash,result_label,confidence_score,risk_level,detection_method,processing_time_ms) VALUES (:id,:uid,'url','web','preserved fixture',:hash,'safe',0.1,'low','ml',1)"), {"id": uuid4(), "uid": uid, "hash": "f" * 64})
            def snapshot():
                return {t: conn.execute(text(f"SELECT (to_jsonb(t)-'email_verified_via')::text FROM {t} t ORDER BY id")).scalars().all() for t in ("users", "auth_sessions", "scan_history")}
            before = snapshot()
            cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")); cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
            self.assertEqual(snapshot(), before)
            command.downgrade(cfg, "20261103_01")
            self.assertEqual(snapshot(), before)
            command.upgrade(cfg, "head")
            self.assertEqual(snapshot(), before)
            conn.execute(text("INSERT INTO auth_identities(id,user_id,provider,provider_subject) VALUES (:id,:uid,'google','probe')"), {"id": uuid4(), "uid": uid})
            with self.assertRaisesRegex(RuntimeError, "destructive downgrade refused"):
                command.downgrade(cfg, "20261103_01")
            self.assertEqual(conn.execute(text("SELECT count(*) FROM auth_identities")).scalar(), 1)
            self.assertEqual(snapshot(), before)
        async with engine.begin() as connection:
            await connection.run_sync(probe)

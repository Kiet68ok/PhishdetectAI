"""Real PostgreSQL/Redis/SMTP integration, restricted to the isolated test stack.

Run only via `python -B auth_test_local.py test`. Never clears databases or Redis.
Synthetic accounts/messages are retained in the dedicated test volumes.
"""
import asyncio
import hashlib
import os
import re
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import httpx
from jose import jwt
from sqlalchemy import select, text

from app.core.config import settings

if (os.environ.get("ENV") != "auth-test" or "127.0.0.1:15432/phishdetect_auth_test" not in settings.DATABASE_URL
        or settings.REDIS_URL != "redis://127.0.0.1:16379/0"
        or settings.SMTP_HOST != "127.0.0.1" or settings.SMTP_PORT != 11025):
    raise RuntimeError("Refusing integration tests outside the isolated auth-test stack")

from app.core.database import AsyncSessionLocal, engine
from app.core.security import hash_password
from app.main import app
from app.models.email_verification import EmailVerificationToken
from app.models.enums import UserRole, UserStatus
from app.models.user import User, AuthSession
from app.services import auth_rate_limit
from app.services.email_verification import token_digest


class EmailVerificationIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        asyncio.get_running_loop().slow_callback_duration = 1.0
        self.name = "qa_" + uuid4().hex[:16]
        self.email = self.name + "@example.com"
        self.password = "FixtureEmail123!"
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app,
            client=("192.0.2." + str(int(uuid4().hex[:2], 16) % 250 + 1), 1234)), base_url="http://auth-test")
        self.mail = httpx.AsyncClient(base_url="http://127.0.0.1:18025", timeout=5)
        # No test should ever call C3 or other upstream endpoints.
        self.assertEqual(settings.C3_BASE_URL, "")

    async def asyncTearDown(self):
        await self.client.aclose()
        await self.mail.aclose()
        if auth_rate_limit.auth_redis.cache_info().currsize:
            await auth_rate_limit.auth_redis().aclose()
            auth_rate_limit.auth_redis.cache_clear()
        await engine.dispose()

    async def register(self):
        response = await self.client.post("/api/auth/register", json={"email": self.email,
            "username": self.name, "password": self.password, "confirm_password": self.password})
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("demo_verification_token", response.json())
        self.assertNotIn("token", response.json())
        return response.json()

    async def messages(self):
        response = await self.mail.get("/api/v1/search", params={"query": "to:" + self.email})
        response.raise_for_status()
        return response.json().get("messages", [])

    async def mail_token(self, minimum=1):
        for _ in range(30):
            messages = await self.messages()
            if len(messages) >= minimum:
                detail = (await self.mail.get("/api/v1/message/" + messages[0]["ID"])).json()
                match = re.search(r"/verify-email#token=([A-Za-z0-9_-]{43})", detail.get("Text", ""))
                self.assertIsNotNone(match, "Mailpit should contain a real verification link")
                self.assertIn("Xác minh", detail.get("HTML", ""))
                return match.group(1)
            await asyncio.sleep(.1)
        self.fail("SMTP message was not captured by isolated Mailpit")

    async def allow_resend(self):
        # Expire only this fixture's own cooldown in the isolated Redis, never flush.
        key = "auth:verification:v1:cooldown:" + auth_rate_limit._key(self.email)
        await auth_rate_limit.auth_redis().pexpire(key, 1)
        await asyncio.sleep(.02)

    async def login(self):
        return await self.client.post("/api/auth/login", json={"email": self.email, "password": self.password})

    async def test_full_smtp_verification_login_refresh_logout(self):
        data = await self.register()
        self.assertEqual(data["delivery_status"], "sent")
        self.assertEqual((await self.login()).status_code, 403)
        token = await self.mail_token()
        async with AsyncSessionLocal() as db:
            row = (await db.execute(select(EmailVerificationToken).where(
                EmailVerificationToken.user_id == User.id, User.email == self.email))).scalar_one()
            self.assertEqual(row.token_hash, hashlib.sha256(token.encode()).hexdigest())
            self.assertIsNone(row.used_at)
            self.assertGreater(row.expires_at, datetime.now(timezone.utc))
        self.assertEqual((await self.client.post("/api/auth/verify-email", json={"token": token})).status_code, 200)
        signed_in = await self.login()
        self.assertEqual(signed_in.status_code, 200)
        tokens = signed_in.json()
        headers = {"Authorization": "Bearer " + tokens["access_token"]}
        me = await self.client.get("/api/auth/me", headers=headers)
        self.assertEqual(me.json()["role"], "user")
        self.assertEqual((await self.client.get("/api/history", headers=headers)).status_code, 200)
        self.assertEqual((await self.client.get("/api/admin/stats", headers=headers)).status_code, 403)
        self.assertEqual((await self.client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})).status_code, 200)
        self.assertEqual((await self.client.post("/api/auth/logout", headers=headers, json={"refresh_token": tokens["refresh_token"]})).status_code, 204)
        self.assertEqual((await self.client.get("/api/auth/me", headers=headers)).status_code, 401)
        self.assertEqual((await self.client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})).status_code, 401)

    async def test_replay_and_concurrent_consumption(self):
        await self.register()
        token = await self.mail_token()
        results = await asyncio.gather(*[self.client.post("/api/auth/verify-email", json={"token": token}) for _ in range(2)])
        self.assertEqual(sorted(r.status_code for r in results), [200, 409])
        self.assertEqual((await self.client.post("/api/auth/verify-email", json={"token": token})).status_code, 409)

    async def test_expired_and_unknown_token(self):
        await self.register()
        token = await self.mail_token()
        async with AsyncSessionLocal() as db:
            row = (await db.execute(select(EmailVerificationToken).where(EmailVerificationToken.token_hash == token_digest(token)))).scalar_one()
            row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            await db.commit()
        self.assertEqual((await self.client.post("/api/auth/verify-email", json={"token": token})).status_code, 410)
        self.assertEqual((await self.client.post("/api/auth/verify-email", json={"token": "Z" * 43})).status_code, 400)
        self.assertEqual((await self.login()).status_code, 403)

    async def test_resend_cooldown_and_all_sibling_links_consumed(self):
        await self.register()
        original = await self.mail_token()
        response = await self.client.post("/api/auth/resend-verification", json={"email": self.email.upper()})
        self.assertEqual(response.status_code, 429)
        self.assertGreater(int(response.headers["Retry-After"]), 0)
        await self.allow_resend()
        self.assertEqual((await self.client.post("/api/auth/resend-verification", json={"email": self.email})).status_code, 202)
        fresh = await self.mail_token(minimum=2)
        self.assertNotEqual(fresh, original)
        self.assertEqual((await self.client.post("/api/auth/verify-email", json={"token": fresh})).status_code, 200)
        self.assertEqual((await self.client.post("/api/auth/verify-email", json={"token": original})).status_code, 400)

    async def test_unknown_active_and_pending_resend_have_same_public_response(self):
        unknown = (await self.client.post("/api/auth/resend-verification", json={"email": "unknown_" + self.email})).json()
        await self.register()
        await self.allow_resend()
        pending = (await self.client.post("/api/auth/resend-verification", json={"email": self.email})).json()
        token = await self.mail_token(minimum=2)
        await self.client.post("/api/auth/verify-email", json={"token": token})
        await self.allow_resend()
        active = (await self.client.post("/api/auth/resend-verification", json={"email": self.email})).json()
        self.assertEqual(unknown, pending)
        self.assertEqual(pending, active)

    async def test_real_smtp_connection_failure_preserves_pending_account(self):
        with patch.object(settings, "SMTP_PORT", 1):
            data = await self.register()
        self.assertEqual(data["delivery_status"], "failed")
        self.assertEqual((await self.login()).status_code, 403)
        self.assertEqual(len(await self.messages()), 0)
        async with AsyncSessionLocal() as db:
            row = (await db.execute(select(EmailVerificationToken).where(
                EmailVerificationToken.user_id == User.id, User.email == self.email))).scalar_one()
            self.assertIsNotNone(row.revoked_at)
        await self.allow_resend()
        await self.client.post("/api/auth/resend-verification", json={"email": self.email})
        token = await self.mail_token()
        self.assertEqual((await self.client.post("/api/auth/verify-email", json={"token": token})).status_code, 200)

    async def test_resend_smtp_failure_keeps_old_link_and_does_not_reveal_account(self):
        await self.register()
        original = await self.mail_token()
        await self.allow_resend()
        with patch.object(settings, "SMTP_PORT", 1):
            response = await self.client.post("/api/auth/resend-verification", json={"email": self.email})
        self.assertEqual(response.status_code, 202)
        self.assertNotIn("delivery_status", response.json())
        self.assertEqual((await self.client.post("/api/auth/verify-email", json={"token": original})).status_code, 200)

    async def test_old_jwt_and_get_cannot_activate_account(self):
        await self.register()
        async with AsyncSessionLocal() as db:
            user = (await db.execute(select(User).where(User.email == self.email))).scalar_one()
            old = jwt.encode({"sub": str(user.id), "purpose": "verify_email", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
                             settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
        self.assertIn((await self.client.get("/api/auth/verify-email", params={"token": old})).status_code, (404, 405))
        self.assertEqual((await self.client.post("/api/auth/verify-email", json={"token": old})).status_code, 422)
        self.assertEqual((await self.login()).status_code, 403)

    async def test_per_email_limit_and_ip_limit(self):
        with patch.object(settings, "AUTH_EMAILS_PER_HOUR", 1):
            first = await self.client.post("/api/auth/resend-verification", json={"email": self.email})
            self.assertEqual(first.status_code, 202)
            await self.allow_resend()
            self.assertEqual((await self.client.post("/api/auth/resend-verification", json={"email": self.email})).status_code, 429)
        with patch.object(settings, "AUTH_REQUESTS_PER_MINUTE", 1):
            await self.client.post("/api/auth/verify-email", json={"token": "A" * 43})
            response = await self.client.post("/api/auth/verify-email", json={"token": "A" * 43})
            self.assertEqual(response.status_code, 429)

    async def test_blocked_account_cannot_be_activated(self):
        await self.register()
        token = await self.mail_token()
        async with AsyncSessionLocal() as db:
            user = (await db.execute(select(User).where(User.email == self.email))).scalar_one()
            user.status = UserStatus.locked
            await db.commit()
        self.assertEqual((await self.client.post("/api/auth/verify-email", json={"token": token})).status_code, 403)

    async def test_legacy_active_admin_and_session_survive(self):
        # Synthetic legacy admin only; never examines or edits an existing user.
        async with AsyncSessionLocal() as db:
            user = User(email=self.email, username=self.name, password_hash=hash_password(self.password),
                        status=UserStatus.active, role=UserRole.admin, email_verified_at=None)
            db.add(user)
            await db.commit()
            original_id = user.id
        response = await self.login()
        self.assertEqual(response.status_code, 200)
        me = await self.client.get("/api/auth/me", headers={"Authorization": "Bearer " + response.json()["access_token"]})
        self.assertEqual(me.json()["id"], str(original_id))
        self.assertEqual(me.json()["role"], "admin")
        async with AsyncSessionLocal() as db:
            self.assertIsNone((await db.get(User, original_id)).email_verified_at)
        self.assertEqual((await self.client.get("/api/admin/stats", headers={"Authorization": "Bearer " + response.json()["access_token"]})).status_code, 200)

    async def test_migration_version_and_only_hash_storage(self):
        from pathlib import Path
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        async with AsyncSessionLocal() as db:
            revision = (await db.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
            config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
            self.assertEqual(revision, ScriptDirectory.from_config(config).get_current_head())
            columns = (await db.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name='email_verification_tokens'"))).scalars().all()
            self.assertIn("token_hash", columns)
            self.assertNotIn("token", columns)
            self.assertNotIn("raw_token", columns)

    async def test_migration_preserves_legacy_rows_and_empty_rollback(self):
        from pathlib import Path
        from alembic import command
        from alembic.config import Config
        from app.core.database import Base
        # A new schema inside the fixed TEST database; never touches the public/live schema.
        schema = 'auth_migration_probe_' + uuid4().hex

        def probe(conn):
            conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
            conn.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
            Base.metadata.create_all(conn, tables=[t for t in Base.metadata.sorted_tables if t.name not in {'email_verification_tokens', 'auth_identities'}])
            conn.exec_driver_sql('ALTER TABLE users DROP COLUMN email_verified_via')
            conn.exec_driver_sql('ALTER TABLE users ALTER COLUMN password_hash SET NOT NULL')
            uid = uuid4()
            sid = uuid4()
            history_id = uuid4()
            conn.execute(text("INSERT INTO users (id,email,username,password_hash,role,status) VALUES (:id,'legacy@example.com','legacy','fixture-hash','admin','active')"), {'id': uid})
            conn.execute(text("INSERT INTO auth_sessions (id,user_id,refresh_token_hash,expires_at) VALUES (:id,:uid,:hash,now()+interval '1 day')"), {'id': sid, 'uid': uid, 'hash': 'a'*64})
            conn.execute(text("INSERT INTO scan_history (id,user_id,scan_type,source,input_data,input_hash,result_label,confidence_score,risk_level,detection_method,processing_time_ms) VALUES (:id,:uid,'url','web','synthetic preserved fixture',:hash,'safe',0.1,'low','ml',1)"), {'id': history_id, 'uid': uid, 'hash': 'b'*64})
            legacy_user_columns = (
                "id,email,username,password_hash,role,status,"
                "email_verified_at,created_at,updated_at"
            )

            def legacy_rows(table):
                if table == "users":
                    statement = (
                        "SELECT row_to_json(t)::text FROM "
                        f"(SELECT {legacy_user_columns} FROM users ORDER BY id) t"
                    )
                else:
                    statement = f"SELECT row_to_json(t)::text FROM {table} t ORDER BY id"
                return conn.execute(text(statement)).scalars().all()

            before = {t: legacy_rows(t) for t in ('users', 'auth_sessions', 'scan_history')}
            cfg = Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini'))
            cfg.attributes['connection'] = conn
            command.upgrade(cfg, '20261103_01')
            command.downgrade(cfg, 'base')  # Only the empty token table is removed.
            command.upgrade(cfg, '20261103_01')
            after = {t: legacy_rows(t) for t in before}
            self.assertEqual(before, after)
            conn.execute(text("INSERT INTO email_verification_tokens (id,user_id,token_hash,expires_at) VALUES (:id,:uid,:hash,now()+interval '1 day')"),
                         {'id': uuid4(), 'uid': uid, 'hash': 'c'*64})
            with self.assertRaisesRegex(RuntimeError, 'Token records exist'):
                command.downgrade(cfg, 'base')
        async with engine.begin() as connection:
            await connection.run_sync(probe)

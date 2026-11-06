"""PostgreSQL/Redis/Mailpit password-reset integration for the isolated auth test stack."""
import asyncio
import os
import re
import unittest
from uuid import uuid4

import httpx
from sqlalchemy import select

from auth_test_local import assert_isolated
assert_isolated()

from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine
from app.main import app
from app.models.password_reset import PasswordResetToken
from app.models.user import User


class PasswordResetIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.name = "reset_" + uuid4().hex[:16]
        self.email = self.name + "@example.com"
        self.old_password = "FixtureOldPassword1!"
        self.new_password = "FixtureNewPassword2!"
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(
                app=app,
                client=("192.0.2." + str(int(uuid4().hex[:2], 16) % 250 + 1), 1234),
            ),
            base_url="http://127.0.0.1:18010",
        )
        self.mail = httpx.AsyncClient(
            base_url=os.getenv("AUTH_TEST_MAILPIT_HTTP", "http://127.0.0.1:18025"),
            timeout=5,
        )
        self.assertEqual(settings.C3_BASE_URL, "")

    async def asyncTearDown(self):
        await self.client.aclose()
        await self.mail.aclose()
        # ASGITransport does not execute the production lifespan; explicitly
        # close the cached rate-limit client before this test loop closes.
        from app.services.auth_rate_limit import auth_redis

        await auth_redis().aclose()
        auth_redis.cache_clear()
        await engine.dispose()

    async def _create_active_password_user(self):
        registered = await self.client.post("/api/auth/register", json={
            "email": self.email, "username": self.name,
            "password": self.old_password, "confirm_password": self.old_password,
        })
        self.assertEqual(registered.status_code, 201)
        async with AsyncSessionLocal() as db:
            user = (await db.execute(select(User).where(User.email == self.email))).scalar_one()
            # The reset feature is tested after normal email verification; make
            # only this synthetic isolated account active without parsing a mail token.
            from app.models.enums import UserStatus
            user.status = UserStatus.active
            await db.commit()

    async def _reset_token_from_mailpit(self):
        for _ in range(30):
            messages = (await self.mail.get("/api/v1/search", params={"query": "to:" + self.email})).json().get("messages", [])
            for item in messages:
                detail = (await self.mail.get("/api/v1/message/" + item["ID"])).json()
                match = re.search(r"/reset-password#token=([A-Za-z0-9_-]{43})", detail.get("Text", ""))
                if match:
                    return match.group(1)
            await asyncio.sleep(0.1)
        self.fail("Isolated Mailpit did not receive a password-reset message")

    async def test_full_reset_is_single_use_and_revokes_old_session(self):
        await self._create_active_password_user()
        login = await self.client.post("/api/auth/login", json={"email": self.email, "password": self.old_password})
        self.assertEqual(login.status_code, 200)
        old_refresh = login.json()["refresh_token"]

        known = await self.client.post("/api/auth/forgot-password", json={"email": self.email})
        unknown = await self.client.post("/api/auth/forgot-password", json={"email": "unknown_" + self.email})
        self.assertEqual(known.status_code, 202)
        self.assertEqual(unknown.status_code, 202)
        self.assertEqual(known.json(), unknown.json())

        token = await self._reset_token_from_mailpit()
        changed = await self.client.post("/api/auth/reset-password", json={
            "token": token, "new_password": self.new_password, "confirm_password": self.new_password,
        })
        self.assertEqual(changed.status_code, 204)
        reused = await self.client.post("/api/auth/reset-password", json={
            "token": token, "new_password": self.new_password, "confirm_password": self.new_password,
        })
        self.assertEqual(reused.status_code, 400)
        self.assertEqual((await self.client.post("/api/auth/login", json={"email": self.email, "password": self.old_password})).status_code, 401)
        self.assertEqual((await self.client.post("/api/auth/login", json={"email": self.email, "password": self.new_password})).status_code, 200)
        self.assertEqual((await self.client.post("/api/auth/refresh", json={"refresh_token": old_refresh})).status_code, 401)

        async with AsyncSessionLocal() as db:
            row = (await db.execute(select(PasswordResetToken).join(User).where(User.email == self.email))).scalar_one()
            self.assertEqual(len(row.token_hash), 64)
            self.assertNotEqual(row.token_hash, token)
            self.assertIsNotNone(row.used_at)

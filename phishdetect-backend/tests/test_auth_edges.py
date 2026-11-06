import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI
from pydantic import ValidationError

from app.api.deps import get_optional_user
from app.api.routes.auth import verify_email
from app.core.database import get_db
from app.core.security import create_guest_scan_view_token, decode_token
from app.schemas.auth import VerifyEmailRequest


class AuthEdgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_guest_scan_share_token_is_short_lived_and_not_an_access_token(self):
        scan_id = uuid4()
        token = create_guest_scan_view_token(scan_id)
        claims = decode_token(token)
        self.assertEqual(claims["purpose"], "guest_scan_view")
        self.assertEqual(claims["sub"], str(scan_id))
        expiry = datetime.fromtimestamp(claims["exp"], timezone.utc)
        remaining = expiry - datetime.now(timezone.utc)
        self.assertGreater(remaining.total_seconds(), 14 * 60)
        self.assertLessEqual(remaining.total_seconds(), 15 * 60)

    async def test_malformed_auth_headers_do_not_silently_become_guest_scans(self):
        app = FastAPI()
        app.dependency_overrides[get_db] = lambda: AsyncMock()

        @app.get('/guest-capable')
        async def guest_capable(user=Depends(get_optional_user)):
            return {'guest': user is None}

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            self.assertEqual((await client.get('/guest-capable')).status_code, 200)
            for header in ['Bearer', 'Bearer ', 'Basic invalid', '']:
                with self.subTest(header=header):
                    response = await client.get('/guest-capable', headers={'Authorization': header})
                    self.assertEqual(response.status_code, 401)

    async def test_one_time_token_is_forwarded_without_route_level_user_mutation(self):
        """Email verification is now token-table based, not a JWT activation link."""
        request = {"type": "http", "headers": [], "client": ("192.0.2.1", 1)}
        db = AsyncMock()
        payload = VerifyEmailRequest(token="x" * 43)
        with patch("app.api.routes.auth.enforce_auth_limit", new=AsyncMock()), \
             patch("app.api.routes.auth.consume_verification", new=AsyncMock()) as consume:
            response = await verify_email(payload, request, db)
        self.assertEqual(response.message, "Xác minh email thành công. Bạn có thể đăng nhập.")
        consume.assert_awaited_once_with(db, payload.token)
        # The route delegates all state changes to the transactional service.
        db.get.assert_not_awaited()
        db.commit.assert_not_awaited()

    def test_malformed_one_time_token_is_rejected_before_route_or_database_access(self):
        for value in ("", "too-short", "!" * 43):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                VerifyEmailRequest(token=value)

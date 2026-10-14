import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, HTTPException

from app.api.deps import get_optional_user
from app.api.routes.auth import verify_email
from app.core.database import get_db
from app.core.security import create_guest_scan_view_token, decode_token
from app.models.enums import UserStatus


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

    async def test_reopening_activation_link_preserves_original_verification_time(self):
        timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
        user = SimpleNamespace(status=UserStatus.active, email_verified_at=timestamp)
        db = SimpleNamespace(get=AsyncMock(return_value=user), commit=AsyncMock(), refresh=AsyncMock())
        with patch('app.api.routes.auth.decode_token', return_value={'purpose': 'verify_email', 'sub': str(uuid4())}):
            self.assertIs(await verify_email('fixture', db), user)
        self.assertEqual(user.email_verified_at, timestamp)
        db.commit.assert_not_awaited()

    async def test_bad_verification_subject_is_rejected_before_database_access(self):
        for value in [None, '', 'not-a-uuid']:
            db = AsyncMock()
            with patch('app.api.routes.auth.decode_token', return_value={'purpose': 'verify_email', 'sub': value}):
                with self.assertRaises(HTTPException) as caught:
                    await verify_email('fixture', db)
                self.assertEqual(caught.exception.status_code, 400)
            db.get.assert_not_awaited()

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, HTTPException

from app.api.deps import get_optional_user
from app.schemas.auth import VerifyEmailRequest
from pydantic import ValidationError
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

    async def test_verification_uses_opaque_token_not_jwt_or_user_id(self):
        for token in ['', str(uuid4()), 'header.payload.signature', '\ud800', 'A' * 44]:
            with self.subTest(kind=len(token)), self.assertRaises(ValidationError):
                VerifyEmailRequest(token=token)
        self.assertEqual(VerifyEmailRequest(token='A' * 43).token, 'A' * 43)

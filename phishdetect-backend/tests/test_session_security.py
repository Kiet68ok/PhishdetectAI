import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from app.api.deps import get_optional_user
from app.core.security import create_access_token, decode_token
from app.models.enums import UserStatus

class SessionSecurityTests(unittest.IsolatedAsyncioTestCase):
    async def test_active_session_is_accepted_and_access_token_contains_session_id(self):
        uid, sid = uuid4(), uuid4()
        token = create_access_token(uid, "user", sid)
        self.assertEqual(decode_token(token)["sid"], str(sid))
        session = SimpleNamespace(user_id=uid, revoked_at=None, expires_at=datetime.now(timezone.utc)+timedelta(days=1))
        user = SimpleNamespace(status=UserStatus.active)
        db = SimpleNamespace(get=AsyncMock(side_effect=[session, user]))
        result = await get_optional_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), db)
        self.assertIs(result, user)

    async def test_revoked_expired_missing_or_wrong_owner_sessions_are_rejected(self):
        uid, sid = uuid4(), uuid4()
        now = datetime.now(timezone.utc)
        token = create_access_token(uid, "user", sid)
        for session in [None,
            SimpleNamespace(user_id=uid, revoked_at=now, expires_at=now+timedelta(days=1)),
            SimpleNamespace(user_id=uid, revoked_at=None, expires_at=now-timedelta(seconds=1)),
            SimpleNamespace(user_id=uuid4(), revoked_at=None, expires_at=now+timedelta(days=1))]:
            with self.subTest(session=session):
                db = SimpleNamespace(get=AsyncMock(return_value=session))
                with self.assertRaises(HTTPException) as raised:
                    await get_optional_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), db)
                self.assertEqual(raised.exception.status_code, 401)

    async def test_legacy_and_malformed_claims_return_401(self):
        for payload in [{"purpose": "access", "sub": str(uuid4())}, {"purpose": "access", "sub": "bad", "sid": "bad"}]:
            with patch("app.api.deps.decode_token", return_value=payload):
                with self.assertRaises(HTTPException) as raised:
                    await get_optional_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials="token"), AsyncMock())
                self.assertEqual(raised.exception.status_code, 401)

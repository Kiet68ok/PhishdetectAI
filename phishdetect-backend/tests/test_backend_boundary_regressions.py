"""HTTP boundary regressions without changing real accounts or model artifacts."""
import copy
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import httpx
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from starlette.datastructures import UploadFile

from app.api.deps import get_current_user, get_optional_user
from app.api.routes import research
from app.core.database import get_db
from app.core.security import hash_password, verify_password
from app.main import app
from app.models.enums import UserRole, UserStatus


class InputBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = SimpleNamespace(execute=AsyncMock(), commit=AsyncMock(), add=Mock())
        self.user = SimpleNamespace(id=uuid4(), role=UserRole.admin, status=UserStatus.active)
        self.overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.overrides)

    async def test_search_rejects_null_bytes_before_database_queries(self):
        for path in ("/api/history", "/api/admin/scan-history"):
            with self.subTest(path=path):
                response = await self.client.get(path, params={"keyword": "hello\x00world"})
                self.assertEqual(response.status_code, 422)
        self.db.execute.assert_not_awaited()

    async def test_login_with_invalid_unicode_is_rejected_as_bad_credentials(self):
        user = SimpleNamespace(password_hash=hash_password("StrongPassword1!"))
        with patch("app.api.routes.auth._get_user_by_email", AsyncMock(return_value=user)):
            response = await self.client.post("/api/auth/login", content=b'{"email":"check@example.com","password":"\\ud800"}',
                                              headers={"Content-Type": "application/json"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "Invalid email or password")
        self.assertFalse(verify_password("StrongPassword1!", "damaged-hash"))

    async def test_invalid_unicode_inputs_return_safe_validation_responses(self):
        register = {"email": "check@example.com", "username": "check", "password": "StrongPassword1!", "confirm_password": "StrongPassword1!"}
        cases = []
        for field in ("username", "password"):
            cases.append(("POST", "/api/auth/register", {**register, field: "\ud800"}))
        cases.extend([
            ("POST", "/api/auth/refresh", {"refresh_token": "\ud800"}),
            ("POST", "/api/auth/logout", {"refresh_token": "\ud800"}),
            ("PUT", "/api/auth/change-password", {"current_password": "StrongPassword1!", "new_password": "NewPassword1!", "keep_refresh_token": "\ud800"}),
            ("POST", "/api/feedback", {"scan_id": str(uuid4()), "feedback_type": "false_positive", "comment": "\ud800"}),
            ("PUT", f"/api/feedback/admin/{uuid4()}", {"status": "resolved", "resolution_note": "\ud800"}),
        ])
        for method, path, payload in cases:
            with self.subTest(path=path, fields=tuple(payload)):
                response = await self.client.request(method, path, content=json.dumps(payload), headers={"Content-Type": "application/json"})
                self.assertEqual(response.status_code, 422)
                for error in response.json()["detail"]:
                    self.assertNotIn("input", error)
                    self.assertNotIn("ctx", error)
        self.db.execute.assert_not_awaited()
        self.db.add.assert_not_called()

    async def test_non_string_signed_session_claims_return_401(self):
        credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="fixture")
        for sid in (123, [], {}):
            with patch("app.api.deps.decode_token", return_value={"purpose": "access", "sub": str(uuid4()), "sid": sid}):
                with self.assertRaises(HTTPException) as caught:
                    await get_optional_user(credentials, self.db)
                self.assertEqual(caught.exception.status_code, 401)


class ResearchCountTests(unittest.IsolatedAsyncioTestCase):
    async def test_impossible_aggregate_counts_cannot_be_reported_as_valid_metrics(self):
        baseline = {"meta": {"n": 2, "n_stage2": 1, "ms_total": 2.0, "ms_per_email": 1.0},
                    "zone_counts": {"Legitimate": 1, "Malicious": 1}, "predictions_csv": "zone,score\nLegitimate,0.1\nMalicious,0.9",
                    "n_labeled": 2, "n_pos": 1, "n_neg": 1,
                    "metrics": {"alpha=1%": {"recall": 1.0, "fpr": 0.0, "fp": 0, "fn": 0, "mcc": 1.0}}}
        invalid = []
        for field, value in (("zone_counts", {"Legitimate": -1, "Malicious": 3}),
                             ("zone_counts", {"Unknown": 2}), ("n_labeled", 3), ("n_neg", 2), ("predictions_csv", "")):
            invalid.append({**copy.deepcopy(baseline), field: value})
        for fp, fn in ((2, 0), (0, 2), (2, 2)):
            value = copy.deepcopy(baseline)
            value["metrics"]["alpha=1%"].update(fp=fp, fn=fn)
            invalid.append(value)
        content = b"body,label\nhello,0\nverify,1"
        for payload in invalid:
            with self.subTest(payload=payload), patch.object(research, "request_c3", AsyncMock(return_value=payload)):
                with self.assertRaises(HTTPException) as caught:
                    await research.evaluate(UploadFile(io.BytesIO(content)), "c3-ft")
                self.assertEqual(caught.exception.status_code, 502)
        with patch.object(research, "request_c3", AsyncMock(return_value=baseline)):
            self.assertEqual(await research.evaluate(UploadFile(io.BytesIO(content)), "c3-ft"), baseline)

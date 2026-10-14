"""Explicit local DB/Redis integration, synthetic C3 HTTP responses (NOT ML quality).
Run: python tests/audit_c3_integration.py. Removes only its own test records.
"""
import asyncio
import logging
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.engine import make_url
from app.main import app
from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine, init_db
from app.core.security import hash_password
from app.models.audit import AuditLog
from app.models.enums import UserRole, UserStatus
from app.models.scan import ScanHistory
from app.models.shap import ShapExplanation
from app.models.user import User
from app.services import c3_service
from app.services.cache_service import get_redis
from test_c3_integration import prediction

logging.getLogger("httpx").setLevel(logging.WARNING)


async def main():
    assert make_url(settings.async_database_url).host in ("127.0.0.1", "localhost"), "Local database only"
    await init_db()
    ids = [uuid4() for _ in range(3)]
    emails = [f"c3audit_{i.hex[:14]}@example.com" for i in ids]
    password = "C3AuditPass123!"
    count = 0
    try:
        async with AsyncSessionLocal() as db:
            for i, uid in enumerate(ids):
                db.add(User(id=uid, email=emails[i], username=f"c3audit_{uid.hex[:14]}", password_hash=hash_password(password),
                            role=UserRole.admin if i == 2 else UserRole.user, status=UserStatus.active))
            await db.commit()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as client:
            async def call(method, path, expected=200, token=None, **kwargs):
                nonlocal count
                r = await client.request(method, path, headers={"Authorization": f"Bearer {token}"} if token else {}, **kwargs)
                assert r.status_code == expected, (path, r.status_code, r.text[:180])
                count += 1
                return r.json() if r.content else None

            tokens = [(await call("POST", "/api/auth/login", json={"email": email, "password": password}))["access_token"] for email in emails]
            owner, other, admin = tokens
            with patch.object(settings, "EMAIL_PROVIDER", "c3"), patch.object(c3_service, "request_c3", AsyncMock(return_value=prediction())):
                saved = await call("POST", "/api/check-email", token=owner, json={"sender": "sender@example.com", "subject": "Contract fixture", "body": "Synthetic email"})
                sid = saved["scan_id"]
                assert saved["result_label"] == "malicious" and saved["analysis"]["zone"] == 2
                assert saved["model_version"].startswith("c3:c3-ft:")
                detail = await call("GET", f"/api/scan/{sid}", token=owner)
                assert detail["analysis"] == saved["analysis"]
                explain = await call("GET", f"/api/explain/{sid}", token=owner)
                assert explain["explanation_data"]["c3_explanation"]["channels"]["Header"] == -0.2
                await call("GET", f"/api/scan/{sid}", 403, token=other)
                await call("GET", f"/api/explain/{sid}", 403)
                await call("GET", f"/api/explain/{sid}", token=admin)
                history = await call("GET", "/api/history?result_label=malicious", token=owner)
                assert history["total"] == 1
                await call("GET", "/api/admin/scan-history?result_label=malicious", token=admin)
                feedback = await call("POST", "/api/feedback", 201, token=owner, json={"scan_id": sid, "feedback_type": "false_positive"})
                await call("PUT", f"/api/feedback/admin/{feedback['id']}", token=admin, json={"status": "resolved", "resolution_note": "Synthetic integration check"})
                raw = await call("POST", "/api/check-email", token=owner, json={"raw": "From: a@example.com\nSubject: Fixture\n\nSynthetic body"})
                assert raw["analysis"]["provider"] == "c3"
                eml = await call("POST", "/api/check-email-eml", token=owner, files={"file": ("fixture.eml", b"From: a@example.com\r\nSubject: MIME fixture\r\n\r\nATTACHMENT_SENTINEL")})
                detail = await call("GET", f"/api/scan/{eml['scan_id']}", token=owner)
                assert "ATTACHMENT_SENTINEL" not in detail["input_data"] and "SHA-256" in detail["input_data"]
                await call("POST", "/api/check-email-eml", 422, token=owner, files={"file": ("empty.eml", b"")})
                with patch.object(settings, "C3_MAX_EML_BYTES", 16):
                    await call("POST", "/api/check-email-eml", 413, token=owner, files={"file": ("large.eml", b"x" * 17)})
                await call("POST", "/api/check-email", 422, token=owner, json={"body": "hi", "model": "other"})
            # Detail comes from PostgreSQL even with no model service.
            with patch.object(c3_service, "request_c3", AsyncMock(side_effect=HTTPException(503, "Fixture unavailable"))):
                detail = await call("GET", f"/api/scan/{sid}", token=owner)
                assert detail["analysis"] == saved["analysis"]
                await call("POST", "/api/check-email", 503, token=owner, json={"body": "Do not save a replacement"})
                assert (await call("GET", "/api/history", token=owner))["total"] == 3
            for path in ("info", "reproduce"):
                await call("GET", f"/api/admin/c3/{path}", 401)
                await call("GET", f"/api/admin/c3/{path}", 403, token=owner)
            await call("POST", "/api/admin/c3/evaluate", 403, token=owner, files={"file": ("x.csv", b"body\nhello")})
            with patch.object(c3_service, "request_c3", AsyncMock(return_value=prediction(0))):
                benign = await call("POST", "/api/check-email", token=owner, json={"body": "Early exit fixture"})
                assert benign["analysis"]["p_stage2"] is None and benign["result_label"] == "safe"
            with patch("app.api.routes.research.request_c3", AsyncMock(return_value={"meta": {"n": 1, "n_stage2": 0, "ms_total": 1.2, "ms_per_email": 1.2}, "zone_counts": {"Legitimate": 1}, "predictions_csv": "zone,score\nLegitimate,0.1\n"})):
                await call("POST", "/api/admin/c3/evaluate", token=admin, files={"file": ("x.csv", b"body\nhello")})
                await call("POST", "/api/admin/c3/evaluate", 422, token=admin, files={"file": ("x.csv", b"body\n")})
            await call("DELETE", f"/api/history/{sid}", 204, token=owner)
            async with AsyncSessionLocal() as db:
                assert await db.get(ShapExplanation, UUID(sid)) is None
            print(f"PASS: {count} API checks with real PostgreSQL/Redis; synthetic C3 responses, not real inference.")
    finally:
        async with AsyncSessionLocal() as db:
            await db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(ids)))
            await db.execute(delete(ScanHistory).where(ScanHistory.user_id.in_(ids)))
            await db.execute(delete(User).where(User.id.in_(ids)))
            await db.commit()
        await get_redis().aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

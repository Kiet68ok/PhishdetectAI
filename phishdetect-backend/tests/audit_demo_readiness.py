"""Explicit local HTTP/admin audit. Run with the API listening on 127.0.0.1:8000.

Creates unique audit accounts and removes only those accounts and their scans.
Audit events are retained. Dependency failures are simulated in a separate ASGI
client; the running database, Redis, and API are never stopped.
"""
import asyncio
import logging
import secrets
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
from sqlalchemy import delete, select, func
from sqlalchemy.engine import make_url

from app.main import app
from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine
from app.core.security import hash_password
from app.models.enums import UserRole, UserStatus
from app.models.user import User
from app.models.scan import ScanHistory
from app.models.threat import ThreatFeedSyncRun, ThreatIndicator
from app.services.cache_service import get_redis


async def main():
    assert make_url(settings.async_database_url).host in ("localhost", "127.0.0.1"), "Local DB only"
    logging.getLogger("httpx").setLevel(logging.WARNING)
    ids = [uuid4(), uuid4()]
    password = secrets.token_urlsafe(24) + "Aa1!"
    emails = [f"readiness_{uid.hex}@example.com" for uid in ids]
    checks = 0
    try:
        async with AsyncSessionLocal() as db:
            for uid, email, role in zip(ids, emails, (UserRole.user, UserRole.admin)):
                db.add(User(id=uid, email=email, username=f"ready_{uid.hex}",
                            password_hash=hash_password(password), role=role, status=UserStatus.active))
            await db.commit()
        async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", timeout=20) as client:
            async def call(method, path, expected=200, token=None, **kwargs):
                nonlocal checks
                response = await client.request(method, path,
                    headers={"Authorization": f"Bearer {token}"} if token else {}, **kwargs)
                assert response.status_code == expected, (method, path, response.status_code)
                checks += 1
                return response.json() if response.content else None

            await call("GET", "/health")
            user, admin = [await call("POST", "/api/auth/login", json={"email": email, "password": password}) for email in emails]
            ut, at = user["access_token"], admin["access_token"]
            await call("GET", "/api/admin/stats", 403, token=ut)
            for path in ("/stats", "/scan-history", "/audit-logs"):
                await call("GET", "/api/admin" + path, token=at)
            scan = await call("POST", "/api/check-url", token=ut,
                              json={"url": "https://example.com/readiness-audit"})
            sid = scan["scan_id"]
            await call("GET", f"/api/admin/scan-history/{sid}", token=at)
            feedback = await call("POST", "/api/feedback", 201, token=ut,
                                  json={"scan_id": sid, "feedback_type": "false_negative", "comment": "Local audit fixture"})
            fid = feedback["id"]
            await call("PUT", f"/api/feedback/admin/{fid}", 403, token=ut, json={"status": "resolved"})
            for state in ("reviewed", "resolved", "new"):
                updated = await call("PUT", f"/api/feedback/admin/{fid}", token=at,
                                     json={"status": state, "resolution_note": "Audit workflow verified"})
                assert updated["status"] == state
                assert bool(updated["resolved_at"]) == (state == "resolved")
                mine = await call("GET", "/api/feedback/mine", token=ut)
                assert any(row["id"] == fid and row["status"] == state for row in mine)
            await call("GET", "/api/feedback/admin", token=at)
            for tokens in (user, admin):
                await call("POST", "/api/auth/logout", 204, token=tokens["access_token"],
                           json={"refresh_token": tokens["refresh_token"]})
                await call("GET", "/api/auth/me", 401, token=tokens["access_token"])
        print(f"PASS: {checks} local HTTP checks including real admin feedback transitions and logout revocation")

        async with AsyncSessionLocal() as db:
            count = (await db.execute(select(func.count()).select_from(ThreatIndicator))).scalar_one()
            print(f"Threat indicators stored: {count}")
            rows = (await db.execute(select(ThreatFeedSyncRun).order_by(ThreatFeedSyncRun.started_at.desc()).limit(4))).scalars()
            for row in rows:
                print(f"Feed record: {row.source.value}, {row.status.value}, received={row.records_received}, started={row.started_at}")

        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://audit") as client:
            with patch("app.main.AsyncSessionLocal", side_effect=ConnectionError("simulated DB outage")):
                response = await client.get("/health")
                assert response.status_code == 503
                print("DB outage simulation: /health -> 503")
            with patch("app.services.cache_service.get_redis") as redis_factory:
                redis_factory.return_value.eval = AsyncMock(side_effect=ConnectionError("simulated Redis outage"))
                response = await client.post("/api/check-url", json={"url": "https://example.com"})
                assert response.status_code == 503
                print("Redis outage simulation: /api/check-url -> 503 (quota protection retained)")
    finally:
        async with AsyncSessionLocal() as db:
            await db.execute(delete(ScanHistory).where(ScanHistory.user_id.in_(ids)))
            await db.execute(delete(User).where(User.id.in_(ids)))
            await db.commit()
        await get_redis().aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

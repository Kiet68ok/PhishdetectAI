"""Explicit local integration audit: python tests/audit_integration.py.
Creates two uniquely named test accounts and scans in the configured local database.
"""
import asyncio
import logging
import sys
from pathlib import Path
from uuid import uuid4
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from sqlalchemy.engine import make_url
from app.main import app
from app.core.config import settings
from app.core.database import engine
from app.services.cache_service import get_redis
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("phishdetect.email").setLevel(logging.WARNING)

async def main():
    assert make_url(settings.async_database_url).host in ("localhost", "127.0.0.1"), "Local database only"
    count = 0
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        async def call(method, path, expected=200, token=None, **kwargs):
            nonlocal count
            headers = {"Authorization": "Bearer " + token} if token else {}
            r = await client.request(method, path, headers=headers, **kwargs)
            assert r.status_code == expected, (method, path, r.status_code, r.text[:180])
            count += 1
            return r.json() if r.content else None

        accounts = []
        for i in range(2):
            name = "audit_" + uuid4().hex[:14]
            email = name + "@example.com"
            payload = dict(email=email, username=name, password="AuditPass123!", confirm_password="AuditPass123!")
            registered = await call("POST", "/api/auth/register", 201, json=payload)
            await call("POST", "/api/auth/register", 409, json=payload)
            await call("POST", "/api/auth/login", 403, json=dict(email=email, password="AuditPass123!"))
            await call("GET", "/api/auth/verify-email", params={"token": registered["demo_verification_token"]})
            await call("POST", "/api/auth/login", 401, json=dict(email=email, password="WrongPass123!"))
            login = await call("POST", "/api/auth/login", json=dict(email=email, password="AuditPass123!"))
            accounts.append((email, login))
        email, first = accounts[0]
        token = first["access_token"]
        other = accounts[1][1]["access_token"]
        await call("GET", "/api/admin/stats", 403, token=token)
        scan = await call("POST", "/api/check-url", token=token, json={"url": "https://example.com/" + uuid4().hex})
        scan_id = scan["scan_id"]
        await call("GET", "/api/scan/" + scan_id, 403, token=other)
        await call("GET", "/api/explain/" + scan_id, 403, token=other)
        await call("DELETE", "/api/history/" + scan_id, 404, token=other)
        await call("POST", "/api/feedback", 404, token=other, json={"scan_id": scan_id, "feedback_type": "false_negative"})
        await call("GET", "/api/explain/" + scan_id, token=token)
        await call("POST", "/api/feedback", 201, token=token, json={"scan_id": scan_id, "feedback_type": "false_negative"})
        await call("POST", "/api/feedback", 409, token=token, json={"scan_id": scan_id, "feedback_type": "false_negative"})
        history = await call("GET", "/api/history", token=other)
        assert history["total"] == 0
        second = await call("POST", "/api/auth/login", json=dict(email=email, password="AuditPass123!"))
        await call("PUT", "/api/auth/change-password", 400, token=token, json=dict(current_password="WrongPass123!", new_password="ChangedPass123!"))
        await call("PUT", "/api/auth/change-password", 204, token=token, json=dict(current_password="AuditPass123!", new_password="ChangedPass123!", keep_refresh_token=first["refresh_token"]))
        await call("GET", "/api/auth/me", token=token)
        await call("GET", "/api/auth/me", 401, token=second["access_token"])
        await call("POST", "/api/auth/refresh", 401, json={"refresh_token": second["refresh_token"]})
        await call("POST", "/api/auth/login", 401, json=dict(email=email, password="AuditPass123!"))
        await call("DELETE", "/api/history/" + scan_id, 204, token=token)
        assert await call("GET", "/api/feedback/mine", token=token) == []
        await call("POST", "/api/auth/logout", 204, token=token, json={"refresh_token": first["refresh_token"]})
        await call("GET", "/api/auth/me", 401, token=token)
        await call("POST", "/api/auth/refresh", 401, json={"refresh_token": first["refresh_token"]})
        await call("POST", "/api/auth/logout", 204, token=other, json={"refresh_token": accounts[1][1]["refresh_token"]})
        print(f"PASS: {count} API checks (registration, activation, roles, ownership, feedback, password change, session revocation)")
    await get_redis().aclose()
    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())

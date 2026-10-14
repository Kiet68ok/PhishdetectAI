"""Local PostgreSQL/Redis + REAL C3 inference regression audit, with own-row cleanup.

Run from backend: python tests/audit_release.py
Does not modify supplied models, thresholds, datasets or research results.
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
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from app.main import app
from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine, init_db
from app.models.audit import AuditLog
from app.models.enums import UserRole
from app.models.scan import ScanHistory
from app.models.user import User
from app.models.feedback import UserFeedback
from app.services import cache_service, url_model_service

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("phishdetect.email").setLevel(logging.WARNING)


async def main():
    assert make_url(settings.async_database_url).host in {"localhost", "127.0.0.1"}, "Use a local test database"
    assert settings.URL_PROVIDER == "c3_url" and settings.EMAIL_PROVIDER == "c3", "Real C3 providers required"
    await init_db()
    marker = "release_" + uuid4().hex[:12]
    names = [marker + str(i) for i in range(3)]
    emails = [name + "@example.com" for name in names]
    uids = []
    cache_keys = []
    count = 0
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost", timeout=90) as client:
            async def call(method, path, expected=200, token=None, **kwargs):
                nonlocal count
                response = await client.request(method, path, headers={"Authorization": f"Bearer {token}"} if token else {}, **kwargs)
                assert response.status_code == expected, (path, response.status_code, response.text[:150])
                count += 1
                return response.json() if response.content else None

            assert (await call("GET", "/api/url-engine"))["status"] == "ready"
            assert (await call("GET", "/api/email-engine"))["status"] == "ready"
            for authorization in ("Bearer", "Basic invalid"):
                response = await client.post("/api/check-url", headers={"Authorization": authorization}, json={"url": "https://example.com"})
                assert response.status_code == 401, "Malformed credentials must not create a guest scan"
                count += 1
            tokens = []
            for index, name in enumerate(names):
                payload = {"email": emails[index], "username": name, "password": "ReleasePass123!", "confirm_password": "ReleasePass123!"}
                if index == 0:
                    responses = await asyncio.gather(*[client.post("/api/auth/register", json=payload) for _ in range(2)])
                    assert sorted(r.status_code for r in responses) == [201, 409], "Concurrent registration must have one winner"
                    count += 2
                    registered = next(r.json() for r in responses if r.status_code == 201)
                else:
                    registered = await call("POST", "/api/auth/register", 201, json=payload)
                uids.append(UUID(registered["id"]))
                await call("POST", "/api/auth/login", 403, json={"email": emails[index], "password": "ReleasePass123!"})
                await call("GET", "/api/auth/verify-email", params={"token": registered["demo_verification_token"]})
                if index == 0:
                    async with AsyncSessionLocal() as db:
                        original_verified_at = (await db.get(User, uids[0])).email_verified_at
                    await asyncio.gather(*[
                        call("GET", "/api/auth/verify-email", params={"token": registered["demo_verification_token"]})
                        for _ in range(3)
                    ])
                    async with AsyncSessionLocal() as db:
                        assert (await db.get(User, uids[0])).email_verified_at == original_verified_at, "Repeated activation must preserve its first timestamp"
                tokens.append(await call("POST", "/api/auth/login", json={"email": emails[index], "password": "ReleasePass123!"}))
            async with AsyncSessionLocal() as db:
                admin_user = await db.get(User, uids[2])
                admin_user.role = UserRole.admin
                await db.commit()
            owner, other, admin = [t["access_token"] for t in tokens]
            await call("GET", "/api/admin/stats", 403, token=owner)
            url = f"https://example.com/{marker}#original"
            cache_keys.extend(cache_service._cache_key(u) for u in [url, url.replace("#original", "#changed"), url + "-redis"])
            first = await call("POST", "/api/check-url", token=owner, json={"url": url})
            assert first["analysis"]["provider"] == "c3_url" and first["detection_method"] == "ml"
            explanation = await call("GET", f"/api/explain/{first['scan_id']}", token=owner)
            assert len(explanation["explanation_data"]["analysis"]["features"]) == 56
            reopened = await call("GET", f"/api/scan/{first['scan_id']}", token=owner)
            assert reopened["confidence_score"] == first["confidence_score"], "History detail must retain model precision"
            personal = await call("GET", "/api/history", token=owner)
            assert personal["items"][0]["confidence_score"] == first["confidence_score"]
            admin_detail = await call("GET", f"/api/admin/scan-history/{first['scan_id']}", token=admin)
            assert admin_detail["confidence_score"] == first["confidence_score"]
            await call("GET", f"/api/explain/{first['scan_id']}", 403, token=other)
            await call("GET", f"/api/scan/{first['scan_id']}", 403)
            with patch.object(url_model_service, "predict_url", AsyncMock(side_effect=AssertionError("Cache must reuse original inference"))):
                cached = await call("POST", "/api/v1/scan", token=owner, json={"url": url})
            assert cached["risk_score"] == first["confidence_score"]
            changed = await call("POST", "/api/check-url", token=owner, json={"url": url.replace("#original", "#changed")})
            assert changed["detection_method"] == "ml" and changed["analysis"]["url"].endswith("#changed")
            broken_redis = AsyncMock()
            # Losing only cached results can still fall back to live inference.
            broken_redis.eval.return_value = 1
            broken_redis.get.side_effect = broken_redis.set.side_effect = RedisConnectionError("test outage")
            with patch.object(cache_service, "get_redis", return_value=broken_redis):
                live = await call("POST", "/api/check-url", token=owner, json={"url": url + "-redis"})
                assert live["analysis"]["provider"] == "c3_url"
            history_before = (await call("GET", "/api/history", token=owner))["total"]
            broken_redis.eval.side_effect = RedisConnectionError("test quota outage")
            with patch.object(cache_service, "get_redis", return_value=broken_redis), patch.object(url_model_service, "predict_url", AsyncMock()) as infer:
                await call("POST", "/api/check-url", 503, token=owner, json={"url": url + "-quota-outage"})
                infer.assert_not_awaited()
            for status in [503, 504]:
                with patch.object(url_model_service, "predict_url", AsyncMock(side_effect=HTTPException(status, "Model not available"))):
                    await call("POST", "/api/check-url", status, token=owner, json={"url": url + "-failure"})
            assert (await call("GET", "/api/history", token=owner))["total"] == history_before
            feedback = {"scan_id": first["scan_id"], "feedback_type": "false_positive", "comment": "Release audit comment"}
            responses = await asyncio.gather(*[client.post("/api/feedback", json=feedback, headers={"Authorization": f"Bearer {owner}"}) for _ in range(2)])
            assert sorted(r.status_code for r in responses) == [201, 409], "Concurrent feedback must have one winner"
            count += 2
            item = next(r.json() for r in responses if r.status_code == 201)
            assert item["comment"] == feedback["comment"]
            await call("PUT", f"/api/feedback/admin/{item['id']}", token=admin, json={"status": "resolved", "resolution_note": "Reviewed test fixture"})
            revised = await call("PUT", f"/api/feedback/admin/{item['id']}", token=admin, json={"status": "resolved", "resolution_note": "Updated without changing status"})
            assert revised["resolution_note"] == "Updated without changing status"
            preserved = await call("PUT", f"/api/feedback/admin/{item['id']}", token=admin, json={"status": "resolved"})
            assert preserved["resolution_note"] == revised["resolution_note"]
            cleared = await call("PUT", f"/api/feedback/admin/{item['id']}", token=admin, json={"status": "resolved", "resolution_note": ""})
            assert cleared["resolution_note"] is None
            for model in ["c3", "c3-ft"]:
                email = await call("POST", "/api/check-email", token=owner, json={"body": f"Hello team. Project meeting tomorrow. {marker}", "model": model})
                assert email["analysis"]["meta"]["model"] == model and marker in email["input_data"]
                saved_email = await call("GET", f"/api/scan/{email['scan_id']}", token=owner)
                assert saved_email["confidence_score"] == email["confidence_score"] == saved_email["analysis"]["score"]
            await call("POST", "/api/check-email", token=owner, json={"raw": f"From: test@example.com\nSubject: {marker}\n\nMeeting reminder."})
            await call("POST", "/api/check-email-eml", token=owner, files={"file": ("test.eml", f"From: test@example.com\r\nSubject: {marker}\r\n\r\nTest attachment-free email.".encode())})
            await call("GET", "/api/history?start_date=2026-10-10&end_date=2026-10-01", 422, token=owner)
            filtered = await call("GET", "/api/admin/scan-history", token=admin, params={"keyword": marker, "user_id": str(uids[0]), "source": "web"})
            assert filtered["total"] == 8, filtered["total"]
            first_row = next(row for row in filtered["items"] if row["id"] == first["scan_id"])
            assert first_row["confidence_score"] == first["confidence_score"]
            stats = await call("GET", "/api/admin/stats", token=admin)
            assert sum(stats["verdict_counts"].values()) == stats["scans_last_24h"]
            assert sum(stats["method_counts"].values()) == stats["scans_last_24h"]
            published = await call("GET", "/api/admin/c3/published-results", token=admin)
            assert published["rerun_on_this_machine"] is False
            await call("GET", "/api/admin/c3/published-results", 403, token=owner)
            await call("GET", "/api/admin/c3/info", token=admin)
            await call("POST", "/api/admin/c3/evaluate", token=admin, files={"file": ("test.csv", b"body,label\nMeeting reminder tomorrow,0\n")})
            for task in ["main", "verified"]:
                reproduced = await call("GET", "/api/admin/c3/reproduce", token=admin, params={"task": task})
                assert reproduced["n_seeds"] == 5 and all(row["all_match"] for row in reproduced["rows"])
            await call("POST", "/api/history/bulk-delete", 204, token=other, json={"scan_ids": [first["scan_id"]]})
            await call("GET", f"/api/scan/{first['scan_id']}", token=owner)
            await call("POST", "/api/history/bulk-delete", 204, token=owner, json={"scan_ids": [first["scan_id"], cached["scan_id"]]})
            async with AsyncSessionLocal() as db:
                assert await db.get(UserFeedback, UUID(item["id"])) is None
            await call("POST", "/api/auth/logout", 204, token=owner, json={"refresh_token": tokens[0]["refresh_token"]})
            await call("GET", "/api/auth/me", 401, token=owner)
            print(f"PASS: {count} API checks; real C3, both email models, raw/EML, URL/cache, outage recovery, concurrent writes, ownership, feedback, admin and research reproduction.")
    finally:
        async with AsyncSessionLocal() as db:
            created_ids = (await db.execute(select(User.id).where(User.email.in_(emails)))).scalars().all()
            await db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(created_ids)))
            await db.execute(delete(ScanHistory).where(ScanHistory.user_id.in_(created_ids)))
            await db.execute(delete(User).where(User.id.in_(created_ids)))
            await db.commit()
        if cache_keys:
            await cache_service.get_redis().delete(*cache_keys)
        await cache_service.get_redis().aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

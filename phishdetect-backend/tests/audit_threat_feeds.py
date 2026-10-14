"""Real PostgreSQL feed regression checks; all fixture writes roll back.

Run locally from backend: python tests/audit_threat_feeds.py
Only the additive, idempotent schema upgrade persists. No real feed is downloaded.
"""
import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from sqlalchemy import func, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import engine, init_db
from app.models.enums import SyncRunStatus, ThreatFeedSource
from app.models.threat import ThreatFeedSyncRun, ThreatIndicator
from app.services import threat_feed_service as feeds
from app.services.blacklist_service import hash_url, is_blacklisted, normalize_url


async def main():
    assert make_url(settings.async_database_url).host in {"localhost", "127.0.0.1"}, "Use a local database"
    await init_db()
    count = 0

    def check(value, message):
        nonlocal count
        assert value, message
        count += 1

    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                async with AsyncSession(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False) as db:
                    marker = uuid4().hex
                    original = f"https://{marker}.example.com/Login?token=A"
                    legacy = ThreatFeedSyncRun(source=ThreatFeedSource.openphish, status=SyncRunStatus.completed,
                                               normalization_version=1)
                    db.add(legacy)
                    await db.flush()
                    db.add(ThreatIndicator(sync_run_id=legacy.id, source=legacy.source,
                                           normalized_url=normalize_url(original), url_hash=hash_url(normalize_url(original)),
                                           normalization_version=1))
                    await db.flush()
                    check(await is_blacklisted(db, normalize_url(original)) is None, "v1 cannot masquerade as v2")
                    # Deliberately use the same hash to test the version guard as well as namespace separation.
                    await db.execute(update(ThreatIndicator).where(ThreatIndicator.sync_run_id == legacy.id)
                                     .values(url_hash="a" * 64))

                    async def sync(lines):
                        response = httpx.Response(200, text=lines, request=httpx.Request("GET", "https://feed.example"))
                        with patch.object(feeds.httpx.AsyncClient, "get", new=AsyncMock(return_value=response)):
                            return await feeds.sync_openphish(db)

                    run = await sync(original + "\n" + original + "\nfile:///bad")
                    check(run.status == SyncRunStatus.completed and run.records_upserted == 1, "validated, deduplicated import")
                    hit = await is_blacklisted(db, normalize_url(original))
                    check(hit is not None and hit.sync_run_id == run.id, "exact feed lookup")
                    check(await is_blacklisted(db, normalize_url(original.replace("/Login", "/login"))) is None, "case-sensitive path")
                    check(await is_blacklisted(db, normalize_url(original.replace("token=A", "token=a"))) is None, "case-sensitive query")
                    check(await is_blacklisted(db, normalize_url(original.replace("Login?", "Login/?"))) is None, "trailing slash")
                    check(not (await db.execute(select(ThreatIndicator.is_active).where(
                        ThreatIndicator.sync_run_id == legacy.id))).scalar_one(), "legacy retained but retired after refresh")

                    await db.execute(update(ThreatIndicator).where(ThreatIndicator.id == hit.id)
                                     .values(expires_at=datetime.now(timezone.utc) - timedelta(days=1)))
                    check(await is_blacklisted(db, normalize_url(original)) is None, "expired indicators cannot match")
                    await sync(original)
                    check(await is_blacklisted(db, normalize_url(original)) is not None, "fresh snapshot reactivates confirmed URL")

                    bad = await sync("<html>unavailable</html>")
                    check(bad.status == SyncRunStatus.failed, "invalid feed records a failure")
                    check(await is_blacklisted(db, normalize_url(original)) is not None, "invalid download retains previous snapshot")

                    changed = original + "&new=1"
                    real_upsert = feeds._upsert_indicators

                    async def fail_after_write(*args):
                        await real_upsert(*args)
                        await db.execute(text("SELECT 1 / 0"))  # real PostgreSQL transaction failure

                    with patch.object(feeds, "_upsert_indicators", side_effect=fail_after_write):
                        failed = await sync(changed)
                    check(failed.status == SyncRunStatus.failed and failed.records_upserted == 0, "DB failure recorded after savepoint rollback")
                    check(await is_blacklisted(db, normalize_url(original)) is not None, "DB failure rolls back retirement")
                    check(await is_blacklisted(db, normalize_url(changed)) is None, "DB failure rolls back newly imported URL")

                    replacement = await sync(changed)
                    check(replacement.status == SyncRunStatus.completed, "subsequent sync recovers")
                    check(await is_blacklisted(db, normalize_url(original)) is None, "absent URL retired only after success")
                    check(await is_blacklisted(db, normalize_url(changed)) is not None, "new snapshot is active")

                    entries = [{"url": original, "verified": "yes", "online": "yes"},
                               {"url": changed, "verified": "yes", "online": "no"}]
                    response = httpx.Response(200, json=entries, request=httpx.Request("GET", "https://feed.example"))
                    with patch.object(feeds.httpx.AsyncClient, "get", new=AsyncMock(return_value=response)):
                        pt = await feeds.sync_phishtank(db)
                    check(pt.status == SyncRunStatus.completed and pt.records_upserted == 1, "only verified online PhishTank entries imported")
            finally:
                await transaction.rollback()
            remaining = (await connection.execute(select(func.count()).select_from(ThreatIndicator).where(
                ThreatIndicator.normalized_url.contains(marker)))).scalar_one()
            check(remaining == 0, "all fixture indicators rolled back")
        print(f"PASS: {count} PostgreSQL feed checks; matching, migration, expiry, atomic refresh and recovery; fixtures rolled back.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

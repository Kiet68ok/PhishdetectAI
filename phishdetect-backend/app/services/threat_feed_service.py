import bz2
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlsplit, urlunsplit

import httpx
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.enums import SyncRunStatus, ThreatFeedSource
from app.models.threat import ThreatFeedSyncRun, ThreatIndicator
from app.services.blacklist_service import NORMALIZATION_VERSION, hash_url, normalize_url

logger = logging.getLogger("phishdetect.threat_feed")
FEED_SYNC_INTERVAL = timedelta(hours=12)
FEED_RETRY_INTERVAL = timedelta(hours=1)
PHISHTANK_USER_AGENT = "PhishTank/PhishDetect (+https://github.com/Kiet68ok/phishdetect)"


def next_sync_time(last_run: ThreatFeedSyncRun | None, now: datetime) -> datetime:
    if last_run is None or last_run.normalization_version != NORMALIZATION_VERSION:
        return now  # Includes the one-time refresh of legacy, lossy hashes.
    interval = FEED_SYNC_INTERVAL if last_run.status == SyncRunStatus.completed else FEED_RETRY_INTERVAL
    return (last_run.completed_at or last_run.started_at) + interval


async def sync_due_feeds(db: AsyncSession) -> None:
    sources = [(ThreatFeedSource.openphish, sync_openphish)]
    if settings.PHISHTANK_ENABLED:
        sources.append((ThreatFeedSource.phishtank, sync_phishtank))
    for source, sync in sources:
        last = (await db.execute(
            select(ThreatFeedSyncRun).where(ThreatFeedSyncRun.source == source)
            .order_by(ThreatFeedSyncRun.started_at.desc(), ThreatFeedSyncRun.id).limit(1)
        )).scalar_one_or_none()
        now = datetime.now(timezone.utc)
        if next_sync_time(last, now) <= now:
            if last is not None and last.normalization_version != NORMALIZATION_VERSION:
                logger.warning("%s: refreshing legacy feed data; v1 rows are retained but excluded from matching", source.value)
            await sync(db)


def _valid_urls(urls: list[str]) -> list[str]:
    normalized = set()
    for url in urls:
        try:
            normalized.add(normalize_url(url))
        except (ValueError, TypeError):
            continue
    if not normalized:
        raise ValueError("Feed contained no valid HTTP(S) URLs; previous snapshot retained")
    return sorted(normalized)


def _sync_error(exc: Exception) -> str:
    # httpx exception strings can contain request URLs, including API keys.
    if isinstance(exc, httpx.HTTPStatusError):
        return f"Feed server returned HTTP {exc.response.status_code}; retry scheduled"
    if isinstance(exc, httpx.TimeoutException):
        return "Feed request timed out; retry scheduled"
    return f"Feed sync failed ({type(exc).__name__}); previous snapshot retained; retry scheduled"


def _phishtank_feed_url(feed_url: str, api_key: str) -> str:
    api_key = api_key.strip()
    if not api_key:
        return feed_url

    parsed = urlsplit(feed_url)
    path = parsed.path.rstrip("/")
    for suffix in ("/online-valid.json.bz2", "/online-valid.json"):
        if path.endswith(suffix):
            path = path[:-len(suffix)]
            break
    path = f"{path}/{quote(api_key, safe='')}/online-valid.json.bz2"
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


def _parse_phishtank_entries(content: bytes) -> list:
    if content.startswith(b"BZh"):
        content = bz2.decompress(content)
    entries = json.loads(content)
    if not isinstance(entries, list):
        raise ValueError("Expected a PhishTank URL list")
    return entries


async def _upsert_indicators(db: AsyncSession, sync_run_id: uuid.UUID, source: ThreatFeedSource, urls: list[str]) -> int:
    now = datetime.now(timezone.utc)
    normalized_urls = _valid_urls(urls)
    # Bound statement size while avoiding one database round trip per URL.
    for offset in range(0, len(normalized_urls), 500):
        rows = [dict(
            id=uuid.uuid4(), sync_run_id=sync_run_id, source=source,
            normalized_url=url, url_hash=hash_url(url), normalization_version=NORMALIZATION_VERSION,
            is_active=True, first_seen_at=now, last_seen_at=now,
        ) for url in normalized_urls[offset:offset + 500]]
        stmt = (
            pg_insert(ThreatIndicator)
            .values(rows)
            .on_conflict_do_update(
                constraint="uq_threat_indicator_source_hash",
                set_={"last_seen_at": now, "is_active": True, "sync_run_id": sync_run_id,
                      "normalization_version": NORMALIZATION_VERSION, "expires_at": None},
            )
        )
        await db.execute(stmt)
    # Both providers supply current snapshots. Retire absent/legacy rows only
    # after successful validation and import, in the same savepoint.
    await db.execute(update(ThreatIndicator).where(
        ThreatIndicator.source == source, ThreatIndicator.is_active.is_(True),
        ThreatIndicator.sync_run_id != sync_run_id,
    ).values(is_active=False))
    return len(normalized_urls)


async def sync_openphish(db: AsyncSession) -> ThreatFeedSyncRun:
    """UC35: fetches the free, unauthenticated OpenPhish feed (plain text,
    one URL per line)."""
    run = ThreatFeedSyncRun(source=ThreatFeedSource.openphish, status=SyncRunStatus.running,
                           normalization_version=NORMALIZATION_VERSION)
    db.add(run)
    await db.flush()

    try:
        # follow_redirects: feed thường chuyển hướng (302) sang địa chỉ mới; httpx mặc định không tự đi theo.
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            resp = await client.get(settings.OPENPHISH_FEED_URL)
            resp.raise_for_status()
        urls = [line.strip() for line in resp.text.splitlines() if line.strip()]

        run.records_received = len(urls)
        async with db.begin_nested():
            upserted = await _upsert_indicators(db, run.id, ThreatFeedSource.openphish, urls)
        run.records_upserted = upserted
        run.status = SyncRunStatus.completed
        run.completed_at = datetime.now(timezone.utc)
    except Exception as exc:  # noqa: BLE001
        run.status = SyncRunStatus.failed
        run.error_message = _sync_error(exc)
        logger.warning("OpenPhish: %s", run.error_message)
        run.completed_at = datetime.now(timezone.utc)

    await db.commit()
    logger.info("OpenPhish sync %s: received=%s, imported=%s, normalization=v%s",
                run.status.value, run.records_received, run.records_upserted, run.normalization_version)
    return run


async def sync_phishtank(db: AsyncSession) -> ThreatFeedSyncRun:
    """UC34: fetches PhishTank's JSON feed with its documented app-key URL
    when configured, or the limited public JSON endpoint otherwise."""
    run = ThreatFeedSyncRun(source=ThreatFeedSource.phishtank, status=SyncRunStatus.running,
                           normalization_version=NORMALIZATION_VERSION)
    db.add(run)
    await db.flush()

    try:
        feed_url = _phishtank_feed_url(settings.PHISHTANK_FEED_URL, settings.PHISHTANK_API_KEY)
        async with httpx.AsyncClient(
            timeout=60,
            follow_redirects=True,
            headers={"User-Agent": PHISHTANK_USER_AGENT},
        ) as client:
            resp = await client.get(feed_url)
            resp.raise_for_status()
        entries = _parse_phishtank_entries(resp.content)
        urls = [e["url"] for e in entries if isinstance(e, dict)
                and e.get("verified") == "yes" and e.get("online") == "yes" and e.get("url")]

        run.records_received = len(urls)
        async with db.begin_nested():
            upserted = await _upsert_indicators(db, run.id, ThreatFeedSource.phishtank, urls)
        run.records_upserted = upserted
        run.status = SyncRunStatus.completed
        run.completed_at = datetime.now(timezone.utc)
    except Exception as exc:  # noqa: BLE001
        run.status = SyncRunStatus.failed
        run.error_message = _sync_error(exc)
        logger.warning("PhishTank: %s", run.error_message)
        run.completed_at = datetime.now(timezone.utc)

    await db.commit()
    logger.info("PhishTank sync %s: received=%s, imported=%s, normalization=v%s",
                run.status.value, run.records_received, run.records_upserted, run.normalization_version)
    return run

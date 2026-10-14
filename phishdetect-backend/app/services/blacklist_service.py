import hashlib
from urllib.parse import urlsplit

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.threat import ThreatIndicator
from app.schemas.scan import URLScanRequest


NORMALIZATION_VERSION = 2


def normalize_url(raw_url: str) -> str:
    """Feed policy: HTTP/HTTPS share a host match; path/query/fragment stay exact.

    Only the authority is case insensitive. Never lowercase path/query, decode
    percent escapes or remove a non-root trailing slash. Preserve the existing
    cross-scheme feed policy (bare user inputs default to HTTPS), independently
    of the ML cache, which always keys on the complete original input.
    """
    url = URLScanRequest(url=raw_url).url
    parsed = urlsplit(url)
    tail = url.split("://", 1)[1][len(parsed.netloc):]
    if not tail.startswith("/"):
        tail = "/" + tail
    return parsed.netloc.lower() + tail


def hash_url(normalized_url: str) -> str:
    # A new namespace prevents legacy lowercased rows from colliding with v2.
    return hashlib.sha256(f"feed:v{NORMALIZATION_VERSION}:{normalized_url}".encode("utf-8")).hexdigest()


async def is_blacklisted(db: AsyncSession, normalized_url: str) -> ThreatIndicator | None:
    """BR-04: a current feed match bypasses ML; it is not a model probability."""
    stmt = select(ThreatIndicator).where(
        ThreatIndicator.url_hash == hash_url(normalized_url),
        ThreatIndicator.normalization_version == NORMALIZATION_VERSION,
        ThreatIndicator.is_active.is_(True),
        or_(ThreatIndicator.expires_at.is_(None), ThreatIndicator.expires_at > func.now()),
    ).order_by(ThreatIndicator.last_seen_at.desc(), ThreatIndicator.id).limit(1)
    result = await db.execute(stmt)
    return result.scalars().first()

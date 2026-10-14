from fastapi import HTTPException, Request, status

from app.api.deps import get_client_ip
from app.core.config import settings
from app.services.cache_service import check_rate_limit, RateLimitUnavailable


async def enforce_scan_rate_limit(request: Request) -> None:
    # Không xác định được IP (hiếm) thì gom chung vào một "xô" để vẫn bị giới hạn.
    client_ip = get_client_ip(request) or "unknown"
    try:
        allowed = await check_rate_limit(client_ip)
    except RateLimitUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
            "Scan quota service is temporarily unavailable. Please retry shortly.",
            headers={"Retry-After": "5"}) from None
    if not allowed:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
            f"Rate limit exceeded: {settings.RATE_LIMIT_PER_MINUTE} scans/minute per IP",
            headers={"Retry-After": "60"})

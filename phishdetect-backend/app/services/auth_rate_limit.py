"""Atomic auth-only limits. Never reads, expires, or deletes scan cache keys."""
import hashlib
import hmac
from functools import lru_cache

from fastapi import HTTPException, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.api.deps import get_client_ip
from app.core.config import settings

_WINDOW = """
local n = redis.call('INCR', KEYS[1])
local ttl = redis.call('TTL', KEYS[1])
if ttl < 0 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
    ttl = tonumber(ARGV[1])
end
return {n, ttl}
"""

# Check every blocker before reserving an email slot. A rejected request must
# not start another cooldown, consume another hourly slot, or extend a window.
_EMAIL_WINDOW = """
local cooldown = redis.call('TTL', KEYS[1])
if cooldown == -1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
    cooldown = tonumber(ARGV[1])
end
local count = tonumber(redis.call('GET', KEYS[2]) or '0')
local hourly = redis.call('TTL', KEYS[2])
if hourly == -1 then
    redis.call('EXPIRE', KEYS[2], ARGV[3])
    hourly = tonumber(ARGV[3])
end
local wait = tonumber(ARGV[4])
if cooldown >= 0 then wait = math.max(wait, cooldown, 1) end
if count >= tonumber(ARGV[2]) then wait = math.max(wait, hourly, 1) end
if wait > 0 then return {0, wait} end
if ARGV[5] == '1' then
    redis.call('SET', KEYS[1], '1', 'EX', ARGV[1])
    local n = redis.call('INCR', KEYS[2])
    if n == 1 then redis.call('EXPIRE', KEYS[2], ARGV[3]) end
end
return {1, 0}
"""


@lru_cache
def auth_redis() -> Redis:
    return Redis.from_url(settings.REDIS_URL, socket_connect_timeout=3, socket_timeout=3)


def _key(value: str) -> str:
    return hmac.new(settings.JWT_SECRET_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def _limited(seconds: int) -> HTTPException:
    wait = max(1, seconds)
    return HTTPException(429, f"Bạn đã gửi nhiều yêu cầu. Vui lòng thử lại sau {wait} giây.",
                         headers={"Retry-After": str(wait), "Cache-Control": "no-store"})


def _unavailable() -> HTTPException:
    return HTTPException(503, "Dịch vụ giới hạn yêu cầu tạm thời không khả dụng. Vui lòng thử lại.",
                         headers={"Retry-After": "30"})


async def _email_limit(client: Redis, email: str, namespace: str,
                       ip_wait: int = 0, *, reserve: bool = True) -> None:
    prefix = f"auth:{namespace}:v1:"
    digest = _key(email.strip().lower())
    allowed, wait = await client.eval(
        _EMAIL_WINDOW, 2, prefix + "cooldown:" + digest, prefix + "email:" + digest,
        settings.VERIFICATION_COOLDOWN_SECONDS, settings.AUTH_EMAILS_PER_HOUR,
        3600, ip_wait, int(reserve),
    )
    if not int(allowed):
        raise _limited(int(wait))


async def enforce_auth_email_limit(email: str, *, namespace: str = "verification") -> None:
    """Reserve email quota only after registration passes its conflict checks."""
    try:
        await _email_limit(auth_redis(), email, namespace)
    except RedisError:
        raise _unavailable() from None


async def enforce_auth_limit(
    request: Request,
    action: str,
    email: str | None = None,
    *,
    namespace: str = "verification",
    reserve_email: bool = True,
) -> None:
    """Apply identical limits to existing and unknown email addresses.

    Password recovery has its own credential-delivery cooldown. It must not be
    blocked merely because the same person just registered or resent a
    verification email; existing verification limits keep their original keys.
    Registration preflights with reserve_email=False, then reserves after its
    database uniqueness checks, so a 409 cannot spend the email sending budget.
    """
    client = auth_redis()
    prefix = f"auth:{namespace}:v1:"
    try:
        count, ttl = await client.eval(_WINDOW, 1, prefix + action + ":ip:" + _key(get_client_ip(request) or "unknown"), 60)
        ip_wait = max(1, int(ttl)) if int(count) > settings.AUTH_REQUESTS_PER_MINUTE else 0
        if email is not None:
            await _email_limit(client, email, namespace, ip_wait, reserve=reserve_email)
        elif ip_wait:
            raise _limited(ip_wait)
    except RedisError:
        raise _unavailable() from None

"""Google OIDC and short-lived browser-bound transactions; never persist provider tokens."""
import hashlib
import hmac
import json
import logging
import re
import secrets
from functools import lru_cache
from urllib.parse import urlsplit

import httpx
from authlib.integrations.httpx_client import AsyncOAuth2Client
from authlib.oidc.core import CodeIDToken
from fastapi import HTTPException, Request
from joserfc import jwt
from joserfc.jwk import KeySet
from pydantic import EmailStr, TypeAdapter
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
COOKIE_PATH = "/api/auth/google"
BROWSER_COOKIE = "pd_google_browser"
COMPLETE_COOKIE = "pd_google_complete"
OPAQUE = re.compile(r"^[A-Za-z0-9_-]{43}$")
ALLOWED_NEXT = {"/", "/profile"}
SAFE_OIDC_CLAIMS = {"iss", "aud", "exp", "iat", "nonce", "azp", "at_hash", "auth_time",
                    "email", "email_verified", "sub", "nbf"}
logger = logging.getLogger("phishdetect.oauth")


class OAuthFailure(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def origin() -> str:
    uri = settings.GOOGLE_REDIRECT_URI
    p = urlsplit(uri)
    if (p.path != "/api/auth/google/callback" or p.query or p.fragment or p.username or p.password
            or not p.netloc or p.scheme not in ("http", "https")
            or (p.scheme == "http" and p.hostname not in ("127.0.0.1", "localhost", "::1"))
            or (settings.ENV == "production" and p.scheme != "https")):
        raise OAuthFailure("not_configured")
    return f"{p.scheme}://{p.netloc}"


def configured() -> bool:
    if not settings.GOOGLE_OAUTH_ENABLED:
        logger.warning("Google OAuth chưa được bật: GOOGLE_OAUTH_ENABLED=false")
        return False

    if not settings.GOOGLE_CLIENT_ID.strip():
        logger.error("Google OAuth thiếu GOOGLE_CLIENT_ID")
        return False

    if not settings.GOOGLE_CLIENT_SECRET.strip():
        logger.error("Google OAuth thiếu GOOGLE_CLIENT_SECRET")
        return False

    try:
        origin()
        return True

    except (ValueError, OAuthFailure) as exc:
        logger.error(
            "Google OAuth cấu hình GOOGLE_REDIRECT_URI không hợp lệ. "
            "Kiểm tra HTTPS, domain và đường dẫn callback. "
            "Loại lỗi: %s",
            type(exc).__name__,
        )
        return False


def require_configured():
    if not configured():
        raise HTTPException(503, "Google Login chưa được cấu hình.")


def check_origin(request: Request):
    # Browser JSON POSTs must originate from the configured web origin, never arbitrary Host headers.
    if request.headers.get("origin") != origin():
        raise HTTPException(403, "Yêu cầu xác thực không hợp lệ.")


def digest(value: str) -> str:
    return hmac.new(settings.JWT_SECRET_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


@lru_cache
def oauth_redis() -> Redis:
    return Redis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=3, socket_timeout=3)


async def rate_limit(request: Request, action: str):
    from app.api.deps import get_client_ip
    key = "auth:google:v1:limit:" + action + ":" + digest(get_client_ip(request) or "unknown")
    try:
        count = await oauth_redis().eval("local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],60) end; return n", 1, key)
    except RedisError:
        raise HTTPException(503, "Dịch vụ đăng nhập tạm thời không khả dụng.") from None
    if count > settings.GOOGLE_OAUTH_REQUESTS_PER_MINUTE:
        raise HTTPException(429, "Quá nhiều yêu cầu. Vui lòng thử lại sau.", headers={"Retry-After": "60"})


async def store_ticket(kind: str, browser: str, data: dict, ttl: int) -> str:
    ticket = secrets.token_urlsafe(32)
    data = {**data, "browser": digest(browser)}
    try:
        await oauth_redis().set("auth:google:v1:" + kind + ":" + digest(ticket), json.dumps(data), ex=ttl, nx=True)
    except RedisError:
        raise OAuthFailure("unavailable") from None
    return ticket


async def consume_ticket(kind: str, ticket: str, browser: str) -> dict:
    if not OPAQUE.fullmatch(ticket) or not OPAQUE.fullmatch(browser):
        raise OAuthFailure("expired")
    # Atomic compare-and-delete. A request from the wrong browser cannot burn another browser's state.
    script = """local v=redis.call('GET',KEYS[1]); if not v then return nil end;
    if cjson.decode(v).browser ~= ARGV[1] then return nil end;
    redis.call('DEL',KEYS[1]); return v"""
    try:
        value = await oauth_redis().eval(script, 1, "auth:google:v1:" + kind + ":" + digest(ticket), digest(browser))
    except RedisError:
        raise OAuthFailure("unavailable") from None
    if not value:
        raise OAuthFailure("expired")
    return json.loads(value)


def client(**kwargs):
    return AsyncOAuth2Client(settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET,
        redirect_uri=settings.GOOGLE_REDIRECT_URI, scope="openid email profile",
        code_challenge_method="S256", token_endpoint_auth_method="client_secret_post",
        timeout=10, follow_redirects=False, trust_env=False, **kwargs)


def log_identity_validation_failure(stage: str, exc: Exception, claim: str | None = None):
    if claim is None:
        exception_claim = getattr(exc, "claim", None)
        if isinstance(exception_claim, str):
            claims = exception_claim.split(",")
            if claims and all(name in SAFE_OIDC_CLAIMS for name in claims):
                claim = ",".join(claims)
        if claim is None:
            match = re.search(r"\b(iss|aud|exp|iat|nonce|azp|at_hash|auth_time|"
                              r"email_verified|email|sub|nbf)\b",
                              str(exc), flags=re.IGNORECASE)
            claim = match.group(1).lower() if match else None
    logger.warning("Google ID token validation failed: stage=%s error_type=%s claim=%s",
                   stage, type(exc).__name__, claim or "unknown")


async def start_transaction(browser: str, next_path: str, link: dict | None = None) -> str:
    if next_path not in ALLOWED_NEXT:
        raise OAuthFailure("invalid_redirect")
    verifier, nonce = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    state = await store_ticket("state", browser, {"verifier": verifier, "nonce": nonce,
        "next": next_path, "link": link}, settings.GOOGLE_OAUTH_TTL_SECONDS)
    async with client() as oauth:
        url, _ = oauth.create_authorization_url(AUTHORIZE_URL, state=state, nonce=nonce,
            code_verifier=verifier, prompt="select_account")
    return url


def verify_id_token(raw_token: str, jwks: dict, nonce: str, access_token: str) -> dict:
    try:
        decoded = jwt.decode(raw_token, KeySet.import_key_set(jwks), algorithms=["RS256"])
    except Exception as exc:
        log_identity_validation_failure("signature_or_token_decode", exc)
        raise OAuthFailure("invalid_identity") from None
    try:
        claims = CodeIDToken(decoded.claims, decoded.header, options={
            "iss": {"essential": True, "values": ["https://accounts.google.com", "accounts.google.com"]},
            "aud": {"essential": True, "value": settings.GOOGLE_CLIENT_ID},
            "email": {"essential": True},
        }, params={"nonce": nonce, "client_id": settings.GOOGLE_CLIENT_ID, "access_token": access_token})
        claims.validate(leeway=30)
    except Exception as exc:
        log_identity_validation_failure("oidc_claim_validation", exc)
        raise OAuthFailure("invalid_identity") from None
    if claims.get("email_verified") is not True:
        logger.warning("Google ID token rejected: reason=email_unverified")
        raise OAuthFailure("email_unverified")
    sub = claims.get("sub")
    if not isinstance(sub, str) or not sub or len(sub) > 255:
        logger.warning("Google ID token rejected: reason=invalid_subject")
        raise OAuthFailure("invalid_identity")
    try:
        email = str(TypeAdapter(EmailStr).validate_python(claims["email"])).strip().lower()
    except Exception as exc:
        log_identity_validation_failure("email_validation", exc, claim="email")
        raise OAuthFailure("invalid_identity") from None
    if len(email) > 255:
        logger.warning("Google ID token rejected: reason=email_too_long")
        raise OAuthFailure("invalid_identity")
    return {"sub": sub, "email": email}


async def fetch_jwks() -> dict:
    async with httpx.AsyncClient(timeout=10, follow_redirects=False, trust_env=False) as http:
        response = await http.get(JWKS_URL)
        response.raise_for_status()
        return response.json()


async def exchange_identity(code: str, transaction: dict) -> dict:
    if not code or len(code) > 4096:
        logger.warning("Google OAuth callback rejected: reason=invalid_authorization_code")
        raise OAuthFailure("invalid_identity")
    try:
        async with client() as oauth:
            tokens = await oauth.fetch_token(TOKEN_URL, code=code, code_verifier=transaction["verifier"])
        return verify_id_token(tokens["id_token"], await fetch_jwks(), transaction["nonce"], tokens.get("access_token", ""))
    except OAuthFailure:
        raise
    except Exception:
        logger.warning("Google identity exchange failed; sensitive provider details omitted.")
        raise OAuthFailure("provider_failed") from None

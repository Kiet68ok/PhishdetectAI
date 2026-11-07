"""Real main-port auth/Redis checks with fresh fixtures and expiring probe keys.

Run only inside phishdetect-app-1 configured for Mailpit. No Redis key, account,
or message is deleted. Probe writes use a unique auth namespace and preserve
all existing user/admin/session/identity/scan rows. Credentials stay in memory.
"""
import asyncio
import secrets
import sys
from pathlib import Path

import httpx
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.core.database import engine
from app.services import auth_rate_limit as limits
from tests.integration_auth_email_18000 import (
    APP, WEB_ORIGIN, check, mail_token, original_rows_unchanged, passed, snapshot,
)


async def redis_probes(suffix: str) -> None:
    client = limits.auth_redis()
    namespace = "rate_probe_" + suffix
    email = "probe-" + suffix + "@example.com"
    prefix = "auth:" + namespace + ":v1:"
    digest = limits._key(email)
    cooldown, hourly = prefix + "cooldown:" + digest, prefix + "email:" + digest
    ip_key = prefix + "register:ip:" + limits._key("192.0.2.123")
    own_keys = [cooldown, hourly, ip_key]
    try:
        await limits._email_limit(client, email, namespace, reserve=False)
        check(not await client.exists(cooldown, hourly), "PREFLIGHT_NO_EMAIL_KEYS")
        await limits._email_limit(client, email, namespace)
        try:
            await limits._email_limit(client, email, namespace)
        except HTTPException as exc:
            check(exc.status_code == 429 and 0 < int(exc.headers["Retry-After"]) <= 60,
                  "REDIS_COOLDOWN")
        else:
            raise RuntimeError("COOLDOWN_NOT_ENFORCED")
        check(int(await client.get(hourly)) == 1, "BLOCKED_ATTEMPT_SPENT_QUOTA")

        # Only synthetic probe keys are set; production auth counters are never
        # shortened or cleared. Model overlapping blockers without a long wait.
        await client.set(cooldown, "1", ex=15)
        await client.set(hourly, str(settings.AUTH_EMAILS_PER_HOUR), ex=120)
        for _ in range(2):
            try:
                await limits._email_limit(client, email, namespace, ip_wait=42)
            except HTTPException as exc:
                check(exc.status_code == 429 and 110 <= int(exc.headers["Retry-After"]) <= 120,
                      "LONGEST_RETRY_AFTER")
            else:
                raise RuntimeError("HOURLY_LIMIT_NOT_ENFORCED")
        check(int(await client.get(hourly)) == settings.AUTH_EMAILS_PER_HOUR,
              "HOURLY_RETRY_INCREASED_COUNTER")
        check(0 <= await client.ttl(cooldown) <= 15, "HOURLY_RETRY_EXTENDED_COOLDOWN")
        passed("REDIS_LONGEST_WAIT_NO_QUOTA_SPENT_OR_COOLDOWN_EXTENDED_ON_429")

        # Simulate a legacy counter missing expiry only in our own namespace.
        await client.set(hourly, str(settings.AUTH_EMAILS_PER_HOUR))
        try:
            await limits._email_limit(client, email, namespace)
        except HTTPException as exc:
            check(exc.status_code == 429 and int(exc.headers["Retry-After"]) >= 3590,
                  "MISSING_HOURLY_EXPIRY_REPAIRED")
        check(await client.ttl(hourly) > 0
              and int(await client.get(hourly)) == settings.AUTH_EMAILS_PER_HOUR,
              "EXPIRY_REPAIR_CHANGED_COUNTER")
        await client.set(ip_key, "21")
        count, ttl = await client.eval(limits._WINDOW, 1, ip_key, 60)
        check(int(count) == 22 and 0 < int(ttl) <= 60, "MISSING_IP_EXPIRY_REPAIRED")
        passed("REDIS_MISSING_EXPIRY_REPAIRED_WITHOUT_CLEARING_COUNTERS")

        concurrent_email = "race-" + suffix + "@example.com"
        race_digest = limits._key(concurrent_email)
        own_keys.extend([prefix + "cooldown:" + race_digest, prefix + "email:" + race_digest])
        results = await asyncio.gather(*[
            limits._email_limit(client, concurrent_email, namespace) for _ in range(12)
        ], return_exceptions=True)
        check(sum(item is None for item in results) == 1
              and sum(isinstance(item, HTTPException) and item.status_code == 429 for item in results) == 11,
              "CONCURRENT_EMAIL_RESERVATION")
        check(int(await client.get(prefix + "email:" + race_digest)) == 1, "CONCURRENT_HOURLY_COUNT")
        passed("REDIS_ATOMIC_CONCURRENT_EMAIL_RESERVATION")
    finally:
        # Keep probe values and let them expire; never DELETE or FLUSH Redis.
        for key in own_keys:
            if await client.ttl(key) == -1:
                await client.expire(key, 3600)


async def http_flow(suffix: str) -> None:
    email_a, email_b = ("rate-a-" + suffix + "@example.com", "rate-b-" + suffix + "@example.com")
    username_a, username_b = "rate_a_" + suffix, "rate_b_" + suffix
    password, replacement = secrets.token_urlsafe(18) + "Aa1!", secrets.token_urlsafe(18) + "Bb2!"

    def registration(email, username):
        return {"email": email, "username": username, "password": password, "confirm_password": password}

    async with httpx.AsyncClient(timeout=20, trust_env=False) as client:
        first = await client.post(APP + "/api/auth/register", json=registration(email_a, username_a))
        check(first.status_code == 201 and first.json().get("delivery_status") == "sent", "FIRST_REGISTRATION")
        conflict = await client.post(APP + "/api/auth/register", json=registration(email_b, username_a))
        check(conflict.status_code == 409, "USERNAME_CONFLICT")
        redis = limits.auth_redis()
        digest = limits._key(email_b)
        check(not await redis.exists("auth:verification:v1:email:" + digest,
                                     "auth:verification:v1:cooldown:" + digest),
              "CONFLICT_RESERVED_EMAIL_QUOTA")
        corrected = await client.post(APP + "/api/auth/register", json=registration(email_b, username_b))
        check(corrected.status_code == 201 and corrected.json().get("delivery_status") == "sent",
              "CORRECTED_FORM_STILL_BLOCKED")
        passed("HTTP_REGISTER_201_CONFLICT_409_CORRECTED_FORM_201_WITHOUT_WAIT")
        verification = await mail_token(client, email_b, "verify-email")

        duplicate = await client.post(APP + "/api/auth/register", json=registration(email_b, username_b))
        resend = await client.post(APP + "/api/auth/resend-verification", json={"email": email_b})
        for response in (duplicate, resend):
            check(response.status_code == 429 and 0 < int(response.headers.get("Retry-After", "0")) <= 60,
                  "VERIFICATION_SHARED_COOLDOWN")
        passed("HTTP_REGISTER_RESEND_429_SHARED_EMAIL_COOLDOWN_RETRY_AFTER")

        verified = await client.post(APP + "/api/auth/verify-email", json={"token": verification})
        check(verified.status_code == 200, "VERIFICATION")
        forgot = await client.post(APP + "/api/auth/forgot-password", json={"email": email_b})
        check(forgot.status_code == 202, "RECOVERY_BLOCKED_BY_VERIFICATION_LIMIT")
        repeat_forgot = await client.post(APP + "/api/auth/forgot-password", json={"email": email_b})
        check(repeat_forgot.status_code == 429
              and 0 < int(repeat_forgot.headers.get("Retry-After", "0")) <= 60, "RECOVERY_OWN_COOLDOWN")
        reset = await mail_token(client, email_b, "reset-password")
        changed = await client.post(APP + "/api/auth/reset-password", json={
            "token": reset, "new_password": replacement, "confirm_password": replacement,
        })
        check(changed.status_code == 204, "PASSWORD_RESET")
        login = await client.post(APP + "/api/auth/login", json={"email": email_b, "password": replacement})
        check(login.status_code == 200, "NEW_PASSWORD_LOGIN")
        passed("HTTP_RECOVERY_SEPARATE_202_OWN_429_MAILPIT_RESET_LOGIN")
        check((await client.get(APP + "/api/auth/google/status")).json().get("enabled") is True,
              "GOOGLE_STATUS_CHANGED")
        passed("GOOGLE_STATUS_REMAINS_ENABLED")


async def main() -> None:
    check(settings.SMTP_HOST == "mailpit" and settings.SMTP_PORT == 1025
          and settings.SMTP_SECURITY == "plain" and not settings.SMTP_USERNAME
          and not settings.SMTP_PASSWORD and settings.VERIFICATION_WEB_ORIGIN == WEB_ORIGIN,
          "MAIN_LOCAL_MAILPIT_ONLY")
    before = await snapshot()
    suffix = secrets.token_hex(8)
    try:
        await redis_probes(suffix)
        await http_flow(suffix)
    finally:
        await original_rows_unchanged(before)
        await limits.auth_redis().aclose()
        await engine.dispose()
    passed("AUTH_RATE_LIMIT_18000_INTEGRATION")
    print("GMAIL_INBOX_DELIVERY: NOT_TESTED", flush=True)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        print("AUTH_RATE_LIMIT_18000_INTEGRATION: FAIL (" + type(exc).__name__ + ")", flush=True)
        sys.exit(1)

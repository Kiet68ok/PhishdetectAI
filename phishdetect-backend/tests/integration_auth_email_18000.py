"""Main local 18000 auth/Mailpit checks using one fresh fixture account.

Run inside phishdetect-app-1 after rebuilding the app. HTTP requests pass through
the host's published 18000 port. This runner refuses real SMTP configuration,
never deletes data, and expires tokens belonging only to its new fixture.
Output contains status labels only; credentials and provider responses stay in
memory. Existing users, sessions, identities and scan records are fingerprinted
before/after without displaying their contents.
"""
import asyncio
import hashlib
import logging
import re
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import httpx
from sqlalchemy import select, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine
from app.models.email_verification import EmailVerificationToken
from app.models.enums import UserRole
from app.models.password_reset import PasswordResetToken
from app.models.user import User


APP = "http://host.docker.internal:18000"
WEB_ORIGIN = "http://127.0.0.1:18000"
MAILPIT = "http://mailpit:8025"
TABLES = ("users", "auth_sessions", "auth_identities", "scan_history")
logging.getLogger("httpx").setLevel(logging.WARNING)


def check(condition: bool, label: str) -> None:
    if not condition:
        raise RuntimeError(label)


def passed(label: str) -> None:
    print(label + ": PASS", flush=True)


async def snapshot() -> dict[str, dict[str, str]]:
    result = {}
    async with AsyncSessionLocal() as db:
        for table in TABLES:
            rows = await db.execute(text(
                "SELECT id::text, md5(row_to_json(t)::text) FROM " + table + " t"
            ))
            result[table] = dict(rows.all())
    return result


async def original_rows_unchanged(before: dict[str, dict[str, str]]) -> None:
    after = await snapshot()
    for table, rows in before.items():
        check(all(after[table].get(key) == digest for key, digest in rows.items()),
              "EXISTING_RECORDS_CHANGED")
    passed("EXISTING_USERS_ADMIN_SESSIONS_IDENTITIES_SCANS_UNCHANGED")


async def mail_token(client: httpx.AsyncClient, email: str, path: str,
                     previous: str = "") -> str:
    expression = re.compile(re.escape(WEB_ORIGIN + "/" + path + "#token=")
                            + r"([A-Za-z0-9_-]{43})(?![A-Za-z0-9_-])")
    for _ in range(60):
        response = await client.get(MAILPIT + "/api/v1/search", params={"query": "to:" + email})
        check(response.status_code == 200, "MAILPIT_SEARCH")
        for item in response.json().get("messages", []):
            message = await client.get(MAILPIT + "/api/v1/message/" + item["ID"])
            check(message.status_code == 200, "MAILPIT_MESSAGE")
            found = expression.search(message.json().get("Text", ""))
            if found and found.group(1) != previous:
                return found.group(1)
        await asyncio.sleep(0.25)
    raise RuntimeError("MAILPIT_MESSAGE_TIMEOUT")


async def expire_fixture_token(user_id: str, email: str, token: str, model) -> None:
    check(model in (EmailVerificationToken, PasswordResetToken), "TOKEN_MODEL")
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(
            User.id == UUID(user_id), User.email == email,
            User.role == UserRole.user, User.username.startswith("mail18000_"),
        ).with_for_update())
        check(user is not None, "FIXTURE_OWNERSHIP")
        row = await db.scalar(select(model).where(
            model.user_id == user.id,
            model.token_hash == hashlib.sha256(token.encode("ascii")).hexdigest(),
            model.used_at.is_(None), model.revoked_at.is_(None),
        ).with_for_update())
        check(row is not None, "FIXTURE_TOKEN_OWNERSHIP")
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        await db.commit()


async def cooldown() -> None:
    # Respect live Redis limits; never clear or shorten production/user keys.
    print("WAITING_FOR_LOCAL_AUTH_COOLDOWN", flush=True)
    await asyncio.sleep(settings.VERIFICATION_COOLDOWN_SECONDS + 1)


async def google_configuration_check(client: httpx.AsyncClient) -> None:
    response = await client.get(APP + "/api/auth/google/status")
    check(response.status_code == 200, "GOOGLE_STATUS")
    if not response.json().get("enabled"):
        print("GOOGLE_START: NOT_CONFIGURED", flush=True)
        return
    response = await client.post(APP + "/api/auth/google/start", json={"next": "/"},
                                 headers={"Origin": WEB_ORIGIN})
    check(response.status_code == 200, "GOOGLE_START")
    authorization = urlsplit(response.json().get("authorization_url", ""))
    query = parse_qs(authorization.query)
    check(authorization.scheme == "https" and authorization.hostname == "accounts.google.com",
          "GOOGLE_AUTHORIZATION_HOST")
    check(query.get("redirect_uri") == [WEB_ORIGIN + "/api/auth/google/callback"],
          "GOOGLE_CALLBACK_ORIGIN")
    check(query.get("code_challenge_method") == ["S256"] and bool(query.get("state"))
          and "HttpOnly" in response.headers.get("set-cookie", ""), "GOOGLE_PKCE_COOKIE")
    passed("GOOGLE_STATUS_START_PKCE_CALLBACK_CONFIGURATION")
    print("GOOGLE_REAL_ACCOUNT_CALLBACK: NOT_TESTED", flush=True)


async def flow() -> None:
    suffix = secrets.token_hex(8)
    email = "mail18000-" + suffix + "@example.com"
    unknown_email = "missing18000-" + suffix + "@example.com"
    old_password, new_password = "FixtureOldPassword1!", "FixtureNewPassword2!"
    async with httpx.AsyncClient(timeout=20, follow_redirects=False, trust_env=False) as client:
        check((await client.get(APP + "/health")).status_code == 200, "MAIN_PORT_HEALTH")
        registered = await client.post(APP + "/api/auth/register", json={
            "email": email, "username": "mail18000_" + suffix,
            "password": old_password, "confirm_password": old_password,
        })
        check(registered.status_code == 201, "REGISTRATION")
        data = registered.json()
        user_id = data["id"]
        check(data["status"] == "pending" and data["role"] == "user"
              and data["delivery_status"] == "sent", "REGISTRATION_PENDING_SMTP")
        first_verification = await mail_token(client, email, "verify-email")
        passed("REGISTRATION_PENDING_SMTP_ACCEPTANCE_MAILPIT_CAPTURE")
        pending_login = await client.post(APP + "/api/auth/login", json={
            "email": email, "password": old_password,
        })
        check(pending_login.status_code == 403, "PENDING_LOGIN_BLOCK")
        await expire_fixture_token(user_id, email, first_verification, EmailVerificationToken)
        expired = await client.post(APP + "/api/auth/verify-email", json={"token": first_verification})
        check(expired.status_code == 410, "EXPIRED_VERIFICATION_REJECTED")
        passed("PENDING_LOGIN_BLOCK_AND_EXPIRED_VERIFICATION_REJECTION")

        await cooldown()
        resend = await client.post(APP + "/api/auth/resend-verification", json={"email": email})
        unknown = await client.post(APP + "/api/auth/resend-verification", json={"email": unknown_email})
        check(resend.status_code == unknown.status_code == 202
              and resend.json() == unknown.json(), "RESEND_UNIFORM_RESPONSE")
        limited = await client.post(APP + "/api/auth/resend-verification", json={"email": email})
        check(limited.status_code == 429 and int(limited.headers.get("retry-after", "0")) > 0,
              "RESEND_COOLDOWN")
        verification = await mail_token(client, email, "verify-email", first_verification)
        verified = await client.post(APP + "/api/auth/verify-email", json={"token": verification})
        reused = await client.post(APP + "/api/auth/verify-email", json={"token": verification})
        check(verified.status_code == 200 and reused.status_code == 409, "VERIFICATION_SINGLE_USE")
        passed("RESEND_MAILPIT_PRIVACY_COOLDOWN_VERIFY_SINGLE_USE")

        login = await client.post(APP + "/api/auth/login", json={"email": email, "password": old_password})
        check(login.status_code == 200, "VERIFIED_PASSWORD_LOGIN")
        credentials = login.json()
        old_headers = {"Authorization": "Bearer " + credentials["access_token"]}
        old_profile = await client.get(APP + "/api/auth/me", headers=old_headers)
        check(old_profile.status_code == 200 and old_profile.json()["id"] == user_id,
              "INITIAL_PROFILE")
        passed("VERIFIED_EMAIL_PASSWORD_LOGIN")

        forgot = await client.post(APP + "/api/auth/forgot-password", json={"email": email})
        unknown = await client.post(APP + "/api/auth/forgot-password", json={"email": unknown_email})
        check(forgot.status_code == unknown.status_code == 202 and forgot.json() == unknown.json(),
              "FORGOT_UNIFORM_RESPONSE")
        limited = await client.post(APP + "/api/auth/forgot-password", json={"email": email})
        check(limited.status_code == 429 and int(limited.headers.get("retry-after", "0")) > 0,
              "FORGOT_COOLDOWN")
        first_reset = await mail_token(client, email, "reset-password")
        await expire_fixture_token(user_id, email, first_reset, PasswordResetToken)
        expired = await client.post(APP + "/api/auth/reset-password", json={
            "token": first_reset, "new_password": new_password, "confirm_password": new_password,
        })
        check(expired.status_code == 400, "EXPIRED_RESET_REJECTED")
        still_valid = await client.get(APP + "/api/auth/me", headers=old_headers)
        check(still_valid.status_code == 200, "EXPIRED_RESET_PRESERVES_SESSION")
        passed("FORGOT_MAILPIT_PRIVACY_COOLDOWN_EXPIRED_RESET_REJECTION")

        await cooldown()
        forgot = await client.post(APP + "/api/auth/forgot-password", json={"email": email})
        check(forgot.status_code == 202, "FRESH_RESET_REQUEST")
        reset_token = await mail_token(client, email, "reset-password", first_reset)
        payload = {"token": reset_token, "new_password": new_password, "confirm_password": new_password}
        reset = await client.post(APP + "/api/auth/reset-password", json=payload)
        reused = await client.post(APP + "/api/auth/reset-password", json=payload)
        check(reset.status_code == 204 and reused.status_code == 400, "RESET_SINGLE_USE")
        old_login = await client.post(APP + "/api/auth/login", json={"email": email, "password": old_password})
        new_login = await client.post(APP + "/api/auth/login", json={"email": email, "password": new_password})
        old_access = await client.get(APP + "/api/auth/me", headers=old_headers)
        old_refresh = await client.post(APP + "/api/auth/refresh", json={"refresh_token": credentials["refresh_token"]})
        check(old_login.status_code == old_access.status_code == old_refresh.status_code == 401
              and new_login.status_code == 200, "PASSWORD_AND_SESSION_REVOCATION")
        new_profile = await client.get(APP + "/api/auth/me", headers={
            "Authorization": "Bearer " + new_login.json()["access_token"],
        })
        check(new_profile.status_code == 200 and new_profile.json()["id"] == user_id
              and new_profile.json()["role"] == "user", "USER_ID_ROLE_PRESERVED")
        passed("RESET_SINGLE_USE_NEW_LOGIN_OLD_PASSWORD_ACCESS_REFRESH_REVOKED")
        passed("FIXTURE_USER_ID_AND_ROLE_PRESERVED")
        await google_configuration_check(client)


async def main() -> None:
    check(settings.SMTP_HOST == "mailpit" and settings.SMTP_PORT == 1025
          and settings.SMTP_SECURITY == "plain" and not settings.SMTP_USERNAME
          and not settings.SMTP_PASSWORD and settings.VERIFICATION_WEB_ORIGIN == WEB_ORIGIN,
          "MAIN_LOCAL_MAILPIT_GUARD")
    before = await snapshot()
    try:
        await flow()
    finally:
        await original_rows_unchanged(before)
        await engine.dispose()
    passed("MAIN_18000_AUTH_EMAIL_INTEGRATION")
    print("GMAIL_INBOX_DELIVERY: NOT_TESTED", flush=True)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        # Exception values/tracebacks may contain HTTP bodies, SQL parameters or
        # tokens. Report only an allowlisted constant and the exception class.
        print("MAIN_18000_AUTH_EMAIL_INTEGRATION: FAIL (" + type(exc).__name__ + ")", flush=True)
        sys.exit(1)

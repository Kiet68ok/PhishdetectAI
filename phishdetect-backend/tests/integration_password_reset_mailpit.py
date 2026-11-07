"""Real local 18000 recovery flow using an isolated, randomly named fixture.

The script intentionally prints only PASS/FAIL status. It never emits the
temporary email address, password, reset token, refresh token or mail content.
It creates a new active fixture account and does not touch any existing user.
"""
import asyncio
import re
import secrets

import httpx


APP = "http://127.0.0.1:8000"
MAILPIT = "http://mailpit:8025"
TOKEN_RE = r"[A-Za-z0-9_-]{43}"


async def wait_for_link(client: httpx.AsyncClient, email: str, path: str) -> str:
    for _ in range(40):
        response = await client.get(f"{MAILPIT}/api/v1/search", params={"query": f"to:{email}"})
        response.raise_for_status()
        for item in response.json().get("messages", []):
            message = await client.get(f"{MAILPIT}/api/v1/message/{item['ID']}")
            message.raise_for_status()
            match = re.search(rf"http://127\.0\.0\.1:18000/{path}#token=({TOKEN_RE})", str(message.json().get("Text", "")))
            if match:
                return match.group(1)
        await asyncio.sleep(0.25)
    raise RuntimeError("Expected Mailpit recovery message was not captured")


async def main():
    suffix = secrets.token_hex(8)
    # Use a syntactically accepted reserved example domain. SMTP still targets
    # only the local Mailpit service; no message leaves this Docker network.
    email = f"password-reset-{suffix}@example.com"
    username = f"reset_{suffix}"
    old_password = "FixtureOldPassword1!"
    new_password = "FixtureNewPassword2!"
    async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
        registered = await client.post(f"{APP}/api/auth/register", json={
            "email": email, "username": username,
            "password": old_password, "confirm_password": old_password,
        })
        if registered.status_code != 201:
            raise RuntimeError("Fixture registration failed")
        verification_token = await wait_for_link(client, email, "verify-email")
        verified = await client.post(f"{APP}/api/auth/verify-email", json={"token": verification_token})
        if verified.status_code != 200:
            raise RuntimeError("Fixture verification failed")
        old_login = await client.post(f"{APP}/api/auth/login", json={"email": email, "password": old_password})
        if old_login.status_code != 200:
            raise RuntimeError("Fixture login failed")
        old_refresh = str(old_login.json().get("refresh_token", ""))
        if not old_refresh:
            raise RuntimeError("Fixture session was not issued")

        accepted = await client.post(f"{APP}/api/auth/forgot-password", json={"email": email})
        unknown = await client.post(f"{APP}/api/auth/forgot-password", json={"email": f"unknown-{suffix}@example.com"})
        if accepted.status_code != 202 or unknown.status_code != 202 or accepted.json() != unknown.json():
            raise RuntimeError("Forgot-password response is not enumeration-safe")
        reset_token = await wait_for_link(client, email, "reset-password")
        reset = await client.post(f"{APP}/api/auth/reset-password", json={
            "token": reset_token, "new_password": new_password, "confirm_password": new_password,
        })
        if reset.status_code != 204:
            raise RuntimeError("Password reset failed")
        reused = await client.post(f"{APP}/api/auth/reset-password", json={
            "token": reset_token, "new_password": new_password, "confirm_password": new_password,
        })
        if reused.status_code != 400:
            raise RuntimeError("Reset token reuse was accepted")
        old_login_after = await client.post(f"{APP}/api/auth/login", json={"email": email, "password": old_password})
        new_login = await client.post(f"{APP}/api/auth/login", json={"email": email, "password": new_password})
        old_refresh_after = await client.post(f"{APP}/api/auth/refresh", json={"refresh_token": old_refresh})
        if old_login_after.status_code != 401 or new_login.status_code != 200 or old_refresh_after.status_code != 401:
            raise RuntimeError("Credential/session regression after reset")
    print("PASSWORD_RESET_MAILPIT_E2E: PASS")


if __name__ == "__main__":
    asyncio.run(main())

"""Run the isolated local test stack with fixed test connection overrides.

python -B auth_test_local.py setup    # initialize TEST schema, then Alembic
python -B auth_test_local.py serve    # API + built frontend on 127.0.0.1:18010
python -B auth_test_local.py test     # integration tests with TEST PostgreSQL/Redis/Mailpit
"""
import asyncio
import os
import secrets
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
DEFAULT_TEST_DATABASE_URL = "postgresql+asyncpg://auth_test:auth-test-local-only@127.0.0.1:15432/phishdetect_auth_test"
DEFAULT_TEST_REDIS_URL = "redis://127.0.0.1:16379/0"
DEFAULT_TEST_SMTP_PORT = 11025


def _test_endpoints() -> tuple[str, str, str, int, str]:
    """Return only explicitly local, disposable test endpoints.

    The optional overrides let a one-off integration run use its own Docker
    volume and ports without touching the long-lived auth-test stack.
    """
    database_url = os.getenv("AUTH_TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL)
    redis_url = os.getenv("AUTH_TEST_REDIS_URL", DEFAULT_TEST_REDIS_URL)
    smtp_host = os.getenv("AUTH_TEST_SMTP_HOST", "127.0.0.1")
    smtp_port = int(os.getenv("AUTH_TEST_SMTP_PORT", str(DEFAULT_TEST_SMTP_PORT)))
    mailpit_http = os.getenv("AUTH_TEST_MAILPIT_HTTP", "http://127.0.0.1:18025")

    db = urlparse(database_url.replace("postgresql+asyncpg://", "postgresql://", 1))
    redis = urlparse(redis_url)
    mailpit = urlparse(mailpit_http)
    loopback_hosts = {"127.0.0.1", "localhost", "::1"}
    if (
        db.hostname not in loopback_hosts
        or db.path != "/phishdetect_auth_test"
        or redis.hostname not in loopback_hosts
        or smtp_host not in loopback_hosts
        or mailpit.scheme != "http"
        or mailpit.hostname not in loopback_hosts
        or not (1 <= smtp_port <= 65535)
    ):
        raise RuntimeError("Refusing non-local or non-test auth integration endpoints")
    return database_url, redis_url, smtp_host, smtp_port, mailpit_http


def configure():
    # Windows registry/file associations can label .js as text/plain in a new venv.
    # ES modules require JavaScript MIME; keep this local runner independent of the registry.
    import mimetypes

    mimetypes.add_type("text/javascript", ".js")
    mimetypes.add_type("text/css", ".css")
    from dotenv import dotenv_values

    google_keys = {"GOOGLE_OAUTH_ENABLED", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI"}
    database_url, redis_url, smtp_host, smtp_port, _ = _test_endpoints()
    google_file = ROOT / ".env.google-test"
    google = dotenv_values(google_file) if google_file.is_file() else {}
    if set(google) - google_keys:
        raise RuntimeError("The isolated Google config accepts Google OAuth keys only")
    os.environ.update(
        GOOGLE_OAUTH_ENABLED="false",
        GOOGLE_CLIENT_ID="",
        GOOGLE_CLIENT_SECRET="",
        GOOGLE_REDIRECT_URI="http://127.0.0.1:18010/api/auth/google/callback",
    )
    os.environ.update({key: value for key, value in google.items() if value is not None})
    # These are deliberately public test-only values, never account credentials.
    os.environ.update(
        ENV="auth-test",
        DATABASE_URL=database_url,
        REDIS_URL=redis_url,
        JWT_SECRET_KEY=secrets.token_urlsafe(32),
        JWT_ALGORITHM="HS256",
        ACCESS_TOKEN_EXPIRE_HOURS="24",
        ADMIN_EMAIL="",
        ADMIN_PASSWORD="",
        C3_BASE_URL="",
        C3_API_KEY="",
        TRUST_PROXY_HEADERS="false",
        SMTP_HOST=smtp_host,
        SMTP_PORT=str(smtp_port),
        SMTP_SECURITY="plain",
        SMTP_USERNAME="",
        SMTP_PASSWORD="",
        SMTP_FROM="PhishDetect AI <no-reply@phishdetect.test>",
        SMTP_TIMEOUT_SECONDS="3",
        VERIFICATION_WEB_ORIGIN="http://127.0.0.1:18010",
        VERIFICATION_TOKEN_TTL_SECONDS="86400",
        VERIFICATION_COOLDOWN_SECONDS="60",
        AUTH_REQUESTS_PER_MINUTE="20",
        AUTH_EMAILS_PER_HOUR="5",
        CORS_ORIGINS="http://127.0.0.1:18010",
        FRONTEND_DIST=str(ROOT.parent / "phishdetect-frontend" / "dist"),
    )


def assert_isolated():
    from app.core.config import settings

    database_url, redis_url, smtp_host, smtp_port, _ = _test_endpoints()

    if (
        settings.ENV != "auth-test"
        or settings.async_database_url != database_url
        or settings.REDIS_URL != redis_url
        or settings.SMTP_HOST != smtp_host
        or settings.SMTP_PORT != smtp_port
        or settings.C3_BASE_URL
        or settings.ADMIN_EMAIL
        or settings.ADMIN_PASSWORD
        or settings.GOOGLE_REDIRECT_URI != "http://127.0.0.1:18010/api/auth/google/callback"
    ):
        raise RuntimeError("Refusing to run outside the isolated auth-test configuration")


async def prepare_schema():
    assert_isolated()
    from app.core.database import engine, init_db

    await init_db()  # Fixed TEST DSN above; no seed admin, scheduler, or scan requests.
    await engine.dispose()


def create_app():
    assert_isolated()
    from app.core.database import engine
    from app.main import app
    from sqlalchemy import text

    @asynccontextmanager
    async def test_lifespan(_):
        async with engine.connect() as conn:
            await conn.execute(text("SELECT token_hash FROM email_verification_tokens LIMIT 0"))
            await conn.execute(text("SELECT token_hash FROM password_reset_tokens LIMIT 0"))
            await conn.execute(text("SELECT email_verified_via FROM users LIMIT 0"))
            await conn.execute(text("SELECT provider_subject FROM auth_identities LIMIT 0"))
        yield
        await engine.dispose()

    # The production routers/middleware, without schema writes, seed admin, or feed scheduler.
    app.router.lifespan_context = test_lifespan
    return app


def main():
    configure()
    os.chdir(ROOT)
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "setup":
        asyncio.run(prepare_schema())
        from alembic import command as migrations
        from alembic.config import Config

        migrations.upgrade(Config(str(ROOT / "alembic.ini")), "head")
        print("Isolated auth TEST schema is ready.")
    elif command == "serve":
        import uvicorn

        uvicorn.run(create_app(), host="127.0.0.1", port=18010)
    elif command in {"test", "test-google", "test-reset"}:
        import unittest

        suite = unittest.defaultTestLoader.discover(
            str(ROOT / "tests"),
            pattern=(
                "integration_google_auth.py" if command == "test-google"
                else "integration_password_reset.py" if command == "test-reset"
                else "integration_email_verification.py"
            ),
        )
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        raise SystemExit(not result.wasSuccessful())
    else:
        raise SystemExit("Usage: python -B auth_test_local.py setup|serve|test|test-google|test-reset")


if __name__ == "__main__":
    main()

from functools import lru_cache
from typing import Literal
from pydantic import Field
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://phishdetect:phishdetect@localhost:5432/phishdetect"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Auth
    JWT_SECRET_KEY: str = "dev-secret-change-me"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_HOURS: int = 24

    GOOGLE_OAUTH_ENABLED: bool = False
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""
    GOOGLE_OAUTH_TTL_SECONDS: int = Field(default=600, ge=60, le=900)
    GOOGLE_OAUTH_REQUESTS_PER_MINUTE: int = Field(default=20, ge=1, le=100)

    # Email ownership verification. No simulated sender or activation bypass.
    VERIFICATION_WEB_ORIGIN: str = ""
    VERIFICATION_TOKEN_TTL_SECONDS: int = Field(default=86400, ge=60, le=172800)
    VERIFICATION_COOLDOWN_SECONDS: int = Field(default=60, ge=1, le=3600)
    # Password-reset credentials deliberately have a much shorter lifetime than
    # account-verification links. Delivery uses the same configured web origin
    # and SMTP transport as verification mail.
    RESET_PASSWORD_TOKEN_TTL_SECONDS: int = Field(default=900, ge=60, le=3600)
    AUTH_REQUESTS_PER_MINUTE: int = Field(default=20, ge=1, le=1000)
    AUTH_EMAILS_PER_HOUR: int = Field(default=5, ge=1, le=100)
    SMTP_HOST: str = ""
    SMTP_PORT: int = Field(default=587, ge=1, le=65535)
    SMTP_SECURITY: Literal["plain", "starttls", "ssl"] = "starttls"
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMTP_TIMEOUT_SECONDS: float = Field(default=10, ge=1, le=30)

    # Business rules (SRS 1.2 Business Rules)
    RATE_LIMIT_PER_MINUTE: int = 60          # BR-02
    URL_CACHE_TTL_SECONDS: int = 86400       # BR-03 (24h)

    # Server-to-server C3-Phish integration. Empty URL fails explicitly.
    EMAIL_PROVIDER: Literal["c3"] = "c3"
    URL_PROVIDER: Literal["c3_url"] = "c3_url"
    C3_BASE_URL: str = ""
    C3_API_KEY: str = ""
    C3_MODEL: Literal["c3-ft", "c3"] = "c3-ft"
    C3_MODEL_REVISION: str = Field(default="unversioned", max_length=30, pattern=r"^[A-Za-z0-9._-]+$")
    C3_TIMEOUT_SECONDS: float = Field(default=60, ge=1, le=90)
    C3_RESEARCH_TIMEOUT_SECONDS: float = Field(default=600, ge=1, le=600)
    C3_MAX_EML_BYTES: int = Field(default=5 * 1024 * 1024, ge=1, le=5 * 1024 * 1024)

    # Threat feeds (SRS SI-3)
    OPENPHISH_FEED_URL: str = "https://openphish.com/feed.txt"
    PHISHTANK_FEED_URL: str = "https://data.phishtank.com/data/online-valid.json"
    PHISHTANK_API_KEY: str = ""
    # Feed PhishTank rất lớn (hàng chục nghìn URL, file JSON nặng): gói server free 512 MB RAM
    # có thể bị tràn bộ nhớ khi tải. Bản online tắt đi, chỉ dùng OpenPhish.
    PHISHTANK_ENABLED: bool = True

    # Bản online: nếu đặt cả 2 biến này, lúc khởi động server tự tạo tài khoản admin (nếu chưa có).
    ADMIN_EMAIL: str = ""
    ADMIN_PASSWORD: str = ""

    # Thư mục chứa bản build React (npm run build). Có giá trị thì backend phục vụ luôn giao diện
    # web ở cùng địa chỉ → chỉ cần deploy 1 service. Chạy local thì để trống (dùng Vite 5173).
    FRONTEND_DIST: str = ""

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    # Add chrome-extension://<installed-id> to CORS_ORIGINS for direct clients.

    # Chỉ bật khi backend chạy sau reverse proxy thật (nginx...) có ghi X-Forwarded-For.
    # Chạy local thì để False, nếu không client có thể giả IP để né rate limit.
    TRUST_PROXY_HEADERS: bool = False

    # development: chạy local | demo: bản online cho thầy/nhóm xem | production: thật
    # All environments use real email verification; no demo activation bypass.
    ENV: str = "development"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def async_database_url(self) -> str:
        """Đổi link database về dạng thư viện asyncpg hiểu được.

        Neon/Render đưa link dạng "postgresql://...?sslmode=require&channel_binding=require".
        SQLAlchemy async cần tiền tố "postgresql+asyncpg://", và asyncpg dùng "ssl=require"
        thay cho "sslmode=require" (không hiểu channel_binding) → chuyển đổi ở đây để người
        dùng chỉ việc dán nguyên link từ Neon vào biến DATABASE_URL.
        """
        url = self.DATABASE_URL.strip()
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                url = "postgresql+asyncpg://" + url[len(prefix):]

        parts = urlsplit(url)
        params = []
        for key, value in parse_qsl(parts.query):
            if key == "sslmode":
                params.append(("ssl", value))
            elif key != "channel_binding":
                params.append((key, value))
        return urlunsplit(parts._replace(query=urlencode(params)))


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

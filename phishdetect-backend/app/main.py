import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select, text, or_
from sqlalchemy.exc import OperationalError, InterfaceError, TimeoutError as DatabaseTimeout
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, auth, feedback, history, scan, research, published_results, google_auth
from app.core.config import settings
from app.core.logging import protect_access_logs
from app.core.database import AsyncSessionLocal, init_db
from app.core.security import hash_password, validate_password_strength
from app.models.enums import UserRole, UserStatus
from app.models.user import User
from app.services.threat_feed_service import sync_due_feeds
from app.services.cache_service import get_redis

logging.basicConfig(level=logging.INFO)
protect_access_logs()
# HTTP client INFO messages contain full upstream URLs, including feed keys.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("phishdetect")

scheduler = AsyncIOScheduler()


async def _scheduled_feed_sync() -> None:
    async with AsyncSessionLocal() as db:
        await sync_due_feeds(db)


async def _ensure_admin_account() -> None:
    """Bản online không có terminal để chạy `init_db.py --seed-admin`, nên khi có biến
    ADMIN_EMAIL + ADMIN_PASSWORD thì tự tạo admin lúc khởi động (chỉ tạo nếu chưa tồn tại)."""
    if not (settings.ADMIN_EMAIL and settings.ADMIN_PASSWORD):
        return
    if not validate_password_strength(settings.ADMIN_PASSWORD):
        logger.error(settings.ADMIN_PASSWORD +" is too weak (8+ chars, uppercase, number, special char); admin not created.")
        return
    async with AsyncSessionLocal() as db:
        existing = await db.execute(select(User).where(or_(
            func.lower(User.email) == settings.ADMIN_EMAIL.strip().lower(),
            func.lower(User.username) == "admin"
        ))) 
        if existing.scalar_one_or_none() is not None:
            return
        db.add(User(
            email=settings.ADMIN_EMAIL.strip(),
            username="admin",
            password_hash=hash_password(settings.ADMIN_PASSWORD),
            role=UserRole.admin,
            status=UserStatus.active,
            email_verified_at=datetime.now(timezone.utc),
        ))
        await db.commit()
        logger.info("Created admin account %s", settings.ADMIN_EMAIL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing database schema...")
    await init_db()
    await _ensure_admin_account()

    # UC34/UC35: lightweight due check each minute, download every 12h,
    # retry after 1h. Persisted times also prevent downloads on every restart.
    scheduler.add_job(
        _scheduled_feed_sync, "interval", minutes=1, id="threat_feed_sync",
        next_run_time=datetime.now(timezone.utc), replace_existing=True,
    )
    scheduler.start()
    logger.info("Startup complete.")

    yield

    scheduler.shutdown()


app = FastAPI(
    title="PhishDetect AI API",
    description="Backend for the PIT490 capstone: phishing detection over URLs and emails.",
    version="0.1.0",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    # Do not echo passwords/email bodies or exception objects in 422 responses.
    # A JSON string may contain a lone surrogate that cannot be UTF-8 encoded;
    # render error metadata safely instead of turning invalid input into 500.
    def safe(value):
        return value.encode("utf-8", errors="backslashreplace").decode("utf-8") if isinstance(value, str) else value

    details = [{"loc": [safe(part) for part in error["loc"]],
                "msg": safe(error["msg"]), "type": safe(error["type"])}
               for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": details})


async def database_unavailable(request, exc):
    logger.warning("Database operation unavailable (%s)", type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "Database is temporarily unavailable. Please retry shortly."})


for database_error in (OperationalError, InterfaceError, DatabaseTimeout, ConnectionError):
    app.add_exception_handler(database_error, database_unavailable)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(google_auth.router)
app.include_router(scan.router)
app.include_router(history.router)
app.include_router(feedback.router)
app.include_router(admin.router)
app.include_router(research.router)
app.include_router(published_results.router)


@app.get("/health")
async def health_check():
    try:
        async with AsyncSessionLocal() as db:
            await db.execute(text("SELECT 1"))
        await get_redis().ping()
    except Exception:
        raise HTTPException(503, "Database or cache is unavailable")
    return {"status": "ok"}


# ---- Giao diện web (chỉ dùng khi deploy) ------------------------------------
# Khi FRONTEND_DIST trỏ tới bản build React, backend phục vụ luôn giao diện ở cùng địa chỉ
# (giống app.use(express.static("dist")) trong Express). Đặt SAU các router API để
# /api/... và /health luôn được xử lý trước.
_frontend_dist = Path(settings.FRONTEND_DIST).resolve() if settings.FRONTEND_DIST else None

if _frontend_dist and (_frontend_dist / "index.html").is_file():
    app.mount("/assets", StaticFiles(directory=_frontend_dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_frontend(full_path: str):
        # Đường dẫn API không tồn tại thì trả 404 JSON, không trả trang web.
        if full_path.startswith("api/"):
            raise HTTPException(404, "Not Found")
        # File tĩnh ở gốc (favicon...). resolve() + kiểm tra thư mục cha để chặn "../" đọc file ngoài dist.
        candidate = (_frontend_dist / full_path).resolve()
        if full_path and candidate.is_file() and _frontend_dist in candidate.parents:
            return FileResponse(candidate)
        # Mọi đường dẫn khác (/login, /admin, /scan/123...) đều trả index.html để React Router xử lý.
        return FileResponse(_frontend_dist / "index.html")

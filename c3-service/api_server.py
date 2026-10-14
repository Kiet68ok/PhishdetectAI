"""SE wrapper: unchanged teacher email routes and an explicit URL-channel API.

Run from c3-service: python -m uvicorn api_server:app --host 127.0.0.1 --port 8001
The model is loaded once in lifespan. The original teacher startup callback is
deliberately not registered, preventing a duplicate model/encoder allocation.
"""
from __future__ import annotations

import asyncio
import importlib
import logging
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field, StrictStr

from predictor_service import InvalidURLError, PredictorService


logger = logging.getLogger("c3_service")


def _seconds(name: str, default: str) -> float:
    value = float(os.environ.get(name, default))
    if not math.isfinite(value) or not 0 < value <= 600:
        raise ValueError(f"{name} must be greater than 0 and at most 600 seconds.")
    return value


def _teacher_module():
    sys.dont_write_bytecode = True
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    if os.environ.get("C3_QUICK") == "1":
        raise RuntimeError("C3_QUICK=1 is incompatible with the supplied trained URL feature schema.")
    vendor = Path(os.environ.get("C3_VENDOR_DIR", Path(__file__).resolve().parent / "vendor")).resolve()
    if not (vendor / "webapp" / "engine.py").is_file():
        raise RuntimeError("C3 vendor source is missing. Import the supplied archive before starting the service.")
    sys.path.insert(0, str(vendor))
    return importlib.import_module("webapp.app")


class URLRequest(BaseModel):
    url: StrictStr = Field(min_length=1, max_length=4096)


class URLRunner:
    """One active URL inference, with bounded waiting and accurate timeout handling.

Python cannot stop a running model thread. A timed-out request retains its slot
until its worker finishes, so retries cannot create an unbounded work queue.
"""
    def __init__(self, predictor, *, queue_timeout=2.0, inference_timeout=60.0):
        self.predictor = predictor
        self.queue_timeout, self.inference_timeout = queue_timeout, inference_timeout
        self.gate = asyncio.Semaphore(1)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="c3-url")

    async def predict(self, url):
        try:
            await asyncio.wait_for(self.gate.acquire(), self.queue_timeout)
        except asyncio.TimeoutError as exc:
            raise HTTPException(503, "URL model is busy. Retry shortly.", headers={"Retry-After": "2"}) from exc
        loop = asyncio.get_running_loop()
        try:
            future = self.executor.submit(self.predictor.predict_url, url)
        except BaseException:
            self.gate.release()
            raise

        def completed(_):
            if not loop.is_closed():
                loop.call_soon_threadsafe(self.gate.release)

        future.add_done_callback(completed)
        wrapped = asyncio.wrap_future(future)
        # Retrieve late worker exceptions after a timeout/client disconnect.
        wrapped.add_done_callback(lambda done: done.exception() if not done.cancelled() else None)
        try:
            return await asyncio.wait_for(asyncio.shield(wrapped), self.inference_timeout)
        except asyncio.TimeoutError as exc:
            raise HTTPException(504, "URL analysis exceeded the time limit. The worker is finishing; retry shortly.") from exc
        except InvalidURLError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            # Do not log submitted URLs, email contents or upstream credentials.
            logger.error("URL inference failed (%s)", type(exc).__name__)
            raise HTTPException(500, "URL analysis failed. Check the model runtime and try again.") from exc

    def close(self):
        self.executor.shutdown(wait=False, cancel_futures=True)


def create_app(*, teacher_loader=None, predictor_factory=PredictorService) -> FastAPI:
    loader = teacher_loader or _teacher_module
    revision = os.environ.get("C3_MODEL_REVISION", "seed0-v2")

    @asynccontextmanager
    async def lifespan(app):
        threshold = float(os.environ.get("C3_URL_THRESHOLD", "0.5"))
        if not math.isfinite(threshold) or not 0 < threshold < 1:
            raise ValueError("C3_URL_THRESHOLD must be greater than 0 and less than 1.")
        queue_timeout = _seconds("C3_URL_QUEUE_TIMEOUT", "2")
        inference_timeout = _seconds("C3_URL_TIMEOUT_SECONDS", "60")
        started = time.perf_counter()
        teacher = loader()
        engine = await asyncio.to_thread(teacher.Engine)
        teacher.ENGINE = engine
        teacher.app.state.load_seconds = time.perf_counter() - started
        app.state.teacher = teacher
        app.state.engine = engine
        app.state.load_seconds = teacher.app.state.load_seconds
        runner = None
        try:
            predictor = predictor_factory(engine, threshold=threshold, model_revision=revision)
            app.state.predictor = predictor
            runner = URLRunner(
                predictor, queue_timeout=queue_timeout, inference_timeout=inference_timeout,
            )
            app.state.runner = runner
            # Copy only request routes. include_router(teacher.app.router) would
            # register teacher's startup handler and load both models twice.
            if not getattr(app.state, "teacher_routes_added", False):
                existing = {route.path for route in app.routes}
                app.router.routes.extend(
                    route for route in teacher.app.routes
                    if isinstance(route, APIRoute) and route.path not in existing
                )
                app.state.teacher_routes_added = True
                app.openapi_schema = None
            yield
        finally:
            if runner is not None:
                runner.close()
            teacher.ENGINE = None
            app.state.engine = None
            app.state.predictor = None
            app.state.runner = None

    app = FastAPI(title="PhishDetect C3 inference service", version="1.0", lifespan=lifespan)
    app.state.engine = None
    app.state.predictor = None
    origins = [origin.strip() for origin in os.environ.get(
        "C3_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",") if origin.strip()]
    if "*" in origins:
        raise ValueError("C3_ALLOWED_ORIGINS must list exact web or chrome-extension origins, not '*'.")
    app.add_middleware(
        CORSMiddleware, allow_origins=origins, allow_credentials=False,
        allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-API-Key"],
    )

    @app.middleware("http")
    async def preserve_model_state(request: Request, call_next):
        if request.url.path.rstrip("/") in {"/api/recalibrate", "/api/reset"}:
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=403, content={
                "detail": "Model threshold changes are disabled in the PhishDetect integration. Original ATTT artifacts are preserved.",
            })
        return await call_next(request)

    def authorize(request: Request):
        teacher = getattr(request.app.state, "teacher", None)
        if teacher is None or request.app.state.predictor is None:
            raise HTTPException(503, "C3 models are not ready.")
        teacher.auth(x_api_key=request.headers.get("X-API-Key"))

    @app.get("/api/health")
    def health():
        return {
            "status": "ok" if app.state.engine is not None else "loading",
            "load_seconds": getattr(app.state, "load_seconds", None),
            "model_revision": revision,
            "email_engine": "ATTT webapp.engine.Engine",
            "url_engine": "ATTT C3 URL channel / XGBoost",
            "threshold_mutations_enabled": False,
        }

    @app.get("/api/v1/url-info")
    def url_info(request: Request):
        authorize(request)
        return request.app.state.predictor.info()

    @app.post("/api/v1/scan")
    async def scan(payload: URLRequest, request: Request):
        authorize(request)
        return await request.app.state.runner.predict(payload.url)

    return app


app = create_app()

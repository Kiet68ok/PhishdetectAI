"""HTTP/lifespan tests with an injected teacher module; never load real weights."""
import asyncio
import os
from pathlib import Path
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx
from fastapi import FastAPI, HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api_server import URLRunner, create_app
from predictor_service import InvalidURLError


class FakePredictor:
    def __init__(self, engine, *, threshold, model_revision):
        self.engine, self.threshold, self.revision = engine, threshold, model_revision

    def info(self):
        return {"status": "ready", "provider": "c3_url", "threshold": self.threshold, "model_revision": self.revision}

    def predict_url(self, url):
        if url == "invalid":
            raise InvalidURLError("Invalid test URL.")
        return {"url": url, "is_phishing": False, "risk_score": 0.1, "details": self.info()}


class APITests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.environment = patch.dict(os.environ, {
            "C3_ALLOWED_ORIGINS": "http://localhost:5173,chrome-extension://abcdefghijklmnopabcdefghijklmnop",
            "C3_URL_THRESHOLD": "0.5", "C3_MODEL_REVISION": "test-seed0",
        })
        self.environment.start()
        self.teacher = SimpleNamespace(app=FastAPI(), ENGINE=None)
        self.loads = 0
        self.original_startups = 0

        def factory():
            self.loads += 1
            return object()

        def auth(x_api_key=None):
            if x_api_key != "test-key":
                raise HTTPException(401, "Missing or incorrect X-API-Key")

        self.teacher.Engine, self.teacher.auth = factory, auth

        async def original_startup():
            self.original_startups += 1

        self.teacher.app.router.on_startup.append(original_startup)

        @self.teacher.app.get("/api/info")
        def teacher_info():
            return {"teacher_engine_initialized": self.teacher.ENGINE is not None}

        @self.teacher.app.post("/api/predict")
        def teacher_predict():
            return {"unchanged_teacher_route": True}

        @self.teacher.app.post("/api/recalibrate")
        def teacher_recalibrate():
            raise AssertionError("Threshold mutation must not be reached")

        self.app = create_app(teacher_loader=lambda: self.teacher, predictor_factory=FakePredictor)
        self.lifespan = self.app.router.lifespan_context(self.app)
        await self.lifespan.__aenter__()
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://test")

    async def asyncTearDown(self):
        await self.client.aclose()
        await self.lifespan.__aexit__(None, None, None)
        self.environment.stop()

    async def test_loads_teacher_engine_once_and_keeps_routes(self):
        self.assertEqual(self.loads, 1)
        self.assertEqual(self.original_startups, 0)
        self.assertIs(self.teacher.ENGINE, self.app.state.predictor.engine)
        health = (await self.client.get("/api/health")).json()
        self.assertEqual(health["status"], "ok")
        self.assertFalse(health["threshold_mutations_enabled"])
        self.assertTrue((await self.client.get("/api/info")).json()["teacher_engine_initialized"])
        self.assertTrue((await self.client.post("/api/predict")).json()["unchanged_teacher_route"])
        schema = (await self.client.get("/openapi.json")).json()
        self.assertIn("/api/predict", schema["paths"])
        self.assertIn("/api/v1/scan", schema["paths"])

    async def test_url_endpoints_share_teacher_api_key_policy(self):
        response = await self.client.post("/api/v1/scan", json={"url": "https://example.com"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual((await self.client.get("/api/v1/url-info")).status_code, 401)
        response = await self.client.post("/api/v1/scan", json={"url": "https://example.com"}, headers={"X-API-Key": "test-key"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["is_phishing"])
        info = await self.client.get("/api/v1/url-info", headers={"X-API-Key": "test-key"})
        self.assertEqual(info.json()["provider"], "c3_url")

    async def test_returns_clear_validation_error(self):
        for value in [42, None, "", "invalid"]:
            response = await self.client.post("/api/v1/scan", json={"url": value}, headers={"X-API-Key": "test-key"})
            self.assertEqual(response.status_code, 422)

    async def test_cors_allows_named_web_and_extension_only(self):
        for origin in ["http://localhost:5173", "chrome-extension://abcdefghijklmnopabcdefghijklmnop"]:
            response = await self.client.options("/api/v1/scan", headers={
                "Origin": origin, "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type,X-API-Key",
            })
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["access-control-allow-origin"], origin)
        response = await self.client.options("/api/v1/scan", headers={
            "Origin": "https://other.example", "Access-Control-Request-Method": "POST",
        })
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("access-control-allow-origin", response.headers)

    async def test_threshold_mutations_are_blocked(self):
        for route in ["/api/recalibrate", "/api/reset", "/api/reset/"]:
            response = await self.client.post(route)
            self.assertEqual(response.status_code, 403)


class TimeoutTests(unittest.IsolatedAsyncioTestCase):
    async def test_timeout_retains_worker_slot_and_limits_queue(self):
        entered, finish = threading.Event(), threading.Event()

        def prediction(url):
            entered.set()
            finish.wait(2)
            return {"url": url}

        runner = URLRunner(SimpleNamespace(predict_url=prediction), queue_timeout=0.02, inference_timeout=0.03)
        try:
            with self.assertRaises(HTTPException) as timeout:
                await runner.predict("https://example.com")
            self.assertEqual(timeout.exception.status_code, 504)
            self.assertTrue(entered.is_set())
            with self.assertRaises(HTTPException) as busy:
                await runner.predict("https://example.com")
            self.assertEqual(busy.exception.status_code, 503)
            finish.set()
            # Await the worker's completion callback, without another model call.
            await asyncio.wait_for(runner.gate.acquire(), 1)
            runner.gate.release()
            result = await runner.predict("https://example.com/after")
            self.assertEqual(result["url"], "https://example.com/after")
        finally:
            finish.set()
            runner.close()


class StartupTests(unittest.IsolatedAsyncioTestCase):
    async def test_failed_adapter_startup_clears_published_engine(self):
        teacher = SimpleNamespace(app=FastAPI(), Engine=lambda: object(), ENGINE=None)

        def broken_adapter(*args, **kwargs):
            raise RuntimeError("Feature dependency unavailable")

        app = create_app(teacher_loader=lambda: teacher, predictor_factory=broken_adapter)
        with self.assertRaisesRegex(RuntimeError, "Feature dependency unavailable"):
            async with app.router.lifespan_context(app):
                self.fail("Startup must fail instead of serving a partial model")
        self.assertIsNone(teacher.ENGINE)
        self.assertIsNone(app.state.engine)
        self.assertIsNone(app.state.predictor)


if __name__ == "__main__":
    unittest.main()

"""HTTP gateway for the supplied URLNet Portable package.

Only this gateway listens on the Docker network.  The model runs in a single
long-lived worker because the supplier's audit hook intentionally forbids
network access in the model process.  No URL destination is ever requested.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


ARTIFACTS_DIR = Path(os.environ.get("URLNET_ARTIFACTS_DIR", "/opt/urlnet/artifacts-ro")).resolve()
MODEL_NAME = os.environ.get("URLNET_MODEL", "E240")
REQUEST_TIMEOUT_SECONDS = float(os.environ.get("URLNET_TIMEOUT_SECONDS", "60"))
MODEL_REVISION = "portable-v2"


def _read_manifest(root: Path) -> dict:
    try:
        manifest = json.loads((root / "model_manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("URLNet artifact manifest is unavailable") from exc
    if MODEL_NAME not in manifest.get("models", {}):
        raise RuntimeError("Configured URLNet model is not supplied")
    return manifest


def _verify_assets(root: Path, manifest: dict) -> None:
    for relative, expected in manifest.get("files", {}).items():
        path = (root / relative).resolve()
        if root not in path.parents or not path.is_file():
            raise RuntimeError("A required URLNet artifact is missing")
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        if digest != expected:
            raise RuntimeError("A URLNet artifact failed integrity verification")


def _fingerprint(manifest: dict) -> str:
    material = {
        "provider": "urlnet",
        "revision": MODEL_REVISION,
        "model": MODEL_NAME,
        "threshold": manifest["models"][MODEL_NAME]["threshold"],
        "assets": manifest["files"],
        "preprocessing": manifest.get("source_scope"),
    }
    encoded = json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class PredictionRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


class WorkerClient:
    def __init__(self, assets: Path):
        self.assets = assets
        self.process: subprocess.Popen[str] | None = None
        self.lock = asyncio.Lock()

    async def start(self) -> None:
        self.process = subprocess.Popen(
            [sys.executable, "/app/worker.py"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            env={**os.environ, "URLNET_ASSETS_DIR": str(self.assets), "URLNET_MODEL": MODEL_NAME},
        )
        response = await asyncio.wait_for(self._readline(), timeout=REQUEST_TIMEOUT_SECONDS)
        if response.get("status") != "ready" or response.get("model") != MODEL_NAME:
            await self.close()
            raise RuntimeError("URLNet worker did not become ready")

    async def _readline(self) -> dict:
        if self.process is None or self.process.stdout is None:
            raise RuntimeError("URLNet worker is unavailable")
        line = await asyncio.to_thread(self.process.stdout.readline)
        if not line:
            raise RuntimeError("URLNet worker stopped unexpectedly")
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise RuntimeError("URLNet worker returned invalid output") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("URLNet worker returned invalid output")
        return payload

    async def predict(self, url: str) -> dict:
        async with self.lock:
            if self.process is None or self.process.poll() is not None or self.process.stdin is None:
                raise RuntimeError("URLNet worker is unavailable")
            request_id = uuid.uuid4().hex
            try:
                self.process.stdin.write(json.dumps({"id": request_id, "url": url}, separators=(",", ":")) + "\n")
                self.process.stdin.flush()
                response = await asyncio.wait_for(self._readline(), timeout=REQUEST_TIMEOUT_SECONDS)
            except (BrokenPipeError, OSError, asyncio.TimeoutError, RuntimeError):
                await self.close()
                raise RuntimeError("URLNet inference did not complete") from None
            if response.get("id") != request_id or response.get("ok") is not True:
                raise RuntimeError("URLNet inference did not complete")
            return response

    async def close(self) -> None:
        process, self.process = self.process, None
        if process is None:
            return
        if process.poll() is None:
            process.terminate()
            try:
                await asyncio.wait_for(asyncio.to_thread(process.wait), timeout=5)
            except asyncio.TimeoutError:
                process.kill()
        for stream in (process.stdin, process.stdout):
            if stream is not None:
                stream.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    manifest = _read_manifest(ARTIFACTS_DIR)
    _verify_assets(ARTIFACTS_DIR, manifest)
    # The original runner creates cache/tmp relative to its source root.  Use a
    # disposable copy so the supplied local artifacts remain read-only.
    runtime_dir = Path(tempfile.mkdtemp(prefix="urlnet-runtime-"))
    try:
        shutil.copytree(ARTIFACTS_DIR, runtime_dir, dirs_exist_ok=True)
        worker = WorkerClient(runtime_dir)
        await worker.start()
        app.state.manifest = manifest
        app.state.fingerprint = _fingerprint(manifest)
        app.state.worker = worker
        yield
    finally:
        worker = getattr(app.state, "worker", None)
        if worker is not None:
            await worker.close()
        shutil.rmtree(runtime_dir, ignore_errors=True)


app = FastAPI(title="PhishDetect URLNet", version=MODEL_REVISION, lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    worker = getattr(app.state, "worker", None)
    if worker is None or worker.process is None or worker.process.poll() is not None:
        raise HTTPException(503, "URLNet is unavailable")
    return {"status": "ready", "provider": "urlnet", "model": MODEL_NAME}


@app.get("/api/info")
async def info() -> dict:
    return {
        "status": "ready",
        "provider": "urlnet",
        "model": MODEL_NAME,
        "model_revision": MODEL_REVISION,
        "threshold": float(app.state.manifest["models"][MODEL_NAME]["threshold"]),
        "score_type": "logit1_minus_logit0_not_probability",
        "inference_fingerprint": app.state.fingerprint,
        "fetches_url": False,
    }


@app.post("/api/predict")
async def predict(payload: PredictionRequest) -> dict:
    started = time.perf_counter()
    try:
        result = await app.state.worker.predict(payload.url)
    except RuntimeError:
        raise HTTPException(503, "URLNet could not complete the inference") from None
    return {
        "status": "ready",
        "provider": "urlnet",
        "model": result["model"],
        "model_revision": MODEL_REVISION,
        "inference_fingerprint": app.state.fingerprint,
        "input_url": result["input_url"],
        "flagged": result["flagged"],
        "raw_margin": result["raw_margin"],
        "threshold": result["threshold"],
        "sigmoid_score": result["sigmoid_score"],
        "sigmoid_threshold": result["sigmoid_threshold"],
        "score_type": result["score_type"],
        "limits": result["limits"],
        "scheme": result["scheme"],
        "processing_time_ms": max(1, round((time.perf_counter() - started) * 1000)),
        "fetches_url": False,
    }

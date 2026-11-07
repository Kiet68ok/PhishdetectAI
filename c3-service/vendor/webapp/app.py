"""Web app kiểm chứng C3-Phish (FastAPI).

Chạy:  uvicorn webapp.app:app --host 0.0.0.0 --port 8000      (từ thư mục C3Phish_experiment_v2)

Endpoint
  GET  /                      giao diện web
  GET  /api/health            trạng thái
  GET  /api/info              mô hình, ngưỡng conformal, tau của cascade, phiên bản
  POST /api/predict           JSON {subject, body, sender, model, explain} hoặc {raw, model, explain}
  POST /api/predict-eml       tải lên tệp .eml (multipart)
  POST /api/evaluate          tải lên CSV có cột subject, body (hoặc text), label (tùy chọn) -> chỉ số + dự đoán
  GET  /api/reproduce?task=   tái lập Bảng IV / VI của bài từ dự đoán từng email đã công bố
  POST /api/recalibrate       tải lên CSV email HỢP LỆ của tổ chức -> ngưỡng conformal mới (không huấn luyện lại)
  POST /api/reset             bỏ ngưỡng hiệu chỉnh lại
Không lưu email người dùng gửi lên; mọi xử lý trong bộ nhớ.
"""
from __future__ import annotations

import io
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sklearn.metrics import matthews_corrcoef

from webapp.engine import A_MAIN, A_STRICT, Engine
from webapp.reproduce import reproduce

MAX_EML = int(os.environ.get("C3_MAX_EML_BYTES", 5 * 2 ** 20))
MAX_CSV = int(os.environ.get("C3_MAX_CSV_BYTES", 30 * 2 ** 20))
MAX_ROWS = int(os.environ.get("C3_MAX_ROWS", 20000))
API_KEY = os.environ.get("C3_API_KEY")          # đặt để bắt buộc header X-API-Key
STATIC = Path(__file__).parent / "static"

app = FastAPI(title="C3-Phish verification app", version="2.0")
ENGINE: Engine | None = None


@app.on_event("startup")
def _load():
    global ENGINE
    t = time.time()
    ENGINE = Engine()
    app.state.load_seconds = time.time() - t


def auth(x_api_key: str | None = Header(default=None)):
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(401, "Thiếu hoặc sai X-API-Key")


def _model(key: str) -> str:
    if key not in ENGINE.models:
        raise HTTPException(400, f"model phải là một trong {list(ENGINE.models)}")
    return key


class EmailIn(BaseModel):
    subject: str = ""
    body: str = ""
    sender: str = ""
    raw: str | None = Field(None, description="Email thô RFC 822 (ưu tiên nếu có)")
    model: str = "c3-ft"
    explain: bool = True


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok" if ENGINE else "loading", "load_seconds": getattr(app.state, "load_seconds", None)}


@app.get("/api/info", dependencies=[Depends(auth)])
def info():
    import sklearn
    import torch
    import transformers
    import xgboost
    return {"models": ENGINE.info(), "alpha_main": A_MAIN, "alpha_strict": A_STRICT,
            "versions": {"scikit-learn": sklearn.__version__, "xgboost": xgboost.__version__,
                         "torch": torch.__version__, "transformers": transformers.__version__},
            "policy": "Cờ ở α=1% do cascade (τ đã chứng nhận bằng Learn-then-Test); cách ly ở α=0,1% luôn do mô "
                      "hình đầy đủ. Đảm bảo FPR ≤ α chỉ đúng khi thư đến hoán đổi được với tập hiệu chỉnh."}


@app.post("/api/predict", dependencies=[Depends(auth)])
async def predict(e: EmailIn):
    key = _model(e.model)
    if e.raw:
        if len(e.raw.encode()) > MAX_EML:
            raise HTTPException(413, "Email quá lớn")
        try:
            rec = ENGINE.record_from_raw(e.raw.encode())
        except ValueError as ex:
            raise HTTPException(400, str(ex))
    else:
        if not (e.subject or e.body):
            raise HTTPException(400, "Cần subject/body hoặc raw")
        rec = ENGINE.record_from_fields(e.subject, e.body, e.sender)
    out, meta = await run_in_threadpool(ENGINE.predict, [rec], key, e.explain)
    return {"result": out[0], "meta": meta, "parsed": {"subject": rec["subject"][:200]}}


@app.post("/api/predict-eml", dependencies=[Depends(auth)])
async def predict_eml(file: UploadFile = File(...), model: str = Form("c3-ft"), explain: bool = Form(True)):
    key = _model(model)
    raw = await file.read(MAX_EML + 1)
    if len(raw) > MAX_EML:
        raise HTTPException(413, "Email quá lớn")
    try:
        rec = ENGINE.record_from_raw(raw)
    except ValueError as ex:
        raise HTTPException(400, str(ex))
    out, meta = await run_in_threadpool(ENGINE.predict, [rec], key, explain)
    return {"result": out[0], "meta": meta, "parsed": {"subject": rec["subject"][:200]}}


async def _read_csv(file: UploadFile) -> pd.DataFrame:
    raw = await file.read(MAX_CSV + 1)
    if len(raw) > MAX_CSV:
        raise HTTPException(413, "CSV quá lớn")
    try:
        df = pd.read_csv(io.BytesIO(raw))
    except Exception as ex:
        raise HTTPException(400, f"Không đọc được CSV: {ex}")
    df.columns = [c.strip().lower() for c in df.columns]
    if "body" not in df and "text" in df:
        df["body"] = df["text"]
    if "body" not in df:
        raise HTTPException(400, "CSV cần cột 'body' (hoặc 'text'); tùy chọn 'subject', 'sender', 'label'")
    if len(df) > MAX_ROWS:
        raise HTTPException(413, f"Tối đa {MAX_ROWS} dòng")
    return df.fillna("")


def _records(df):
    return [ENGINE.record_from_fields(str(r.get("subject", "")), str(r.get("body", "")), str(r.get("sender", "")), i)
            for i, r in enumerate(df.to_dict("records"))]


def _chunked_predict(recs, key, bs=256):
    res, n2, ms = [], 0, 0.0
    for s in range(0, len(recs), bs):
        out, meta = ENGINE.predict(recs[s:s + bs], key, False)
        res += out
        n2 += meta["n_stage2"]
        ms += meta["ms_total"]
    return res, {"n": len(recs), "n_stage2": n2, "ms_total": ms, "ms_per_email": ms / max(1, len(recs))}


@app.post("/api/evaluate", dependencies=[Depends(auth)])
async def evaluate(file: UploadFile = File(...), model: str = Form("c3-ft")):
    key = _model(model)
    df = await _read_csv(file)
    out, meta = await run_in_threadpool(_chunked_predict, _records(df), key)
    pred = pd.DataFrame(out)
    resp = {"meta": meta, "zone_counts": pred.label.value_counts().to_dict()}
    if "label" in df:
        y = pd.to_numeric(df["label"], errors="coerce")
        ok = y.isin([0, 1]).values
        y = y[ok].astype(int).values
        m = {}
        for name, col in (("alpha=1%", "flag_alpha_1pct"), ("alpha=0.1%", "flag_alpha_0.1pct")):
            yh = pred[col].values[ok].astype(int)
            m[name] = {"recall": float(yh[y == 1].mean()) if (y == 1).any() else None,
                       "fpr": float(yh[y == 0].mean()) if (y == 0).any() else None,
                       "fp": int(((yh == 1) & (y == 0)).sum()), "fn": int(((yh == 0) & (y == 1)).sum()),
                       "mcc": float(matthews_corrcoef(y, yh)) if len(np.unique(y)) > 1 else None}
        resp["metrics"] = m
        resp["n_labeled"] = int(ok.sum())
        resp["n_pos"], resp["n_neg"] = int((y == 1).sum()), int((y == 0).sum())
    keep = ["label", "score", "p_stage1", "p_stage2", "flag_alpha_1pct", "flag_alpha_0.1pct", "decided_by"]
    resp["predictions_csv"] = pred[keep].rename(columns={"label": "zone"}).to_csv(index=False)
    return JSONResponse(resp)


@app.get("/api/reproduce", dependencies=[Depends(auth)])
def api_reproduce(task: str = "main"):
    if task not in ("main", "verified"):
        raise HTTPException(400, "task = main | verified")
    return reproduce(task)


@app.post("/api/recalibrate", dependencies=[Depends(auth)])
async def recalibrate(file: UploadFile = File(...), model: str = Form("c3-ft")):
    key = _model(model)
    df = await _read_csv(file)
    if "label" in df:
        df = df[pd.to_numeric(df["label"], errors="coerce") == 0]
    if len(df) < 99:
        raise HTTPException(400, "Cần ít nhất 99 email hợp lệ (α=1%); ≥ 999 cho α=0,1%")
    return await run_in_threadpool(ENGINE.recalibrate, _records(df), key)


@app.post("/api/reset", dependencies=[Depends(auth)])
def reset(model: str = Form("c3-ft")):
    ENGINE.reset(_model(model))
    return {"ok": True, "thresholds": ENGINE.thresholds(model)}

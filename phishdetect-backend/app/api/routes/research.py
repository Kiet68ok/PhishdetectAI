"""Model diagnostics and batch evaluation for authenticated admins.

Recalibrate/reset change global upstream state and stay in the dedicated
experiment app. No training or threshold edits happen here.
"""
import csv
import io
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import ValidationError

from app.api.deps import require_admin
from app.api.rate_limit import enforce_scan_rate_limit
from app.core.config import settings
from app.services.c3_service import request_c3
from app.schemas.c3_research import Evaluation, ModelInfo, Reproduction, normalize_batch_evaluation

router = APIRouter(prefix="/api/admin/c3", tags=["C3 research"], dependencies=[Depends(require_admin)])
MAX_CSV_BYTES = 30 * 1024 * 1024
MAX_CSV_ROWS = 20000


def validate_csv(content: bytes) -> int:
    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")), strict=True)
        columns = reader.fieldnames or []
        if len(columns) != len(set(columns)) or not {"body", "text"}.intersection(columns):
            raise ValueError("CSV needs a body or text column and unique column names.")
        count = 0
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("CSV rows must have the same columns as the header.")
            count += 1
            if count > MAX_CSV_ROWS:
                raise ValueError("CSV exceeds 20,000 emails. Split the dataset into smaller files.")
        if not count:
            raise ValueError("CSV must contain at least one email row.")
        return count
    except UnicodeDecodeError:
        raise HTTPException(422, "Save the CSV as UTF-8 before uploading.") from None
    except (csv.Error, ValueError) as exc:
        raise HTTPException(422, str(exc)) from None


@router.get("/info")
async def model_info():
    data = await request_c3("GET", "/api/info", timeout=10)
    try:
        ModelInfo.model_validate(data)
    except ValidationError:
        raise HTTPException(502, "C3-Phish returned incomplete model information.") from None
    if not isinstance(data.get("models"), dict) or not all(isinstance(data["models"].get(k), dict) for k in ("c3-ft", "c3")):
        raise HTTPException(502, "C3-Phish returned incomplete model information.")
    return data


@router.post("/evaluate", dependencies=[Depends(enforce_scan_rate_limit)])
async def evaluate(file: UploadFile = File(...), model: Literal["c3-ft", "c3"] = Form("c3-ft")):
    try:
        content = await file.read(MAX_CSV_BYTES + 1)
    finally:
        await file.close()
    if len(content) > MAX_CSV_BYTES:
        raise HTTPException(413, "CSV exceeds the 30 MB limit.")
    n = validate_csv(content)
    data = await request_c3("POST", "/api/evaluate", timeout=settings.C3_RESEARCH_TIMEOUT_SECONDS,
                            data={"model": model}, files={"file": ("evaluation.csv", content, "text/csv")})
    try:
        data = normalize_batch_evaluation(data)
        validated = Evaluation.model_validate(data)
    except (ValidationError, ValueError):
        raise HTTPException(502, "C3-Phish returned an incomplete evaluation.") from None
    if validated.meta.n != n or validated.meta.n_stage2 > n or sum(validated.zone_counts.values()) != n:
        raise HTTPException(502, "C3-Phish returned an incomplete evaluation.")
    return data


@router.get("/reproduce", dependencies=[Depends(enforce_scan_rate_limit)])
async def reproduce(task: Literal["main", "verified"] = "main"):
    data = await request_c3("GET", "/api/reproduce", params={"task": task}, timeout=settings.C3_RESEARCH_TIMEOUT_SECONDS)
    try:
        validated = Reproduction.model_validate(data)
    except ValidationError:
        raise HTTPException(502, "C3-Phish returned incomplete reproduction data.") from None
    if validated.task != task or not validated.rows or not validated.files:
        raise HTTPException(502, "C3-Phish did not return reproduction data. Check that results/raw is installed.")
    return data

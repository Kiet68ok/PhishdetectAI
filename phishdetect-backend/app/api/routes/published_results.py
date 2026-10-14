"""Read-only, allowlisted research artifacts supplied by the ATTT team.

These are saved experiment results, never live predictions or local benchmarks.
Files are byte-for-byte copies; manifest hashes protect against unnoticed edits.
"""
import csv
import hashlib
import io
import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from app.api.deps import require_admin

router = APIRouter(prefix="/api/admin/c3", tags=["Published research"], dependencies=[Depends(require_admin)])
ASSET_ROOT = Path(__file__).resolve().parents[2] / "research_assets"
ASSET_IDS = frozenset({"main", "verified", "latency", "deployment", "report", "roc", "validity", "cascade"})


def _manifest() -> dict:
    # Verify the same current files that are about to be served. Caching this
    # check indefinitely let replaced/deleted files bypass integrity handling.
    try:
        manifest = json.loads((ASSET_ROOT / "manifest.json").read_text(encoding="utf-8"))
        for key in ASSET_IDS:
            entry = manifest["files"][key]
            path = ASSET_ROOT / entry["filename"]
            if path.parent != ASSET_ROOT or not path.is_file():
                raise ValueError("Invalid asset")
            if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
                raise ValueError("Research asset checksum mismatch")
        return manifest
    except (OSError, ValueError, KeyError, TypeError):
        raise HTTPException(503, "The supplied research assets are unavailable or failed integrity verification.") from None


def _read_table(asset_id: str, manifest: dict) -> dict:
    entry = manifest["files"][asset_id]
    text = (ASSET_ROOT / entry["filename"]).read_text(encoding="utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    columns = [name if name else "model" for name in rows[0]]
    return {"columns": columns, "rows": [dict(zip(columns, row)) for row in rows[1:]], "source": entry["filename"]}


@router.get("/published-results")
async def published_results():
    manifest = _manifest()
    deployment = json.loads((ASSET_ROOT / manifest["files"]["deployment"]["filename"]).read_text(encoding="utf-8"))
    return {
        "provenance": manifest["provenance"],
        "rerun_on_this_machine": False,
        "scope": "Email classification experiments. These metrics do not evaluate the standalone URL channel.",
        "tables": {key: _read_table(key, manifest) for key in ("main", "verified", "latency")},
        "deployment": deployment,
        "files": {key: {**entry, "download_url": f"/api/admin/c3/published-files/{key}"} for key, entry in manifest["files"].items()},
    }


@router.get("/published-files/{asset_id}")
async def published_file(asset_id: str):
    if asset_id not in ASSET_IDS:
        raise HTTPException(404, "Research asset not found")
    entry = _manifest()["files"][asset_id]
    media = "image/png" if entry["filename"].endswith(".png") else "text/csv" if entry["filename"].endswith(".csv") else "application/json" if asset_id == "deployment" else "text/markdown"
    return FileResponse(ASSET_ROOT / entry["filename"], media_type=media, filename=entry["filename"], headers={"X-Content-Type-Options": "nosniff"})

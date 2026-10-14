"""Saved research is served unchanged, independently of the model server."""
import hashlib
import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from fastapi import FastAPI, HTTPException

from app.api.deps import get_current_user
from app.api.routes import published_results as research
from app.models.enums import UserRole


class PublishedAssetTests(unittest.IsolatedAsyncioTestCase):
    async def test_original_assets_have_verified_hashes_and_exact_source_metrics(self):
        result = await research.published_results()
        self.assertFalse(result["rerun_on_this_machine"])
        self.assertEqual(result["deployment"]["n"], 9618)
        self.assertEqual(result["deployment"]["full_records"]["alpha=1%"]["recall"], 0.9920940604094871)
        row = next(r for r in result["tables"]["main"]["rows"] if r["model"] == "C3-FT-Casc")
        self.assertEqual(row["recall"], "0.9929 ± 0.0010")
        self.assertNotIn("C3-FT-Casc", [r["model"] for r in result["tables"]["verified"]["rows"]])
        for entry in result["files"].values():
            raw = (research.ASSET_ROOT / entry["filename"]).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), entry["sha256"])

    async def test_unlisted_paths_cannot_be_downloaded(self):
        for name in ("../../.env", "manifest", "seed0_models.joblib", "roc.png", "unknown"):
            with self.assertRaises(HTTPException) as ctx:
                await research.published_file(name)
            self.assertEqual(ctx.exception.status_code, 404)

    async def test_missing_assets_fail_closed_without_inventing_results(self):
        with TemporaryDirectory() as folder, patch.object(research, "ASSET_ROOT", Path(folder)):
            with self.assertRaises(HTTPException) as ctx:
                await research.published_results()
            self.assertEqual(ctx.exception.status_code, 503)

    async def test_changed_or_removed_assets_fail_after_a_successful_request(self):
        source = research.ASSET_ROOT
        for remove in (False, True):
            with self.subTest(remove=remove), TemporaryDirectory() as folder:
                target = Path(folder)
                shutil.copytree(source, target, dirs_exist_ok=True)
                with patch.object(research, "ASSET_ROOT", target):
                    await research.published_results()
                    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
                    asset = target / manifest["files"]["main"]["filename"]
                    if remove:
                        asset.unlink()
                    else:
                        asset.write_bytes(asset.read_bytes() + b"\n")
                    for call in (research.published_results, lambda: research.published_file("main")):
                        with self.assertRaises(HTTPException) as ctx:
                            await call()
                        self.assertEqual(ctx.exception.status_code, 503)

    async def test_results_and_downloads_require_admin(self):
        app = FastAPI(); app.include_router(research.router)
        class User:
            role = UserRole.user
        async def regular_user(): return User()
        app.dependency_overrides[get_current_user] = regular_user
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            for path in ("published-results", "published-files/roc"):
                self.assertEqual((await client.get(f"/api/admin/c3/{path}")).status_code, 403)
            User.role = UserRole.admin
            self.assertEqual((await client.get("/api/admin/c3/published-results")).status_code, 200)
            image = await client.get("/api/admin/c3/published-files/roc")
            self.assertEqual(image.status_code, 200)
            self.assertEqual(image.headers["content-type"], "image/png")
            self.assertTrue(image.content.startswith(b"\x89PNG"))

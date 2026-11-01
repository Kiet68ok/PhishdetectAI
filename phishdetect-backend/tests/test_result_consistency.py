"""Regressions for mismatching saved scores and cached result summaries."""
import copy
import json
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from pydantic import ValidationError

from app.core.config import settings
from app.schemas.auth import RegisterRequest
from app.services import cache_service, c3_service, url_model_service
from app.services.result_service import stored_score
from app.services.url_model_service import public_analysis
from test_c3_integration import prediction


def url_prediction():
    return {"url": "https://example.com/precision", "is_phishing": False, "risk_score": .4999999994,
        "details": {"provider": "c3_url", "score_kind": "url_channel_score", "scope": "url_channel",
            "calibrated": False, "fetches_url": False, "threshold": .5, "model": "C3 URL channel / XGBoost",
            "model_revision": "seed0-v2", "inference_fingerprint": "a" * 64, "note": "URL channel", "features": {"url_length": 29.0},
            "top_factors": [{"feature": "url_length", "shap_value": -.1}], "base_value": .2,
            "explanation_units": "log_odds"}}


def cache_payload():
    prediction = url_prediction()
    analysis = public_analysis(prediction)
    return {"label": "safe", "confidence": prediction["risk_score"], "risk_level": "low",
        "model_version": "c3-url:seed0-v2", "analysis": analysis,
        "explanation": {"explainer_type": "url_xgboost_treeshap", "analysis": {**analysis, "features": prediction["details"]["features"]},
            "top_factors": prediction["details"]["top_factors"], "base_value": prediction["details"]["base_value"]}}


class StoredScoreTests(unittest.TestCase):
    def test_username_controls_are_rejected_before_database_insert(self):
        for username in ["name\x00", "line\nbreak", "tab\tname", "name\x7f"]:
            with self.subTest(username=username), self.assertRaises(ValidationError):
                RegisterRequest(email="test@example.com", username=username,
                    password="Testing123!", confirm_password="Testing123!")

    def test_reopened_boundary_score_preserves_original_precision(self):
        scan = SimpleNamespace(model_version="c3-url:seed0-v2", confidence_score=Decimal("0.500000"))
        original = public_analysis(url_prediction())
        self.assertEqual(stored_score(scan, original), .4999999994)
        self.assertLess(stored_score(scan, original), original["threshold"])

    def test_email_stage_one_score_is_not_replaced_by_stage_two(self):
        scan = SimpleNamespace(model_version="c3:c3-ft:seed0-v2", confidence_score=Decimal("0.730000"))
        analysis = {"provider": "c3", "score": .730000021, "p_stage2": .99}
        self.assertEqual(stored_score(scan, analysis), analysis["score"])

    def test_missing_mismatching_or_corrupt_snapshots_fall_back(self):
        scan = SimpleNamespace(model_version="c3-url:seed0-v2", confidence_score=Decimal("0.123456"))
        for analysis in [None, [], {}, {"provider": "c3", "score": .9},
                *[{"provider": "c3_url", "risk_score": score} for score in [True, "0.9", float("nan"), float("inf"), 2, -1]]]:
            with self.subTest(analysis=analysis):
                self.assertEqual(stored_score(scan, analysis), .123456)


class CacheSnapshotTests(unittest.IsolatedAsyncioTestCase):
    async def read(self, payload, *, identity=None, error=None):
        client = AsyncMock()
        client.get.return_value = json.dumps(payload)
        current = identity or {"status": "ready", "provider": "c3_url", "model_revision": "seed0-v2", "threshold": .5, "inference_fingerprint": "a" * 64}
        with patch.object(cache_service, "get_redis", return_value=client), patch.object(settings, "URL_PROVIDER", "c3_url"), patch.object(settings, "C3_MODEL_REVISION", "seed0-v2"), patch.object(url_model_service, "request_c3", AsyncMock(return_value=current, side_effect=error)):
            return await cache_service.get_cached_url_result(url_prediction()["url"])

    async def test_threshold_artifact_revision_changes_and_failed_identity_bypass_cache(self):
        current = {"status": "ready", "provider": "c3_url", "model_revision": "seed0-v2", "threshold": .5, "inference_fingerprint": "a" * 64}
        for change in [{"threshold": .6}, {"inference_fingerprint": "b" * 64},
                       {"model_revision": "new"}, {"inference_fingerprint": None}]:
            self.assertIsNone(await self.read(cache_payload(), identity={**current, **change}))
        self.assertIsNone(await self.read(cache_payload(), error=HTTPException(503, "offline")))

    async def test_legacy_unidentified_predictions_are_never_cached(self):
        payload = cache_payload()
        payload["explanation"]["analysis"].pop("inference_fingerprint")
        self.assertIsNone(await self.read(payload))
        client = AsyncMock()
        with patch.object(cache_service, "get_redis", return_value=client):
            await cache_service.set_cached_url_result(url_prediction()["url"], payload)
        client.set.assert_not_awaited()

    async def test_summary_is_rebuilt_from_validated_decision(self):
        payload = cache_payload()
        payload["analysis"] = {"url": url_prediction()["url"], "risk_score": .99, "threshold": .1}
        result = await self.read(payload)
        self.assertEqual(result["analysis"], public_analysis(url_prediction()))
        self.assertNotIn("features", result["analysis"])
        self.assertEqual(result["analysis"]["risk_score"], result["confidence"])

    async def test_cache_rejects_wrong_model_revision_verdict_and_risk(self):
        for field, value in [("risk_level", "critical"), ("label", "suspicious"), ("label", "phishing"), ("model_version", "c3-url:other")]:
            payload = cache_payload(); payload[field] = value
            self.assertIsNone(await self.read(payload))
        payload = cache_payload()
        payload["model_version"] = "c3-url:other"
        payload["explanation"]["analysis"]["model_revision"] = "other"
        self.assertIsNone(await self.read(payload))
        for field, value in [("risk_score", .9), ("is_phishing", True)]:
            payload = cache_payload(); payload["explanation"]["analysis"][field] = value
            self.assertIsNone(await self.read(payload))


class CascadeScoreTests(unittest.IsolatedAsyncioTestCase):
    async def test_accepts_teacher_early_exit_score_when_stage_two_also_ran(self):
        data = prediction()
        data["result"]["score"] = data["result"]["p_stage1"]
        with patch.object(c3_service, "request_c3", AsyncMock(return_value=data)):
            result = await c3_service.predict_email(model="c3-ft", body="fixture")
        self.assertEqual(result["result"]["score"], data["result"]["p_stage1"])

    async def test_rejects_unknown_score_and_inconsistent_url_count(self):
        for field, value in [("score", .333333), ("n_urls", 0), ("has_url", False)]:
            data = copy.deepcopy(prediction()); data["result"][field] = value
            with patch.object(c3_service, "request_c3", AsyncMock(return_value=data)), self.assertRaises(HTTPException) as error:
                await c3_service.predict_email(model="c3-ft", body="fixture")
            self.assertEqual(error.exception.status_code, 502)

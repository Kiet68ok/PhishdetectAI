import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4
import time

from fastapi import HTTPException
from starlette.requests import Request

from app.api.routes.scan import _record_c3, check_url, scan_url_v1, view_guest_scan
from app.models.enums import DetectionMethod, ResultLabel, RiskLevel, ShapStatus
from app.models.scan import ScanHistory
from app.schemas.scan import GuestScanViewRequest, URLScanRequest


def url_prediction(url: str) -> dict:
    return {
        "url": url,
        "is_phishing": False,
        "risk_score": 0.23,
        "details": {
            "provider": "c3_url",
            "score_kind": "url_channel_score",
            "scope": "url_channel",
            "calibrated": False,
            "fetches_url": False,
            "threshold": 0.5,
            "model": "C3 URL channel / XGBoost",
            "model_revision": "seed0-v2",
            "note": "Fixture URL channel score.",
            "features": {"url_length": 20.0},
            "top_factors": [{"feature": "url_length", "shap_value": 0.4}],
            "base_value": -0.8,
            "explanation_units": "URL learner log-odds (TreeSHAP)",
        },
    }


class URLScanFlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.url = "https://example.com/login"
        self.request = Request({
            "type": "http",
            "headers": [],
            "client": ("127.0.0.1", 1234),
        })
        self.db = SimpleNamespace(commit=AsyncMock())
        self.scan = SimpleNamespace(id=uuid4(), created_at=datetime.now(timezone.utc))
    async def test_url_scan_runs_model_and_keeps_treeshap(self):
        prediction = url_prediction(self.url)
        with (
            patch("app.api.routes.scan.get_cached_url_result", AsyncMock(return_value=None)),
            patch("app.api.routes.scan.url_model_service.predict_url", AsyncMock(return_value=prediction)) as infer,
            patch("app.api.routes.scan.set_cached_url_result", AsyncMock()),
            patch("app.api.routes.scan._record_scan", AsyncMock(return_value=self.scan)) as record,
            patch("app.api.routes.scan._init_shap_row", AsyncMock(return_value=ShapStatus.completed)) as init_explanation,
        ):
            result = await check_url(
                URLScanRequest(url=self.url), self.request, self.db, None, None,
            )

        infer.assert_awaited_once_with(self.url)
        self.assertEqual(result.result_label, ResultLabel.safe)
        self.assertEqual(result.risk_level, RiskLevel.low)
        self.assertEqual(result.confidence_score, prediction["risk_score"])
        self.assertEqual(result.detection_method, DetectionMethod.ml)
        self.assertEqual(result.model_version, "c3-url:seed0-v2")
        record.assert_awaited_once()
        self.assertEqual(record.await_args.kwargs["confidence_score"], prediction["risk_score"])
        explanation = init_explanation.await_args.kwargs["immediate"]
        self.assertEqual(explanation["explainer_type"], "url_xgboost_treeshap")
        self.assertEqual(explanation["top_factors"], prediction["details"]["top_factors"])

    async def test_cache_hit_reuses_model_treeshap_without_extra_inference(self):
        cached = {
            "label": "safe",
            "confidence": 0.23,
            "risk_level": "low",
            "model_version": "c3-url:seed0-v2",
            "analysis": {
                "provider": "c3_url",
                "url": self.url,
                "risk_score": 0.23,
                "is_phishing": False,
                "threshold": 0.5,
            },
            "explanation": {
                "explainer_type": "url_xgboost_treeshap",
                "analysis": {"provider": "c3_url", "features": {"url_length": 20.0}},
                "top_factors": [{"feature": "url_length", "shap_value": 0.4}],
                "base_value": -0.8,
            },
        }
        with (
            patch("app.api.routes.scan.get_cached_url_result", AsyncMock(return_value=cached)),
            patch("app.api.routes.scan.url_model_service.predict_url", AsyncMock()) as infer,
            patch("app.api.routes.scan._record_scan", AsyncMock(return_value=self.scan)),
            patch("app.api.routes.scan._init_shap_row", AsyncMock(return_value=ShapStatus.completed)) as init_explanation,
        ):
            result = await check_url(
                URLScanRequest(url=self.url), self.request, self.db, None, None,
            )

        infer.assert_not_awaited()
        self.assertEqual(result.result_label, ResultLabel.safe)
        self.assertEqual(result.confidence_score, 0.23)
        self.assertEqual(result.detection_method, DetectionMethod.cache)
        self.assertEqual(result.analysis["top_factors"], cached["explanation"]["top_factors"])
        explanation = init_explanation.await_args.kwargs["immediate"]
        self.assertEqual(explanation["explainer_type"], "url_xgboost_treeshap")
        self.assertTrue(explanation["served_from_cache"])

    async def test_extension_api_returns_model_verdict_and_treeshap(self):
        scan_id = uuid4()
        explanation = SimpleNamespace(explanation_data={
            "explainer_type": "url_xgboost_treeshap",
            "top_factors": [{"feature": "url_length", "shap_value": 0.4}],
            "base_value": -0.8,
        })
        db = SimpleNamespace(get=AsyncMock(return_value=explanation))
        result = SimpleNamespace(
            result_label=ResultLabel.safe,
            confidence_score=0.23,
            scan_id=scan_id,
            model_version="c3-url:seed0-v2",
            analysis={
                "provider": "c3_url",
                "is_phishing": False,
                "top_factors": [{"feature": "url_length", "shap_value": 0.4}],
                "base_value": -0.8,
            },
            detection_method=DetectionMethod.ml,
        )
        with patch("app.api.routes.scan.check_url", AsyncMock(return_value=result)):
            response = await scan_url_v1(
                URLScanRequest(url=self.url), self.request, db, None, None,
            )

        self.assertFalse(response["is_phishing"])
        self.assertFalse(response["details"]["is_phishing"])
        self.assertEqual(response["details"]["top_factors"], explanation.explanation_data["top_factors"])

    async def test_extension_guest_scan_returns_short_lived_share_token(self):
        scan_id = uuid4()
        result = SimpleNamespace(
            result_label=ResultLabel.safe,
            confidence_score=0.23,
            scan_id=scan_id,
            model_version="c3-url:seed0-v2",
            analysis={"provider": "c3_url", "top_factors": []},
            detection_method=DetectionMethod.ml,
        )
        request = Request({
            "type": "http",
            "headers": [(b"x-client-source", b"extension")],
            "client": ("127.0.0.1", 1234),
        })
        db = SimpleNamespace(get=AsyncMock(return_value=None))
        with (
            patch("app.api.routes.scan.check_url", AsyncMock(return_value=result)),
            patch("app.api.routes.scan.create_guest_scan_view_token", return_value="signed-share-token"),
        ):
            response = await scan_url_v1(
                URLScanRequest(url=self.url), request, db, None, None,
            )

        self.assertEqual(response["guest_share_token"], "signed-share-token")

    async def test_extension_email_scan_returns_sanitized_real_c3_explanation(self):
        scan = SimpleNamespace(id=uuid4(), created_at=datetime.now(timezone.utc), processing_time_ms=12)
        stored_rows = []
        db = SimpleNamespace(add=stored_rows.append, commit=AsyncMock())
        request = Request({
            "type": "http",
            "headers": [(b"x-client-source", b"extension")],
            "client": ("127.0.0.1", 1234),
        })
        prediction = {
            "result": {
                "zone": 1, "label": "Suspicious", "score": 0.73, "p_stage1": 0.73,
                "p_stage2": 0.97, "decided_by": "stage 2", "flag_alpha_1pct": True,
                "flag_alpha_0.1pct": False, "has_url": True, "has_header": True, "n_urls": 1,
                "explain": {
                    "channels": {"Text": 0.1},
                    "text_terms": [{"term": "verify", "weight": 0.2}],
                    "url_factors": [{"feature": "url_length", "contrib": 0.12}],
                    "urls": ["https://private.example/token"],
                },
            },
            "meta": {"model": "c3-ft", "ms_total": 12.5, "ms_stage1": 2.2, "n": 1, "n_stage2": 1},
        }
        with (
            patch("app.api.routes.scan._record_scan", AsyncMock(return_value=scan)),
            patch("app.api.routes.scan.create_guest_scan_view_token", return_value="signed-share-token"),
            patch("app.api.routes.scan.settings.C3_MODEL_REVISION", "seed0-v2"),
        ):
            result = await _record_c3(db, request, None, prediction, "From: user@example.test\nSubject: test\n\nbody", time.perf_counter())

        self.assertEqual(result.analysis["explain"], {
            "channels": {"Text": 0.1},
            "text_terms": [{"term": "verify", "weight": 0.2}],
            "url_factors": [{"feature": "url_length", "contrib": 0.12}],
        })
        self.assertNotIn("urls", result.analysis["explain"])
        self.assertIsNone(result.input_data, "Guest extension scans should not echo the submitted email text.")
        stored_analysis = stored_rows[0].explanation_data["analysis"]
        self.assertNotIn("explain", stored_analysis)
        self.assertEqual(stored_rows[0].explanation_data["c3_explanation"], prediction["result"]["explain"])
        web_request = Request({
            "type": "http",
            "headers": [],
            "client": ("127.0.0.1", 1234),
        })
        with patch("app.api.routes.scan._record_scan", AsyncMock(return_value=scan)):
            web_result = await _record_c3(db, web_request, None, prediction, "submitted email", time.perf_counter())
        self.assertNotIn("explain", web_result.analysis)
        self.assertEqual(web_result.input_data, "submitted email")

    async def test_guest_share_returns_redacted_result_for_guest_scan(self):
        scan = SimpleNamespace(
            id=uuid4(), user_id=None, scan_type="email", result_label=ResultLabel.safe,
            confidence_score=0.2, risk_level=RiskLevel.low, detection_method=DetectionMethod.ml,
            model_version="c3:c3-ft:seed0-v2", processing_time_ms=120, created_at=datetime.now(timezone.utc),
        )
        explanation = SimpleNamespace(explanation_data={
            "analysis": {
                "provider": "c3", "zone": 0, "score": 0.2, "meta": {"model": "c3-ft"},
                "private_email_text": "never share", "explain": {"urls": ["https://private.example/token"]},
            },
        })
        db = SimpleNamespace(get=AsyncMock(side_effect=[scan, explanation]))
        with patch("app.api.routes.scan.decode_token", return_value={
            "purpose": "guest_scan_view", "sub": str(scan.id),
        }):
            result = await view_guest_scan(
                GuestScanViewRequest(token="valid-share-token-123456"),
                self.request, db, None,
            )

        self.assertEqual(result.scan_id, scan.id)
        self.assertEqual(result.analysis, {"provider": "c3", "zone": 0, "score": 0.2, "meta": {"model": "c3-ft"}})
        self.assertNotIn("input_data", result.model_dump())
        self.assertNotIn("private_email_text", result.analysis)
        self.assertNotIn("explain", result.analysis)

    async def test_guest_share_rejects_invalid_token_before_database_lookup(self):
        db = SimpleNamespace(get=AsyncMock())
        with patch("app.api.routes.scan.decode_token", return_value=None):
            with self.assertRaises(HTTPException) as caught:
                await view_guest_scan(
                    GuestScanViewRequest(token="invalid-share-token-123456"),
                    self.request, db, None,
                )
        self.assertEqual(caught.exception.status_code, 404)
        db.get.assert_not_awaited()

    async def test_guest_share_does_not_expose_account_owned_scan(self):
        scan = SimpleNamespace(id=uuid4(), user_id=uuid4())
        db = SimpleNamespace(get=AsyncMock(return_value=scan))
        with patch("app.api.routes.scan.decode_token", return_value={
            "purpose": "guest_scan_view", "sub": str(scan.id),
        }):
            with self.assertRaises(HTTPException) as caught:
                await view_guest_scan(
                    GuestScanViewRequest(token="valid-share-token-123456"),
                    self.request, db, None,
                )
        self.assertEqual(caught.exception.status_code, 404)
        db.get.assert_awaited_once_with(ScanHistory, scan.id)


if __name__ == "__main__":
    unittest.main()

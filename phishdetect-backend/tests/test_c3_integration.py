"""Contract/error tests for the API shipped in webapp.zip, without model weights."""
import io
import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.schemas.scan import EmailScanRequest
from app.services import c3_service as c3
from app.api.routes.research import validate_csv
from app.api.routes import research
from starlette.datastructures import UploadFile


def prediction(zone=2, model="c3-ft"):
    return {
        "result": {"zone": zone, "label": ["Legitimate", "Suspicious", "Malicious"][zone],
            "score": [0.07, 0.73, 0.97][zone], "p_stage1": 0.07 if zone == 0 else 0.73,
            "p_stage2": None if zone == 0 else 0.97, "decided_by": "stage 1" if zone == 0 else "stage 2",
            "flag_alpha_1pct": zone > 0, "flag_alpha_0.1pct": zone == 2,
            "has_url": True, "has_header": True, "n_urls": 1,
            "explain": {"channels": {"URL": 0.4, "Header": -0.2, "Text": 0.1, "BodyStructure": 0.02},
                        "text_terms": [{"term": "verify", "weight": 0.2}], "urls": ["https://example.com"],
                        "url_factors": [{"feature": "url_length", "contrib": 0.12}]}},
        "meta": {"model": model, "ms_total": 12.5, "ms_stage1": 2.2, "n": 1, "n_stage2": int(zone > 0)},
    }


def model_info():
    spec = {"label": "Fixture", "tau": {"0.01": [0.1, 0.9], "0.001": None}, "thresholds": {"p1": {"0.01": 0.8}, "p2": {"0.01": 0.9}}, "recalibrated": None}
    return {"models": {"c3": spec, "c3-ft": spec}, "versions": {"python": "fixture"}, "policy": "Research fixture"}


class C3ContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_all_zones_and_both_models_keep_upstream_scores(self):
        for zone in range(3):
            for model in ("c3-ft", "c3"):
                data = prediction(zone, model)
                with patch.object(c3, "request_c3", AsyncMock(return_value=data)):
                    result = await c3.predict_email(model=model, body="Email")
                self.assertEqual(result["result"]["zone"], zone)
                self.assertEqual(result["result"]["score"], data["result"]["score"])
                self.assertNotIn("explain", c3.decision_summary(result))

    async def test_json_and_binary_eml_use_exact_teacher_contract_and_server_key(self):
        seen = []
        def handler(req):
            seen.append(req)
            return httpx.Response(200, json=prediction())
        real_client = httpx.AsyncClient
        factory = lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw)
        with patch.object(settings, "C3_BASE_URL", "http://c3.test/"), patch.object(settings, "C3_API_KEY", "fixture-key"), patch.object(c3.httpx, "AsyncClient", factory):
            await c3.predict_email(model="c3-ft", subject="subject", sender="name@example.com", body="body")
            await c3.predict_email(model="c3-ft", raw="From: name@example.com\r\n\r\nbody")
            await c3.predict_email(model="c3-ft", eml=b"From: x@example.com\r\n\r\n\xff\xfe")
        self.assertEqual(seen[0].url.path, "/api/predict")
        self.assertEqual(json.loads(seen[0].content), {"model": "c3-ft", "explain": True, "subject": "subject", "sender": "name@example.com", "body": "body"})
        self.assertNotIn("body", json.loads(seen[1].content))
        self.assertEqual(seen[2].url.path, "/api/predict-eml")
        self.assertIn(b"\xff\xfe", seen[2].content)
        self.assertIn(b'name="model"\r\n\r\nc3-ft', seen[2].content)
        self.assertTrue(all(req.headers["X-API-Key"] == "fixture-key" for req in seen))

    async def test_invalid_predictions_are_rejected_before_save(self):
        bad = []
        for key, value in [("score", float("nan")), ("score", 1.1), ("score", "0.9"), ("zone", 7), ("flag_alpha_1pct", False), ("p_stage2", None)]:
            data = prediction(); data["result"][key] = value; bad.append(data)
        data = prediction(); del data["result"]["score"]; bad.append(data)
        data = prediction(); data["meta"]["model"] = "c3"; bad.append(data)
        data = prediction(); data["meta"]["n_stage2"] = 0; bad.append(data)
        for data in bad:
            with patch.object(c3, "request_c3", AsyncMock(return_value=data)):
                with self.assertRaises(HTTPException) as ctx:
                    await c3.predict_email(model="c3-ft", body="Email")
                self.assertEqual(ctx.exception.status_code, 502)

    async def test_missing_optional_url_explanation_is_normalized(self):
        data = prediction(); del data["result"]["explain"]["url_factors"]
        with patch.object(c3, "request_c3", AsyncMock(return_value=data)):
            result = await c3.predict_email(model="c3-ft", body="Email")
        self.assertEqual(result["result"]["explain"]["url_factors"], [])

    async def test_service_failures_are_sanitized_and_never_return_login_401(self):
        cases = [(401, 503), (403, 503), (429, 503), (500, 502), (302, 502), (422, 422), (413, 413)]
        for status, expected in cases:
            response = httpx.Response(status, text="secret-key /private/model/path")
            with patch.object(settings, "C3_BASE_URL", "http://c3.test"), patch.object(c3.httpx.AsyncClient, "request", AsyncMock(return_value=response)):
                with self.assertRaises(HTTPException) as ctx:
                    await c3.request_c3("GET", "/api/info")
                self.assertEqual(ctx.exception.status_code, expected)
                self.assertNotIn("secret-key", ctx.exception.detail)

    async def test_timeout_connection_and_malformed_json(self):
        for err, expected in [(httpx.ReadTimeout("secret"), 504), (httpx.ConnectError("secret"), 503)]:
            with patch.object(settings, "C3_BASE_URL", "http://c3.test"), patch.object(c3.httpx.AsyncClient, "request", AsyncMock(side_effect=err)):
                with self.assertRaises(HTTPException) as ctx:
                    await c3.request_c3("GET", "/api/info")
                self.assertEqual(ctx.exception.status_code, expected)
        for body in ['<html>bad</html>', '[]', '{"x": Infinity}', '{"error":"private path"}']:
            with patch.object(settings, "C3_BASE_URL", "http://c3.test"), patch.object(c3.httpx.AsyncClient, "request", AsyncMock(return_value=httpx.Response(200, text=body))):
                with self.assertRaises(HTTPException) as ctx:
                    await c3.request_c3("GET", "/api/info")
                self.assertEqual(ctx.exception.status_code, 502)

    async def test_disconnected_and_invalid_configuration_never_falls_back(self):
        with patch.object(settings, "EMAIL_PROVIDER", "c3"), patch.object(settings, "C3_BASE_URL", ""):
            self.assertEqual((await c3.connection_status())["status"], "not_configured")
            with self.assertRaises(HTTPException) as ctx:
                await c3.predict_email(model="c3-ft", body="Email")
            self.assertEqual(ctx.exception.status_code, 503)
        for url in ("http://[bad", "file:///test", "http://user:key@server", "http://server:bad", "http://server?key=secret"):
            with patch.object(settings, "C3_BASE_URL", url):
                with self.assertRaises(HTTPException): c3.configured_url()

    async def test_status_checks_credentials_and_loaded_models(self):
        with patch.object(settings, "EMAIL_PROVIDER", "c3"), patch.object(settings, "C3_BASE_URL", "http://c3.test"):
            for data, expected in [(model_info(), "ready"), ({"models": None}, "unavailable"), ({}, "unavailable")]:
                with patch.object(c3, "request_c3", AsyncMock(return_value=data)):
                    self.assertEqual((await c3.connection_status())["status"], expected)
class InputTests(unittest.TestCase):
    def test_heuristic_providers_are_rejected(self):
        with self.assertRaises(ValidationError):
            Settings(EMAIL_PROVIDER="demo")
        with self.assertRaises(ValidationError):
            Settings(URL_PROVIDER="demo")

    def test_raw_fields_and_invalid_model(self):
        self.assertIsNone(EmailScanRequest(body="hello").raw)
        self.assertEqual(EmailScanRequest(raw="From: x\n\nHello").body, "")
        for payload in ({"body": " "}, {"raw": " "}, {"body": "hi", "model": "unknown"}, {"body": "a\x00b"}):
            with self.assertRaises(ValidationError): EmailScanRequest(**payload)

    def test_csv_validation_accepts_bom_quotes_and_text_alias(self):
        self.assertEqual(validate_csv(b'\xef\xbb\xbfsubject,body,label\nHi,"hello, world",0\n'), 1)
        self.assertEqual(validate_csv(b'text\n"one\ntwo"\n'), 1)

    def test_csv_validation_rejects_empty_malformed_and_oversized_rows(self):
        cases = [b"", b"subject\nhello\n", b"body\n", b'body\n"unclosed', b"body,body\na,b", b"body\na,b", b"body\n\xff", b"body\n" + b"hi\n" * 20001]
        for content in cases:
            with self.assertRaises(HTTPException) as ctx: validate_csv(content)
            self.assertEqual(ctx.exception.status_code, 422)


class ResearchContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_info_requires_complete_models(self):
        with patch.object(research, "request_c3", AsyncMock(return_value=model_info())):
            self.assertIn("c3-ft", (await research.model_info())["models"])
        with patch.object(research, "request_c3", AsyncMock(return_value={"models": {"c3-ft": {}}})):
            with self.assertRaises(HTTPException) as ctx: await research.model_info()
            self.assertEqual(ctx.exception.status_code, 502)

    async def test_evaluation_validates_counts_and_nullable_metrics(self):
        data = {"meta": {"n": 1, "n_stage2": 0, "ms_total": 1.0, "ms_per_email": 1.0}, "zone_counts": {"Legitimate": 1},
                "predictions_csv": "zone,score\nLegitimate,0.1", "n_labeled": 1,
                "metrics": {"alpha=1%": {"recall": None, "fpr": 0.0, "fp": 0, "fn": 0, "mcc": None}}}
        with patch.object(research, "request_c3", AsyncMock(return_value=data)):
            result = await research.evaluate(UploadFile(io.BytesIO(b"body,label\nhello,0")), "c3-ft")
            self.assertIsNone(result["metrics"]["alpha=1%"]["recall"])
        data["meta"]["n"] = 2
        with patch.object(research, "request_c3", AsyncMock(return_value=data)):
            with self.assertRaises(HTTPException) as ctx: await research.evaluate(UploadFile(io.BytesIO(b"body\nhello")), "c3-ft")
            self.assertEqual(ctx.exception.status_code, 502)
        with patch.object(research, "request_c3", AsyncMock(return_value={})):
            with self.assertRaises(HTTPException) as ctx: await research.evaluate(UploadFile(io.BytesIO(b"body\nhello")), "c3-ft")
            self.assertEqual(ctx.exception.status_code, 502)

    async def test_evaluation_normalizes_teacher_vietnamese_zone_labels(self):
        data = {"meta": {"n": 3, "n_stage2": 2, "ms_total": 3.0, "ms_per_email": 1.0},
                "zone_counts": {"Hợp lệ": 1, "Nghi ngờ": 1, "Độc hại": 1},
                "predictions_csv": "zone,score\nHợp lệ,0.1\nNghi ngờ,0.7\nĐộc hại,0.9\n",
                "n_labeled": 3, "n_pos": 2, "n_neg": 1,
                "metrics": {"alpha=1%": {"recall": 1.0, "fpr": 0.0, "fp": 0, "fn": 0, "mcc": 1.0}}}
        with patch.object(research, "request_c3", AsyncMock(return_value=data)):
            result = await research.evaluate(UploadFile(io.BytesIO(b"body,label\nhello,0\nverify,1\nnotice,1\n")), "c3-ft")
        self.assertEqual(result["zone_counts"], {"Legitimate": 1, "Suspicious": 1, "Malicious": 1})
        self.assertEqual(result["predictions_csv"].splitlines()[1], "Legitimate,0.1")
        self.assertEqual(result["metrics"], data["metrics"])

    async def test_evaluation_rejects_unknown_or_mixed_duplicate_zone_labels(self):
        baseline = {"meta": {"n": 1, "n_stage2": 0, "ms_total": 1.0, "ms_per_email": 1.0},
                    "zone_counts": {"Hợp lệ": 1}, "predictions_csv": "zone,score\nHợp lệ,0.1\n"}
        invalid = [
            {**baseline, "zone_counts": {"Không rõ": 1}},
            {**baseline, "zone_counts": {"Hợp lệ": 1}, "predictions_csv": "zone,score\nKhông rõ,0.1\n"},
            {**baseline, "meta": {**baseline["meta"], "n": 2}, "zone_counts": {"Hợp lệ": 1, "Legitimate": 1},
             "predictions_csv": "zone,score\nHợp lệ,0.1\nLegitimate,0.2\n"},
        ]
        for payload in invalid:
            with self.subTest(payload=payload), patch.object(research, "request_c3", AsyncMock(return_value=payload)):
                with self.assertRaises(HTTPException) as ctx:
                    await research.evaluate(UploadFile(io.BytesIO(b"body\nhello\n")), "c3-ft")
                self.assertEqual(ctx.exception.status_code, 502)

    async def test_reproduction_preserves_correct_strict_metric_key(self):
        stat = {"mean": None, "sd": None, "reported": None}
        row = {"model": "C3-FT-Casc", "seeds": 5, "all_match": True, **{key: stat for key in ("mcc", "recall@1%", "fpr@1%", "recall@0.1%")}}
        data = {"task": "main", "n_seeds": 5, "files": [{"name": "predictions.parquet", "sha256": "fixture"}], "rows": [row]}
        with patch.object(research, "request_c3", AsyncMock(return_value=data)):
            self.assertIn("recall@0.1%", (await research.reproduce("main"))["rows"][0])
        row["recall@0.1"] = row.pop("recall@0.1%")
        with patch.object(research, "request_c3", AsyncMock(return_value=data)):
            with self.assertRaises(HTTPException) as ctx: await research.reproduce("main")
            self.assertEqual(ctx.exception.status_code, 502)

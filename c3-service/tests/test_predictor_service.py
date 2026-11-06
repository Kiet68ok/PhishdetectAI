"""Adapter contract tests. These fixtures are not evaluations of model accuracy."""
import math
from pathlib import Path
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from predictor_service import InvalidURLError, PredictorService, validate_url


class Row(list):
    def tolist(self):
        return list(self)


class URLValidationTests(unittest.TestCase):
    def test_accepts_http_https_idn_and_ip_without_dns(self):
        values = [
            "https://example.com/a?x=1#top", "http://127.0.0.1/a", "http://[::1]/",
            "https://thử.vn/", "https://unreachable.example.invalid/",
        ]
        with patch("socket.getaddrinfo", side_effect=AssertionError("DNS must not be used")):
            for value in values:
                with self.subTest(value=value):
                    self.assertEqual(validate_url(value), value)

    def test_rejects_invalid_or_ambiguous_input(self):
        values = [
            "", "example.com", "ftp://example.com/", "javascript:alert(1)",
            "https://", "https://user:secret@example.com", "https://example.com:99999",
            "https://example.com:0", "https://[broken/", "https://bad_host/",
            "https://example.com/a\nb", "https://example.com/a b", "https://example.com\\evil",
            "https://-bad.example/", "https://example.com/\x00", "https://example.com/" + "a" * 4096,
            123,
        ]
        for value in values:
            with self.subTest(value=value):
                with self.assertRaises(InvalidURLError):
                    validate_url(value)


class PredictorTests(unittest.TestCase):
    def make_service(self, score=0.8, contrib=None, artifact=b"model-a", preprocessing="features-a"):
        lock = threading.Lock()
        matrix = SimpleNamespace(shape=(1, 4))
        records = []
        coefficients = contrib if contrib is not None else [0.3, -0.2, 0.1, 0.05, -0.25]

        def build_record(**kwargs):
            self.assertTrue(lock.locked())
            records.append(kwargs)
            return kwargs

        def proba(value):
            self.assertTrue(lock.locked())
            self.assertIs(value, matrix)
            return [[1 - score, score]]

        def explain(value, pred_contribs):
            self.assertTrue(lock.locked())
            self.assertTrue(pred_contribs)
            self.assertIs(value, matrix)
            return [Row(coefficients)]

        model = SimpleNamespace(
            predict_proba=proba,
            get_booster=lambda: SimpleNamespace(predict=explain, save_raw=lambda **kwargs: artifact),
        )
        engine = SimpleNamespace(lock=lock, models={"c3": {"m": SimpleNamespace(fU=SimpleNamespace(m=model))}})
        deps = SimpleNamespace(
            np=SimpleNamespace(asarray=lambda value: value),
            xgb=SimpleNamespace(DMatrix=lambda value: value),
            names=["u_len_max", "u_any_is_https"], build_record=build_record,
            preprocessing_digest=preprocessing,
            records_to_data=lambda value: SimpleNamespace(
                X_U=lambda idx: matrix, store={"X_url": [Row([35, 1])]},
            ),
        )
        return PredictorService(engine, dependencies=deps), records

    def test_identity_tracks_model_preprocessing_revision_and_threshold(self):
        service, _ = self.make_service()
        original = service.info()["inference_fingerprint"]
        self.assertEqual(original, self.make_service()[0].info()["inference_fingerprint"])
        self.assertEqual(original, service.predict_url("https://example.com")["details"]["inference_fingerprint"])
        self.assertNotEqual(original, self.make_service(artifact=b"model-b")[0].info()["inference_fingerprint"])
        self.assertNotEqual(original, self.make_service(preprocessing="features-b")[0].info()["inference_fingerprint"])
        service.threshold = 0.6
        self.assertNotEqual(original, service.info()["inference_fingerprint"])
        service.threshold = 0.5
        service.model_revision = "new-revision"
        self.assertNotEqual(original, service.info()["inference_fingerprint"])

    def test_refuses_to_emit_a_cache_identity_when_model_fingerprint_fails(self):
        with self.assertRaisesRegex(RuntimeError, "fingerprint"):
            self.make_service(artifact=object())

    def test_reuses_url_learner_and_real_contributions(self):
        service, records = self.make_service()
        result = service.predict_url("https://example.com/test")
        self.assertTrue(result["is_phishing"])
        self.assertEqual(result["risk_score"], 0.8)
        self.assertEqual(records[0]["extra_urls"], ["https://example.com/test"])
        self.assertEqual(records[0]["body_text"], "")
        details = result["details"]
        self.assertEqual(details["scope"], "url_channel")
        self.assertFalse(details["calibrated"])
        self.assertFalse(details["fetches_url"])
        self.assertEqual(details["base_value"], -0.25)
        factors = {row["feature"]: row["shap_value"] for row in details["top_factors"]}
        self.assertAlmostEqual(factors["url_char_ngrams"], 0.15)
        self.assertEqual(factors["u_any_is_https"], -0.2)
        self.assertEqual(details["features"]["u_len_max"], 35)

    def test_threshold_inclusive_and_not_email_conformal_threshold(self):
        for score, expected in [(0.499, False), (0.5, True), (0.501, True)]:
            service, _ = self.make_service(score=score)
            self.assertEqual(service.predict_url("https://example.com")["is_phishing"], expected)

    def test_invalid_url_does_not_enter_model(self):
        service, records = self.make_service()
        with self.assertRaises(InvalidURLError):
            service.predict_url("not a URL")
        self.assertEqual(records, [])

    def test_rejects_nonfinite_model_output(self):
        service, _ = self.make_service(score=math.nan)
        with self.assertRaises(RuntimeError):
            service.predict_url("https://example.com")

    def test_rejects_explanation_schema_mismatch(self):
        service, _ = self.make_service(contrib=[0.1, 0.2])
        with self.assertRaises(RuntimeError):
            service.predict_url("https://example.com")

    def test_rejects_invalid_application_threshold(self):
        for threshold in [0, 1, math.nan, math.inf]:
            with self.subTest(threshold=threshold):
                with self.assertRaises(ValueError):
                    PredictorService(None, threshold=threshold, dependencies=SimpleNamespace())


if __name__ == "__main__":
    unittest.main()

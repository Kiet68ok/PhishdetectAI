"""Application adapter around the unchanged C3-Phish URL learner.

The teacher's cascade classifies emails. Its URL channel can also supply a
lexical signal for one URL, but its score/threshold are NOT the email cascade's
conformal decision. No DNS lookup or request to the submitted URL occurs here.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import math
import re
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit


MODEL_NAME = "C3 URL channel / XGBoost"
URL_NOTE = (
    "URL-only signal from the C3 XGBoost channel, trained on email labels. "
    "The application threshold is not a conformal threshold and this score "
    "is not a calibrated probability of phishing. No destination was opened "
    "and domain reachability was not checked."
)


class InvalidURLError(ValueError):
    """The submitted value is not a supported HTTP(S) URL."""


def validate_url(url: str) -> str:
    """Validate syntax without visiting, resolving or rewriting the URL."""
    if not isinstance(url, str):
        raise InvalidURLError("URL must be a string.")
    value = url.strip()
    if not value or len(value) > 4096:
        raise InvalidURLError("URL must contain 1 to 4096 characters.")
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value) or "\\" in value:
        raise InvalidURLError("URL cannot contain whitespace, control characters or backslashes.")
    try:
        parsed = urlsplit(value)
        host, port = parsed.hostname, parsed.port
    except ValueError as exc:
        raise InvalidURLError("URL has an invalid host or port.") from exc
    if parsed.scheme.lower() not in {"http", "https"} or not host:
        raise InvalidURLError("Enter an HTTP or HTTPS URL with a hostname.")
    if parsed.username is not None or parsed.password is not None:
        raise InvalidURLError("URLs containing username or password credentials are not supported.")
    if port == 0:
        raise InvalidURLError("URL port must be between 1 and 65535.")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        try:
            ascii_host = host.rstrip(".").encode("idna").decode("ascii")
        except UnicodeError as exc:
            raise InvalidURLError("URL hostname is invalid.") from exc
        labels = ascii_host.split(".")
        if len(ascii_host) > 253 or any(
            not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
            for label in labels
        ):
            raise InvalidURLError("URL hostname is invalid.")
    return value


def _dependencies():
    # These imports belong to the isolated model runtime, not PhishDetect's API.
    import numpy as np
    import xgboost as xgb
    from c3phish.features import URL_FEATURE_NAMES
    from c3phish.io_parse import build_record
    from c3phish.predictor import records_to_data
    import c3phish.features as features

    # Identify the exact preprocessing implementation and pinned runtime once
    # during startup.  The digest never leaves the service; only a hash derived
    # from it is returned so Redis can reject stale URL results safely.
    try:
        digest = hashlib.sha256()
        for source in sorted(Path(features.__file__).parent.glob("*.py")):
            digest.update(source.name.encode())
            digest.update(source.read_bytes())
        for package in ("numpy", "scipy", "scikit-learn", "xgboost", "pandas", "beautifulsoup4", "lxml"):
            digest.update(f"{package}:{version(package)}".encode())
    except (OSError, PackageNotFoundError, TypeError) as exc:
        raise RuntimeError(
            "C3 URL preprocessing fingerprint could not be calculated; "
            "refusing to expose cacheable URL results."
        ) from exc
    return SimpleNamespace(
        np=np, xgb=xgb, names=URL_FEATURE_NAMES,
        build_record=build_record, records_to_data=records_to_data,
        preprocessing_digest=digest.hexdigest(),
    )


class PredictorService:
    """Reuse an already loaded teacher Engine; never load a second model copy."""

    def __init__(self, engine, *, threshold: float = 0.5, model_revision: str = "seed0-v2", dependencies=None):
        if not math.isfinite(threshold) or not 0 < threshold < 1:
            raise ValueError("C3_URL_THRESHOLD must be greater than 0 and less than 1.")
        self.engine = engine
        self.threshold = threshold
        self.model_revision = model_revision
        self.deps = dependencies if dependencies is not None else _dependencies()
        self.model = engine.models["c3"]["m"].fU.m
        # Saving XGBoost's in-memory representation is performed once at
        # startup, not for each inference request.  Any failure disables this
        # cacheable endpoint rather than emitting a made-up identity.
        try:
            digest = hashlib.sha256(self.model.get_booster().save_raw(raw_format="ubj"))
            digest.update(self.deps.preprocessing_digest.encode())
            self.artifact_fingerprint = digest.hexdigest()
        except Exception as exc:
            raise RuntimeError(
                "C3 URL model fingerprint could not be calculated; "
                "refusing to expose cacheable URL results."
            ) from exc

    def info(self) -> dict:
        identity = json.dumps(
            [self.artifact_fingerprint, self.model_revision, self.threshold],
            separators=(",", ":"),
        )
        return {
            "status": "ready", "provider": "c3_url", "model": MODEL_NAME,
            "model_revision": self.model_revision,
            "inference_fingerprint": hashlib.sha256(identity.encode()).hexdigest(),
            "scope": "url_channel", "score_kind": "url_channel_score",
            "threshold": self.threshold, "calibrated": False,
            "fetches_url": False, "note": URL_NOTE,
        }

    def predict_url(self, url: str) -> dict:
        value = validate_url(url)
        dep = self.deps
        # All prediction and explanation operations share the teacher's lock.
        with self.engine.lock:
            record = dep.build_record(
                email_id="url", source="api", subsource="url", label_original="?",
                label_binary=-1, subject="", body_text="", extra_urls=[value],
            )
            data = dep.records_to_data([record])
            matrix = data.X_U(dep.np.asarray([0]))
            score = float(self.model.predict_proba(matrix)[0][1])
            contrib = self.model.get_booster().predict(
                dep.xgb.DMatrix(matrix), pred_contribs=True,
            )[0].tolist()
            feature_values = data.store["X_url"][0].tolist()
        if not math.isfinite(score) or not 0 <= score <= 1:
            raise RuntimeError("URL model returned an invalid score.")
        if len(contrib) != matrix.shape[1] + 1 or not all(math.isfinite(float(v)) for v in contrib):
            raise RuntimeError("URL model returned an invalid explanation.")
        if len(feature_values) != len(dep.names) or not all(math.isfinite(float(v)) for v in feature_values):
            raise RuntimeError("URL feature schema does not match the model.")
        factors = [
            {"feature": name, "shap_value": float(contrib[i])}
            for i, name in enumerate(dep.names)
        ]
        factors.append({"feature": "url_char_ngrams", "shap_value": float(sum(contrib[len(dep.names):-1]))})
        factors.sort(key=lambda row: abs(row["shap_value"]), reverse=True)
        details = self.info()
        details.pop("status")
        details.update({
            "features": {name: float(v) for name, v in zip(dep.names, feature_values)},
            "top_factors": factors[:8], "base_value": float(contrib[-1]),
            "explanation_units": "URL learner log-odds (TreeSHAP)",
        })
        return {
            "url": value, "is_phishing": bool(score >= self.threshold),
            "risk_score": score, "details": details,
        }

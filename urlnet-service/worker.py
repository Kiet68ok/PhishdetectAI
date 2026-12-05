"""Long-lived, network-isolated URLNet inference worker.

The supplied ``predict.py`` installs an audit hook that deliberately blocks
socket activity.  Keeping it in this child process lets the HTTP gateway stay
network-capable without weakening or editing the supplied model package.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def _emit(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def main() -> int:
    assets = Path(os.environ["URLNET_ASSETS_DIR"]).resolve()
    model_name = os.environ.get("URLNET_MODEL", "E240")
    if model_name not in {"E240", "C120"}:
        _emit({"status": "error", "code": "invalid_model"})
        return 2

    # The original portable code resolves all files relative to predict.py.
    os.chdir(assets)
    sys.path.insert(0, str(assets))
    try:
        from predict import Predictor, sigmoid  # type: ignore[import-not-found]

        predictor = Predictor(model_name, "cpu")
    except Exception:
        # Do not expose local paths or artifact details over the process pipe.
        _emit({"status": "error", "code": "model_initialization_failed"})
        return 2

    _emit({"status": "ready", "model": model_name})
    for line in sys.stdin:
        request = None
        try:
            request = json.loads(line)
            request_id = request["id"]
            url = request["url"]
            if not isinstance(request_id, str) or not isinstance(url, str) or not url or len(url) > 2048:
                raise ValueError("invalid request")
            result = predictor.predict(url)
            _emit({
                "id": request_id,
                "ok": True,
                "model": result["model"],
                "input_url": url,
                "raw_margin": result["score"],
                "threshold": result["threshold"],
                "sigmoid_score": sigmoid(result["score"]),
                "sigmoid_threshold": sigmoid(result["threshold"]),
                "flagged": result["flagged"],
                "score_type": result["score_type"],
                "limits": result["limits"],
                "scheme": result["scheme"],
                "seconds": result["seconds"],
            })
        except Exception:
            # URL text and internal exceptions are intentionally not logged.
            _emit({"id": request.get("id") if isinstance(request, dict) else None,
                   "ok": False, "code": "inference_failed"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

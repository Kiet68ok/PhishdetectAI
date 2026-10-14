"""Verify copied ATTT artifacts and compare real inference against saved rows.

Writes only --output, outside vendor. Does not train, recalibrate, visit URLs,
or execute verify_deployment.main(), which overwrites an ATTT results file.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=64, help="Evenly spaced saved test rows; 0 for the whole test set")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    vendor = Path(os.environ.get("C3_VENDOR_DIR", Path(__file__).parent / "vendor")).resolve()
    output = args.output.resolve()
    if output.is_relative_to(vendor) or args.n < 0:
        parser.error("Output must be outside vendor; --n must be non-negative.")
    manifest = json.loads((Path(__file__).parent / "vendor-manifest.json").read_text(encoding="utf-8"))
    for entry in manifest["files"]:
        artifact = (vendor / entry["path"]).resolve()
        if not artifact.is_relative_to(vendor):
            raise ValueError("Invalid manifest path")
        with artifact.open("rb") as handle:
            assert hashlib.file_digest(handle, "sha256").hexdigest() == entry["sha256"], entry["path"]
    print(f"Verified {len(manifest['files'])} immutable artifact hashes.", flush=True)
    sys.path.insert(0, str(vendor))
    import numpy as np
    import pandas as pd
    from webapp.engine import Engine
    from predictor_service import PredictorService

    started = time.perf_counter()
    engine = Engine()
    print("Real engine loaded; comparing saved test rows.", flush=True)
    stored = pd.read_parquet(vendor / "results/raw/main_seed0_test_predictions.parquet")
    count = len(stored) if args.n == 0 else min(args.n, len(stored))
    indices = np.linspace(0, len(stored) - 1, count, dtype=int)
    stored = stored.iloc[indices]
    corpus = pd.read_parquet(vendor / "data/processed/emails.parquet")
    records = corpus.iloc[stored.row.values].to_dict("records")
    predicted = []
    for start in range(0, count, 32):
        predicted.extend(engine.predict(records[start:start + 32], "c3-ft")[0])
    actual = pd.DataFrame(predicted)
    delta = float(np.abs(actual.p_stage1.values - stored["score_C3-T1"].values).max())
    main_match = int((actual.flag_alpha_1pct.values.astype(int) == stored["pred_C3-FT-Casc"].values).sum())
    strict_match = int((actual["flag_alpha_0.1pct"].values.astype(int) == stored["pred_C3-FT-Casc@0.1%"].values).sum())
    url = PredictorService(engine).predict_url("https://example.com/verify?sample=runtime-check")
    report = {
        "artifact_hashes_verified": len(manifest["files"]), "email_records": count,
        "sampling": "Evenly spaced saved main seed0 rows", "model": "c3-ft",
        "max_abs_stage1_difference": delta, "main_decisions_matching": main_match,
        "strict_decisions_matching": strict_match,
        "url_smoke": {"risk_score": url["risk_score"], "feature_count": len(url["details"]["features"]),
                      "factor_count": len(url["details"]["top_factors"]), "threshold": url["details"]["threshold"]},
        "seconds": round(time.perf_counter() - started, 2),
        "passed": delta < 1e-6 and main_match == count and strict_match == count,
        "scope": "Inference consistency on selected existing test records; not an independent accuracy evaluation or URL calibration.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

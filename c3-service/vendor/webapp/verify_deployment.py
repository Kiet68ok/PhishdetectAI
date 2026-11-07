"""Kiểm tra toàn vẹn bản deploy: chạy Engine (đúng đường suy luận của web app) trên tập test seed 0 và so với
điểm số / chỉ số đã công bố (results/raw/main_seed0_test_predictions.parquet).

  (1) bản ghi đầy đủ (header, HTML, URL như lúc huấn luyện): p_stage1 phải trùng điểm C3-T1 đã lưu (sai khác số học
      ~1e-12) và FPR / recall phải khớp bài (C3-FT-Casc, seed 0);
  (2) chỉ subject + body (như khi nhập CSV / form): đo mức lệch do mất thông tin header/HTML.

Chạy (từ C3Phish_experiment_v2):  python -m webapp.verify_deployment [--n 0]   (0 = toàn bộ 9.618 email)
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd
from sklearn.metrics import matthews_corrcoef

from webapp.engine import ROOT, Engine


def metrics(y, flag):
    return {"recall": float(flag[y == 1].mean()), "fpr": float(flag[y == 0].mean()),
            "mcc": float(matthews_corrcoef(y, flag))}


def run(eng, recs, key, bs=256):
    out = []
    for s in range(0, len(recs), bs):
        out += eng.predict(recs[s:s + bs], key)[0]
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=0)
    a = ap.parse_args()
    eng = Engine()
    df = pd.read_parquet(ROOT / "data" / "processed" / "emails.parquet")
    stored = pd.read_parquet(ROOT / "results" / "raw" / "main_seed0_test_predictions.parquet")
    rows = stored.row.values if not a.n else stored.row.values[:a.n]
    stored = stored.set_index("row").loc[rows]
    y = stored.y.values
    report = {"n": int(len(rows))}

    recs = df.iloc[rows].to_dict("records")
    t = time.time()
    full = run(eng, recs, "c3-ft")
    report["full_records"] = {
        "seconds": time.time() - t,
        "max_abs_diff_stage1_vs_stored": float(np.abs(full.p_stage1.values - stored["score_C3-T1"].values).max()),
        "alpha=1%": metrics(y, full.flag_alpha_1pct.values.astype(int)),
        "alpha=0.1%": metrics(y, full["flag_alpha_0.1pct"].values.astype(int)),
        "stored_C3-FT-Casc_alpha=1%": metrics(y, stored["pred_C3-FT-Casc"].values),
        "stored_C3-FT-Casc_alpha=0.1%": metrics(y, stored["pred_C3-FT-Casc@0.1%"].values),
        "decision_agreement_alpha=1%": float((full.flag_alpha_1pct.values.astype(int)
                                              == stored["pred_C3-FT-Casc"].values).mean())}

    recs2 = [eng.record_from_fields(r["subject"], r["body_text"], "", i) for i, r in enumerate(recs)]
    t = time.time()
    lite = run(eng, recs2, "c3-ft")
    report["subject_body_only"] = {"seconds": time.time() - t,
                                   "alpha=1%": metrics(y, lite.flag_alpha_1pct.values.astype(int)),
                                   "alpha=0.1%": metrics(y, lite["flag_alpha_0.1pct"].values.astype(int))}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    (ROOT / "results" / "deployment_check.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

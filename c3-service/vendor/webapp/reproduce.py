"""Tái lập các bảng kết quả của bài báo từ dự đoán từng email đã công bố (results/raw/*_test_predictions.parquet).

Không cần huấn luyện lại: mỗi tệp parquet chứa nhãn thật, chiến dịch, nguồn và quyết định của từng mô hình tại
ngưỡng conformal alpha = 1% (cột pred_<model>) và 0,1% (pred_<model>@0.1%). Các chỉ số được tính lại và so với
giá trị in trong bản thảo (Bảng IV và VI).
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import matthews_corrcoef

ROOT = Path(__file__).resolve().parents[1]
RAW = Path(os.environ.get("C3_RESULTS_RAW", ROOT / "results" / "raw"))

# Giá trị in trong bản thảo: MCC, recall@1%, FPR@1%, recall@0,1%
REPORTED = {
    "main": {
        "B0-G": (0.702, 0.681, 0.0095, 0.396), "B1": (0.956, 0.968, 0.0120, 0.710),
        "B3": (0.915, 0.924, 0.0104, None), "B4 DistilBERT-FT": (0.975, 0.986, 0.0103, 0.843),
        "B5 RoBERTa-FT": (0.980, 0.991, 0.0111, 0.927), "B6 LLM zero-shot": (0.671, 0.642, 0.0091, 0.276),
        "C3-T1": (0.972, 0.985, 0.0123, 0.848), "C3-Full": (0.975, 0.987, 0.0125, None),
        "C3-Casc": (0.975, 0.987, 0.0123, 0.858), "C3-noH-Casc": (0.974, 0.987, 0.0129, None),
        "C3-FT-Full": (0.983, 0.993, 0.0111, None), "C3-FT-Casc": (0.982, 0.993, 0.0109, 0.934)},
    "verified": {
        "B0-G": (0.894, 0.871, 0.0093, 0.708), "B1": (0.966, 0.987, 0.0100, 0.905),
        "B3": (0.962, 0.980, 0.0096, None), "B4 DistilBERT-FT": (0.972, 0.995, 0.0098, 0.980),
        "B5 RoBERTa-FT": (0.970, 0.996, 0.0105, 0.986), "B6 LLM zero-shot": (0.708, 0.599, 0.0096, 0.254),
        "C3-T1": (0.973, 0.999, 0.0103, 0.997), "C3-Casc": (0.970, 1.000, 0.0117, 0.997),
        "C3-noH-Casc": (0.971, 0.999, 0.0111, None)},
}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def reproduce(task="main", tol=0.0015) -> dict:
    files = sorted(RAW.glob(f"{task}_seed*_test_predictions.parquet"))
    if not files:
        return {"error": f"Không tìm thấy dự đoán của tác vụ '{task}' trong {RAW}"}
    rows = []
    for f in files:
        d = pd.read_parquet(f)
        seed = int(f.name.split("seed")[1].split("_")[0])
        y = d.y.values
        for model in REPORTED[task]:
            col = f"pred_{model}"
            if col not in d:
                continue
            yh = d[col].values
            strict = d.get(f"pred_{model}@0.1%")
            rows.append({"seed": seed, "model": model, "mcc": matthews_corrcoef(y, yh),
                         "recall@1%": yh[y == 1].mean(), "fpr@1%": yh[y == 0].mean(),
                         "recall@0.1%": strict.values[y == 1].mean() if strict is not None else np.nan,
                         "n_test": len(y)})
    R = pd.DataFrame(rows)
    out = []
    for model, rep in REPORTED[task].items():
        S = R[R.model == model]
        if S.empty:
            continue
        vals = [S["mcc"], S["recall@1%"], S["fpr@1%"], S["recall@0.1%"]]
        rec = {"model": model, "seeds": int(len(S))}
        ok = True
        for name, v, r in zip(("mcc", "recall@1%", "fpr@1%", "recall@0.1%"), vals, rep):
            m, sd = float(v.mean()), float(v.std(ddof=1)) if len(v) > 1 else 0.0
            if np.isnan(m):        # mô hình không có quyết định ở 0,1% trong tệp dự đoán
                rec[name] = {"mean": None, "sd": None, "reported": r}
                continue
            rec[name] = {"mean": m, "sd": sd, "reported": r}
            if r is not None:
                # bài in 3 chữ số (FPR theo % với 2 chữ số): cho phép sai khác do làm tròn
                t = 0.00006 if name == "fpr@1%" else tol
                rec[name]["match"] = bool(abs(m - r) <= t)
                ok &= rec[name]["match"]
        rec["all_match"] = ok
        out.append(rec)
    return {"task": task, "files": [{"name": f.name, "sha256": sha256(f)} for f in files],
            "n_seeds": int(R.seed.nunique()), "rows": out}

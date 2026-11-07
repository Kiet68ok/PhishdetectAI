"""Tiện ích dùng chung cho các script thực nghiệm: nạp dữ liệu đã chuẩn bị, đánh giá, ghi kết quả."""
from __future__ import annotations

import json
import os
import time

import numpy as np
import pandas as pd

from .config import CACHE, CFG, DATA_PROC, RESULTS
from .features import load_store, text_of
from .metrics import binary_metrics, brier, ece, tpr_at_fpr
from .pipeline import ALPHAS, Data

RAW = RESULTS / "raw"
RAW.mkdir(parents=True, exist_ok=True)


def set_threads():
    n = str(CFG["num_threads"])
    for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ.setdefault(k, n)


def load_data() -> tuple[Data, np.ndarray, np.ndarray, np.ndarray]:
    """Trả về (Data trên toàn bộ email, MinHash, vị trí tập chính (nhãn 0/1), vị trí spam phụ trợ)."""
    df = pd.read_parquet(DATA_PROC / "emails.parquet")
    store = load_store(CACHE / "features")
    E = np.load(CACHE / "bert_emb.npy")
    H = np.load(CACHE / "minhash.npy")
    texts = [text_of(r) for r in df[["subject", "body_text"]].to_dict("records")]
    D = Data(df=df, store=store, E=E, texts=texts)
    main = np.where(df.label_binary.values >= 0)[0]
    aux = np.where(df.label_binary.values < 0)[0]
    return D, H, main, aux


def to_global(split: dict, pos: np.ndarray) -> dict:
    return {k: np.sort(pos[v]) for k, v in split.items()}


def evaluate(y, p, yhat_main, yhat_strict=None, yhat_by_alpha: dict | None = None) -> dict:
    """Chỉ số phân loại tại điểm vận hành chính + chỉ số không phụ thuộc ngưỡng + hiệu chỉnh
    + FPR/TPR tại ngưỡng chặt + FPR thực tế tại từng alpha (kiểm chứng Mệnh đề 1)."""
    y, p = np.asarray(y), np.asarray(p, float)
    out = binary_metrics(y, yhat_main)
    if len(np.unique(y)) > 1:
        from sklearn.metrics import average_precision_score, roc_auc_score
        out.update({"roc_auc": roc_auc_score(y, p), "pr_auc": average_precision_score(y, p),
                    "tpr@fpr0.1%": tpr_at_fpr(y, p, 0.001), "tpr@fpr1%": tpr_at_fpr(y, p, 0.01)})
    out.update({"brier": brier(y, p), "ece": ece(y, p)})
    if yhat_strict is not None:
        bs = binary_metrics(y, yhat_strict)
        out.update({"fpr_strict": bs["fpr"], "recall_strict": bs["recall"], "f1_strict": bs["f1"]})
    for a, yh in (yhat_by_alpha or {}).items():
        yh = np.asarray(yh)
        out[f"fpr@alpha={a}"] = float(yh[y == 0].mean()) if (y == 0).any() else np.nan
        out[f"tpr@alpha={a}"] = float(yh[y == 1].mean()) if (y == 1).any() else np.nan
    return out


def by_threshold(p, thr: dict) -> dict:
    return {a: (np.asarray(p) > t).astype(int) for a, t in thr.items()}


def save_json(obj, name):
    with open(RAW / name, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, default=_js)


def _js(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


class Timer:
    def __init__(self, label, log=print):
        self.label, self.log = label, log

    def __enter__(self):
        self.t = time.time()
        return self

    def __exit__(self, *a):
        self.dt = time.time() - self.t
        self.log(f"  [{self.label}] {self.dt:.0f}s")


__all__ = ["ALPHAS", "load_data", "to_global", "evaluate", "by_threshold", "save_json", "Timer", "RAW",
           "set_threads"]

"""Chỉ số đánh giá, bootstrap theo cụm, McNemar + Holm-Bonferroni."""
from __future__ import annotations

import numpy as np
from scipy.stats import binomtest, chi2
from sklearn.metrics import (accuracy_score, average_precision_score, f1_score, matthews_corrcoef,
                             precision_score, recall_score, roc_auc_score, roc_curve)

from .config import CFG


def tpr_at_fpr(y, p, target):
    """TPR lớn nhất đạt được với FPR <= target (theo đường ROC trên tập đánh giá)."""
    fpr, tpr, _ = roc_curve(y, p)
    ok = fpr <= target
    return float(tpr[ok].max()) if ok.any() else 0.0


def ece(y, p, bins=None):
    bins = bins or CFG["ece_bins"]
    y, p = np.asarray(y), np.asarray(p, float)
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1], right=True), 0, bins - 1)
    e = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            e += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(e)


def brier(y, p):
    return float(np.mean((np.asarray(p, float) - np.asarray(y)) ** 2))


def binary_metrics(y, yhat) -> dict:
    y, yhat = np.asarray(y), np.asarray(yhat).astype(int)
    neg, pos = y == 0, y == 1
    return {
        "acc": accuracy_score(y, yhat),
        "precision": precision_score(y, yhat, zero_division=0),
        "recall": recall_score(y, yhat, zero_division=0) if pos.any() else np.nan,
        "f1": f1_score(y, yhat, zero_division=0),
        "mcc": matthews_corrcoef(y, yhat) if len(np.unique(y)) > 1 else np.nan,
        "fpr": float(yhat[neg].mean()) if neg.any() else np.nan,
        "fp": int((yhat[neg] == 1).sum()), "fn": int((yhat[pos] == 0).sum()),
        "n_neg": int(neg.sum()), "n_pos": int(pos.sum()),
    }


def full_metrics(y, p, thr, prefix="") -> dict:
    """Chỉ số phân loại tại ngưỡng thr + chỉ số không phụ thuộc ngưỡng + hiệu chỉnh."""
    y, p = np.asarray(y), np.asarray(p, float)
    out = binary_metrics(y, p > thr)
    if len(np.unique(y)) > 1:
        out.update({"roc_auc": roc_auc_score(y, p), "pr_auc": average_precision_score(y, p),
                    "tpr@fpr0.1%": tpr_at_fpr(y, p, 0.001), "tpr@fpr1%": tpr_at_fpr(y, p, 0.01)})
    out.update({"brier": brier(y, p), "ece": ece(y, p), "threshold": float(thr)})
    return {f"{prefix}{k}": v for k, v in out.items()}


def cluster_bootstrap_ci(y, yhat_or_p, groups, fn, n=None, seed=0, alpha=0.05):
    """CI 95% bằng bootstrap lấy mẫu lại theo cụm chiến dịch."""
    n = n or CFG["n_bootstrap"]
    rng = np.random.RandomState(seed)
    y, v, groups = np.asarray(y), np.asarray(yhat_or_p), np.asarray(groups)
    uniq, inv = np.unique(groups, return_inverse=True)
    members = np.split(np.argsort(inv, kind="stable"), np.cumsum(np.bincount(inv))[:-1])
    vals = []
    for _ in range(n):
        pick = rng.randint(0, len(uniq), len(uniq))
        idx = np.concatenate([members[k] for k in pick])
        try:
            vals.append(fn(y[idx], v[idx]))
        except ValueError:
            continue
    lo, hi = np.nanpercentile(vals, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(lo), float(hi)


def mcnemar(y, pred_a, pred_b) -> dict:
    """McNemar chính xác (binomial) khi số bất đồng nhỏ, ngược lại chi-bình phương có hiệu chỉnh liên tục."""
    y, a, b = np.asarray(y), np.asarray(pred_a).astype(int), np.asarray(pred_b).astype(int)
    ca, cb = a == y, b == y
    n01 = int((ca & ~cb).sum())   # A đúng, B sai
    n10 = int((~ca & cb).sum())   # A sai, B đúng
    if n01 + n10 == 0:
        p = 1.0
    elif n01 + n10 < 25:
        p = binomtest(min(n01, n10), n01 + n10, 0.5).pvalue
    else:
        stat = (abs(n01 - n10) - 1) ** 2 / (n01 + n10)
        p = float(chi2.sf(stat, 1))
    return {"a_right_b_wrong": n01, "a_wrong_b_right": n10, "p_value": float(p)}


def holm(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = np.argsort(pvals)
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * pvals[i])
        adj[i] = min(1.0, running)
    return adj.tolist()


def paired_cluster_bootstrap(y, a, b, groups, fn, n=None, seed=0, alpha=0.05) -> dict:
    """v2: CI 95% của hiệu fn(y, a) - fn(y, b) với bootstrap lấy lại theo cụm chiến dịch (cặp, cùng mẫu).
    Thay cho các p-value McNemar cực nhỏ (giả định email độc lập) làm bằng chứng chính."""
    n = n or CFG["n_bootstrap"]
    rng = np.random.RandomState(seed)
    y, a, b, groups = map(np.asarray, (y, a, b, groups))
    uniq, inv = np.unique(groups, return_inverse=True)
    members = np.split(np.argsort(inv, kind="stable"), np.cumsum(np.bincount(inv))[:-1])
    d0 = fn(y, a) - fn(y, b)
    vals = []
    for _ in range(n):
        idx = np.concatenate([members[k] for k in rng.randint(0, len(uniq), len(uniq))])
        try:
            vals.append(fn(y[idx], a[idx]) - fn(y[idx], b[idx]))
        except ValueError:
            continue
    vals = np.asarray(vals)
    lo, hi = np.nanpercentile(vals, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return {"diff": float(d0), "lo": float(lo), "hi": float(hi), "p_le_0": float(np.mean(vals <= 0))}


def recall_fn(y, yh):
    return float(np.asarray(yh)[np.asarray(y) == 1].mean())


def mcc_fn(y, yh):
    return float(matthews_corrcoef(y, yh))

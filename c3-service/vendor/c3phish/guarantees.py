"""M3 (hiệu chỉnh + ngưỡng conformal) và M4 (chọn ngưỡng cascade theo Learn-then-Test)."""
from __future__ import annotations

import warnings
from math import ceil

import numpy as np
from scipy.stats import beta
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from .config import CFG


class Calibrator:
    """Isotonic nếu mỗi lớp >= min_per_class mẫu, ngược lại Platt scaling (theo báo cáo)."""

    def __init__(self, method="auto"):
        self.method = method

    def fit(self, s, y):
        s, y = np.asarray(s, float), np.asarray(y)
        m = self.method
        if m == "auto":
            m = "isotonic" if min((y == 0).sum(), (y == 1).sum()) >= CFG["min_per_class_isotonic"] else "platt"
        self.used = m
        if m == "isotonic":
            self.f = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0).fit(s, y)
        elif m == "platt":
            self.f = LogisticRegression(C=1e6, max_iter=1000).fit(s.reshape(-1, 1), y)
        else:  # "none"
            self.f = None
        return self

    def __call__(self, s):
        s = np.asarray(s, float)
        if self.used == "isotonic":
            # Isotonic cho hàm bậc thang -> nhiều email cùng một giá trị p (đặc biệt p = 1). Phá hòa tất định
            # theo điểm thô: cộng một số hạng tăng ngặt cỡ 1e-6. Thứ hạng khi đó trùng với điểm thô, ngưỡng
            # conformal vẫn hợp lệ (Mệnh đề 1 cho phép phá hòa), ECE/Brier thay đổi không đáng kể.
            z = 1 / (1 + np.exp(-np.clip(s, -50, 50)))
            return np.clip(self.f.predict(s), 0, 1) * (1 - 1e-6) + 1e-6 * z
        if self.used == "platt":
            return self.f.predict_proba(s.reshape(-1, 1))[:, 1]
        return 1 / (1 + np.exp(-s))  # "none": sigmoid của logit thô (không hiệu chỉnh)


def conformal_threshold(legit_scores, alpha: float) -> float:
    """t_alpha sao cho E[FPR] <= alpha (Mệnh đề 1). Quy tắc: Phishing nếu p > t_alpha."""
    s = np.sort(np.asarray(legit_scores, float))
    n = len(s)
    k = ceil((n + 1) * (1 - alpha))
    if k > n:
        # Không đủ mẫu: ngưỡng conformal đúng là +vô cùng (không bao giờ gán Phishing) - vẫn thỏa FPR <= alpha
        warnings.warn(f"conformal: cần >= {ceil(1 / alpha) - 1} email hợp lệ cho alpha={alpha}, chỉ có {n}; t=+inf")
        return float("inf")
    return float(s[k - 1])


def clopper_pearson_upper(d: int, m: int, conf: float) -> float:
    if m == 0 or d == m:
        return 1.0
    return float(beta.ppf(conf, d + 1, m - d))


def default_grid():
    return [(lo, hi) for lo in CFG["tau_low_grid"] for hi in CFG["tau_high_grid"] if lo <= hi]


def ltt_select(p1, p2, t1, t2, y=None, eps=None, eps0=None, delta=None, grid=None):
    """Learn-then-Test cho (tau_low, tau_high), tối đa tỷ lệ thoát sớm r.

    Rủi ro 1 (độ trung thành, Mệnh đề 2): tỷ lệ bất đồng y1 != y2 trong các email thoát sớm <= eps.
    Rủi ro 2 (v2, kiểm soát FPR của chính cascade): tỷ lệ email HỢP LỆ vừa thoát sớm vừa bị tầng 1 gán
    phishing trong khi mô hình đầy đủ gán hợp lệ, tính trên mọi email hợp lệ, <= eps0.
    Mỗi cấu hình phải qua cả hai kiểm định; hiệu chỉnh Bonferroni trên 2|G| giả thuyết.
    Trả về (best, best_rate, bảng chi tiết); best=None -> tắt cascade (luôn chạy tầng 2)."""
    eps = CFG["cascade_eps"] if eps is None else eps
    eps0 = CFG["cascade_eps0"] if eps0 is None else eps0
    delta = CFG["cascade_delta"] if delta is None else delta
    grid = grid or default_grid()
    p1, p2 = np.asarray(p1), np.asarray(p2)
    y1, y2 = p1 > t1, p2 > t2
    legit = np.ones(len(p1), bool) if y is None else (np.asarray(y) == 0)
    n0 = int(legit.sum())
    n_tests = len(grid) * (2 if y is not None else 1)
    conf = 1 - delta / n_tests
    rows, best, best_rate = [], None, -1.0
    for lo, hi in grid:
        ex = (p1 <= lo) | (p1 >= hi)
        m = int(ex.sum())
        d = int((y1[ex] != y2[ex]).sum())
        U = clopper_pearson_upper(d, m, conf)
        d0 = int((ex & legit & y1 & ~y2).sum())
        U0 = clopper_pearson_upper(d0, n0, conf) if y is not None else 0.0
        rate = m / len(p1)
        ok = (U <= eps) and (U0 <= eps0)
        rows.append(dict(tau_low=lo, tau_high=hi, m=m, d=d, exit_rate=rate, U=U, d0=d0, n0=n0, U0=U0,
                         accepted=ok))
        if ok and rate > best_rate:
            best, best_rate = (lo, hi), rate
    return best, max(best_rate, 0.0), rows


def three_zone(p, t_strict, t_loose):
    """0 = Hợp lệ, 1 = Nghi ngờ, 2 = Phishing."""
    p = np.asarray(p)
    return np.where(p > t_strict, 2, np.where(p > t_loose, 1, 0))

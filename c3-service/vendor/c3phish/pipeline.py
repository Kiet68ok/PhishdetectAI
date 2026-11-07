"""Huấn luyện C3-Phish (Thuật toán C3-Phish-Train) và các baseline B0/B0-G/B1/B2/B3.

Mọi đặc trưng không phụ thuộc seed được tính trước (xem prepare_data.py) và truy cập theo chỉ số;
TF-IDF luôn được fit trên đúng tập train của từng lần chạy/fold để tránh rò rỉ.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import scipy.sparse as sp
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold
from xgboost import XGBClassifier

from .config import CFG
from .guarantees import Calibrator, conformal_threshold, ltt_select
from .metrics import tpr_at_fpr
from .text_models import T1Model, T2Head, logit

ALPHAS = [0.001, 0.005, 0.01, 0.02, 0.05]


@dataclass
class Data:
    df: pd.DataFrame
    store: dict
    E: np.ndarray            # embedding DistilBERT (float16)
    texts: list
    y: np.ndarray = field(init=False)
    groups: np.ndarray = field(init=False)
    h_u: np.ndarray = field(init=False)
    h_h: np.ndarray = field(init=False)
    n_url: np.ndarray = field(init=False)
    ft_full: np.ndarray | None = None   # v2: logit DistilBERT fine-tune (mô hình đầy đủ) cho mọi dòng
    ft_oof: np.ndarray | None = None    # v2: logit out-of-fold cho các dòng train

    def __post_init__(self):
        self.y = self.df.label_binary.values.astype(int)
        self.groups = self.df.campaign_id.values
        self.h_u = self.df.has_url.values.astype(int)
        self.h_h = self.df.has_header.values.astype(int)
        self.n_url = self.df.n_urls.values.astype(float)

    def X_U(self, idx):
        return sp.hstack([sp.csr_matrix(self.store["X_url"][idx]), self.store["X_uhash"][idx]]).tocsr()

    def X_H(self, idx, zero_fill=False):
        X = np.hstack([self.store["X_hdr"][idx], self.store["X_body"][idx]])
        return np.nan_to_num(X, nan=0.0) if zero_fill else X

    def X_Hb(self, idx, zero_fill=False):
        X = self.store["X_body"][idx]
        return np.nan_to_num(X, nan=0.0) if zero_fill else X

    def T(self, idx):
        return [self.texts[i] for i in idx]


def _spw(y):
    return float((y == 0).sum()) / max(1.0, float((y == 1).sum()))


# ----------------------------------------------------------------------------- các bộ học kênh
class ChanU:
    """Kênh URL: XGBoost trên đặc trưng từ vựng/cấu trúc + char n-gram băm."""
    name = "U"

    def __init__(self, seed):
        self.seed = seed

    def fit(self, D, idx):
        y = D.y[idx]
        self.m = XGBClassifier(**CFG["xgb_url"], scale_pos_weight=_spw(y), random_state=self.seed,
                               eval_metric="logloss", verbosity=0)
        self.m.fit(D.X_U(idx), y)
        return self

    def logit(self, D, idx):
        return self.m.predict(D.X_U(idx), output_margin=True).astype(float)


class ChanH:
    """Kênh header + cấu trúc body: Random Forest (hỗ trợ NaN)."""
    name = "H"

    def __init__(self, seed, body_only=False, zero_fill=False):
        self.seed, self.body_only, self.zero_fill = seed, body_only, zero_fill

    def _X(self, D, idx):
        return D.X_Hb(idx, self.zero_fill) if self.body_only else D.X_H(idx, self.zero_fill)

    def fit(self, D, idx):
        self.m = RandomForestClassifier(**CFG["rf_header"], class_weight="balanced_subsample",
                                        random_state=self.seed)
        self.m.fit(self._X(D, idx), D.y[idx])
        return self

    def logit(self, D, idx):
        return logit(self.m.predict_proba(self._X(D, idx))[:, 1])


class ChanT1:
    name = "T1"

    def __init__(self, seed):
        self.seed = seed

    def fit(self, D, idx):
        self.m = T1Model(self.seed).fit(D.T(idx), D.y[idx])
        return self

    def logit(self, D, idx):
        return self.m.logit(D.T(idx))


class ChanT2FT:
    """v2: kênh T2 dùng logit của DistilBERT fine-tune đã tính sẵn trên GPU (fine_tune.py)."""
    name = "T2ft"

    def logit(self, D, idx):
        z = D.ft_full[idx].astype(float)
        assert not np.isnan(z).any(), "thiếu logit fine-tune"
        return z


class ChanT2:
    name = "T2"

    def __init__(self, seed):
        self.seed = seed

    def fit(self, D, idx):
        self.m = T2Head(self.seed).fit(D.E[idx], D.y[idx])
        return self

    def logit(self, D, idx):
        return self.m.logit(D.E[idx])


def _t1_job(texts_tr, y_tr, texts_va, seed):
    m = T1Model(seed).fit(texts_tr, y_tr)
    return m.logit(texts_va) if texts_va is not None else m


def oof_t1_parallel(D, idx, seed, K=None, log=None):
    """OOF cho kênh T1 với 5 fold + fit đầy đủ chạy song song (TF-IDF/LinearSVC là đơn luồng)."""
    from joblib import Parallel, delayed
    K = K or CFG["oof_folds"]
    t0 = time.time()
    sgkf = StratifiedGroupKFold(n_splits=K, shuffle=True, random_state=seed)
    folds = list(sgkf.split(np.zeros(len(idx)), D.y[idx], D.groups[idx]))
    jobs = [delayed(_t1_job)(D.T(idx[tr]), D.y[idx[tr]], D.T(idx[va]), seed) for tr, va in folds]
    jobs.append(delayed(_t1_job)(D.T(idx), D.y[idx], None, seed))
    res = Parallel(n_jobs=min(len(jobs), CFG.get("t1_jobs", 6)), backend="loky")(jobs)
    oof = np.zeros(len(idx))
    for (tr, va), z in zip(folds, res[:-1]):
        oof[va] = z
    full = ChanT1(seed)
    full.m = res[-1]
    if log:
        log(f"    kênh T1: {len(idx)} mẫu, {time.time() - t0:.0f}s (song song)")
    return oof, full


def oof_and_fit(make, D, idx, seed, K=None, log=None):
    """Dự đoán out-of-fold (K fold theo nhóm chiến dịch) + mô hình fit trên toàn bộ idx."""
    K = K or CFG["oof_folds"]
    oof = np.zeros(len(idx))
    sgkf = StratifiedGroupKFold(n_splits=K, shuffle=True, random_state=seed)
    t0 = time.time()
    for tr, va in sgkf.split(np.zeros(len(idx)), D.y[idx], D.groups[idx]):
        oof[va] = make().fit(D, idx[tr]).logit(D, idx[va])
    full = make().fit(D, idx)
    if log:
        log(f"    kênh {full.name}{'' if not getattr(full, 'body_only', False) else 'body'}: "
            f"{len(idx)} mẫu, {time.time() - t0:.0f}s")
    return oof, full


# ----------------------------------------------------------------------------- M2: meta-learner
def meta_matrix(z: dict, h_u, h_h, n_url, use_t2: bool, channel_aware: bool) -> np.ndarray:
    """m(x) = [z_T1, h_u z_U, h_u, h_h z_H, h_h, log(1+n_url), z_Hbody] (+ z_T2 cho tầng 2).
    channel_aware=False (ablation): bỏ chỉ báo kênh, z_U/z_H lấy từ bộ học huấn luyện trên dữ liệu điền 0."""
    if channel_aware:
        cols = [z["T1"], h_u * z["U"], h_u, h_h * z["H"], h_h, np.log1p(n_url), z["Hb"]]
    else:
        cols = [z["T1"], z["U"], z["H"], np.log1p(n_url), z["Hb"]]
    if use_t2:
        cols.append(z["T2"])
    return np.column_stack(cols).astype(float)


META_NAMES_AWARE = ["z_T1", "h_u*z_U", "h_u", "h_h*z_H", "h_h", "log1p(n_url)", "z_Hbody"]


class C3Model:
    """Toàn bộ C3-Phish sau khi huấn luyện (tầng 1, tầng 2, hiệu chỉnh, ngưỡng, cascade)."""

    def __init__(self, seed=0, channel_aware=True, calib="auto", use_header=True, t2="frozen", fit_t2=True):
        """v2: use_header=False tắt kênh H (kiểm tra nhiễu nguồn); t2='ft' dùng DistilBERT fine-tune làm kênh T2;
        fit_t2=False bỏ tầng 2 (stress test chỉ dùng tầng 1)."""
        self.seed, self.channel_aware, self.calib = seed, channel_aware, calib
        self.use_header, self.t2, self.fit_t2 = use_header, t2, fit_t2
        self.timing = {}
        self.tau_by_alpha, self.ltt_by_alpha, self.exit_rate_val_by_alpha = {}, {}, {}

    # ---- huấn luyện kênh + meta
    def fit(self, D: Data, tr: np.ndarray, log=print):
        s, aware = self.seed, self.channel_aware
        tr = np.sort(tr)
        t0 = time.time()
        tr_u = tr[D.h_u[tr] == 1] if aware else tr
        tr_h = tr[D.h_h[tr] == 1] if aware else tr
        z = {}
        oof_u, self.fU = oof_and_fit(lambda: ChanU(s), D, tr_u, s, log=log)
        z["U"] = np.zeros(len(tr))
        z["U"][np.searchsorted(tr, tr_u)] = oof_u
        if self.use_header and len(np.unique(D.y[tr_h])) > 1:
            oof_h, self.fH = oof_and_fit(lambda: ChanH(s, zero_fill=not aware), D, tr_h, s, log=log)
            z["H"] = np.zeros(len(tr))
            z["H"][np.searchsorted(tr, tr_h)] = oof_h
        else:  # không có đủ hai lớp trong nhóm có header (vd. một số fold LOSO)
            self.fH, z["H"] = None, np.zeros(len(tr))
        z["Hb"], self.fHb = oof_and_fit(lambda: ChanH(s, body_only=True, zero_fill=not aware), D, tr, s, log=log)
        z["T1"], self.fT1 = oof_t1_parallel(D, tr, s, log=log)
        if not self.fit_t2:
            z["T2"], self.fT2 = np.zeros(len(tr)), None
        elif self.t2 == "ft":
            z["T2"], self.fT2 = D.ft_oof[tr].astype(float), ChanT2FT()
            assert not np.isnan(z["T2"]).any(), "thiếu logit OOF fine-tune cho train"
        else:
            z["T2"], self.fT2 = oof_and_fit(lambda: ChanT2(s), D, tr, s, log=log)
        self.z_oof = z
        hu, hh = D.h_u[tr], D.h_h[tr]
        if self.fH is None:
            hh = np.zeros_like(hh)
        M1 = meta_matrix(z, hu, hh, D.n_url[tr], False, aware)
        M2 = meta_matrix(z, hu, hh, D.n_url[tr], True, aware)
        self.g1 = LogisticRegression(C=1.0, max_iter=2000).fit(M1, D.y[tr])
        self.g2 = LogisticRegression(C=1.0, max_iter=2000).fit(M2, D.y[tr])
        self.tr_idx = tr
        self.timing["fit_s"] = time.time() - t0
        return self

    def variant(self, D: Data, use_header=None, t2=None):
        """v2: biến thể dùng lại các bộ học kênh đã huấn luyện, chỉ khớp lại meta-learner (tầng 1/2 độc lập
        với nhau). use_header=False: bỏ kênh H; t2='ft': thay kênh T2 bằng DistilBERT fine-tune."""
        import copy as _copy
        v = _copy.copy(self)
        v.z_oof = dict(self.z_oof)
        v.tau_by_alpha, v.ltt_by_alpha, v.exit_rate_val_by_alpha = {}, {}, {}
        tr = self.tr_idx
        if use_header is False:
            v.use_header, v.fH = False, None
            v.z_oof["H"] = np.zeros(len(tr))
        if t2 == "ft":
            v.t2, v.fT2 = "ft", ChanT2FT()
            v.z_oof["T2"] = D.ft_oof[tr].astype(float)
            assert not np.isnan(v.z_oof["T2"]).any()
        hu, hh = D.h_u[tr], D.h_h[tr] if v.fH is not None else np.zeros(len(tr), int)
        M1 = meta_matrix(v.z_oof, hu, hh, D.n_url[tr], False, v.channel_aware)
        M2 = meta_matrix(v.z_oof, hu, hh, D.n_url[tr], True, v.channel_aware)
        v.g1 = LogisticRegression(C=1.0, max_iter=2000).fit(M1, D.y[tr])
        v.g2 = LogisticRegression(C=1.0, max_iter=2000).fit(M2, D.y[tr])
        return v

    # ---- điểm kênh cho tập bất kỳ
    def channel_logits(self, D: Data, idx, t2: bool = True) -> dict:
        z = {"U": np.zeros(len(idx)), "H": np.zeros(len(idx))}
        if self.channel_aware:
            iu = np.where(D.h_u[idx] == 1)[0]
            if len(iu):
                z["U"][iu] = self.fU.logit(D, idx[iu])
            ih = np.where(D.h_h[idx] == 1)[0]
            if len(ih) and self.fH is not None:
                z["H"][ih] = self.fH.logit(D, idx[ih])
        else:
            z["U"] = self.fU.logit(D, idx)
            z["H"] = self.fH.logit(D, idx) if self.fH is not None else np.zeros(len(idx))
        z["Hb"] = self.fHb.logit(D, idx)
        z["T1"] = self.fT1.logit(D, idx)
        if t2:
            z["T2"] = self.fT2.logit(D, idx) if self.fT2 is not None else np.zeros(len(idx))
        return z

    # ---- suy luận tách tầng (dùng cho đo độ trễ / API): tầng 1 không cần embedding BERT
    def stage1(self, D: Data, idx):
        z = self.channel_logits(D, idx, t2=False)
        hh = D.h_h[idx] if self.fH is not None else np.zeros(len(idx), int)
        M1 = meta_matrix(z, D.h_u[idx], hh, D.n_url[idx], False, self.channel_aware)
        return self.cal1(self.g1.decision_function(M1)), z

    def stage2(self, D: Data, idx, z):
        z = dict(z)
        z["T2"] = self.fT2.logit(D, idx) if self.fT2 is not None else np.zeros(len(idx))
        hh = D.h_h[idx] if self.fH is not None else np.zeros(len(idx), int)
        M2 = meta_matrix(z, D.h_u[idx], hh, D.n_url[idx], True, self.channel_aware)
        return self.cal2(self.g2.decision_function(M2))

    def raw_scores(self, D: Data, idx) -> dict:
        """Logit meta tầng 1 (s1), tầng 2 (s2) và logit T1 riêng (cho B1)."""
        z = self.channel_logits(D, idx)
        hh = D.h_h[idx] if self.fH is not None else np.zeros(len(idx), int)
        M1 = meta_matrix(z, D.h_u[idx], hh, D.n_url[idx], False, self.channel_aware)
        M2 = meta_matrix(z, D.h_u[idx], hh, D.n_url[idx], True, self.channel_aware)
        return {"s1": self.g1.decision_function(M1), "s2": self.g2.decision_function(M2), "z": z, "M1": M1}

    # ---- M3: hiệu chỉnh + ngưỡng conformal
    def calibrate(self, D: Data, cal: np.ndarray):
        r = self.raw_scores(D, cal)
        y = D.y[cal]
        self.cal1 = Calibrator(self.calib).fit(r["s1"], y)
        self.cal2 = Calibrator(self.calib).fit(r["s2"], y)
        self.calT1 = Calibrator(self.calib).fit(r["z"]["T1"], y)
        p1, p2, pT1 = self.cal1(r["s1"]), self.cal2(r["s2"]), self.calT1(r["z"]["T1"])
        leg = y == 0
        self.thr = {name: {a: conformal_threshold(p[leg], a) for a in ALPHAS}
                    for name, p in (("p1", p1), ("p2", p2), ("pT1", pT1))}
        return self

    def probs(self, D: Data, idx) -> dict:
        r = self.raw_scores(D, idx)
        return {"p1": self.cal1(r["s1"]), "p2": self.cal2(r["s2"]), "pT1": self.calT1(r["z"]["T1"]),
                "s1": r["s1"], "s2": r["s2"], "z": r["z"]}

    # ---- M4: chọn ngưỡng cascade (v2: riêng cho từng alpha, có ràng buộc FPR của cascade)
    def select_cascade(self, D: Data, v_casc: np.ndarray, alphas=None):
        P = self.probs(D, v_casc)
        y = D.y[v_casc]
        for a in alphas or CFG["cascade_alphas"]:
            tau, r, tab = ltt_select(P["p1"], P["p2"], self.thr["p1"][a], self.thr["p2"][a], y=y)
            self.tau_by_alpha[a], self.exit_rate_val_by_alpha[a], self.ltt_by_alpha[a] = tau, r, tab
        am = CFG["alpha_main"]
        self.tau, self.exit_rate_val, self.ltt_table = (self.tau_by_alpha[am], self.exit_rate_val_by_alpha[am],
                                                        self.ltt_by_alpha[am])
        return self

    def tau_for(self, a):
        """tau dùng cho mức alpha: tau riêng nếu đã chọn, ngược lại tau của alpha gần nhất trong cascade_alphas."""
        if a in self.tau_by_alpha:
            return self.tau_by_alpha[a]
        if not self.tau_by_alpha:
            return self.tau
        near = min(self.tau_by_alpha, key=lambda b: abs(np.log(b) - np.log(a)))
        return self.tau_by_alpha[near]

    def cascade(self, P: dict, alpha=None, tau="auto"):
        """Kết hợp điểm theo quy tắc cascade. Trả về (điểm cuối, nhãn, mặt nạ thoát sớm)."""
        a = alpha or CFG["alpha_main"]
        tau = self.tau_for(a) if isinstance(tau, str) else tau
        p1, p2 = P["p1"], P["p2"]
        if tau is None:  # A rỗng -> luôn chạy tầng 2
            ex = np.zeros(len(p1), bool)
        else:
            ex = (p1 <= tau[0]) | (p1 >= tau[1])
        p = np.where(ex, p1, p2)
        yhat = np.where(ex, p1 > self.thr["p1"][a], p2 > self.thr["p2"][a])
        return p, yhat.astype(int), ex


# ----------------------------------------------------------------------------- B0 (Connolly & Atlam)
class B0Model:
    """Stacking RF + XGBoost trên 22 đặc trưng thủ công (28 cột sau one-hot), meta Logistic Regression
    trên xác suất của hai bộ học cơ sở. Siêu tham số mặc định (bài gốc không nêu)."""

    def __init__(self, seed=0):
        self.seed = seed

    def _bases(self):
        return (RandomForestClassifier(n_jobs=16, random_state=self.seed),
                XGBClassifier(random_state=self.seed, n_jobs=16, verbosity=0, eval_metric="logloss"))

    def _P(self, X):
        return np.column_stack([self.rf.predict_proba(X)[:, 1], self.xgb.predict_proba(X)[:, 1]])

    def fit_oof(self, D: Data, tr: np.ndarray):
        """Dùng dưới giao thức M0 (B0-G): meta học trên dự đoán OOF theo nhóm."""
        X, y = D.store["X_b0"], D.y
        oof = np.zeros((len(tr), 2))
        sgkf = StratifiedGroupKFold(n_splits=CFG["oof_folds"], shuffle=True, random_state=self.seed)
        for a, b in sgkf.split(np.zeros(len(tr)), y[tr], D.groups[tr]):
            rf, xg = self._bases()
            rf.fit(X[tr[a]], y[tr[a]]), xg.fit(X[tr[a]], y[tr[a]])
            oof[b] = np.column_stack([rf.predict_proba(X[tr[b]])[:, 1], xg.predict_proba(X[tr[b]])[:, 1]])
        self.rf, self.xgb = self._bases()
        self.rf.fit(X[tr], y[tr]), self.xgb.fit(X[tr], y[tr])
        self.meta = LogisticRegression(max_iter=1000).fit(oof, y[tr])
        return self

    def fit_holdout(self, D: Data, tr, meta_tr):
        """Giao thức gốc: base học trên 65%, meta học trên dự đoán ở 70% của phần 35% còn lại."""
        X, y = D.store["X_b0"], D.y
        self.rf, self.xgb = self._bases()
        self.rf.fit(X[tr], y[tr]), self.xgb.fit(X[tr], y[tr])
        self.meta = LogisticRegression(max_iter=1000).fit(self._P(X[meta_tr]), y[meta_tr])
        return self

    def proba(self, D: Data, idx):
        return self.meta.predict_proba(self._P(D.store["X_b0"][idx]))[:, 1]

    def base_proba(self, D: Data, idx):
        return self._P(D.store["X_b0"][idx])


# ----------------------------------------------------------------------------- B3: early fusion
class B3Model:
    """Early fusion [x_text || x_url] + XGBoost (phương án fusion trong báo cáo gốc của nhóm)."""

    def __init__(self, seed=0):
        self.seed = seed

    FOLD = 2 ** 14   # gộp cột băm URL 2^18 -> 2^14 (cộng theo modulo) để XGBoost khả thi trên CPU

    def _X(self, D, idx):
        U = D.store["X_uhash"][idx].tocoo()
        U = sp.csr_matrix((U.data, (U.row, U.col % self.FOLD)), shape=(len(idx), self.FOLD))
        return sp.hstack([self.vec.transform(D.T(idx)), sp.csr_matrix(D.store["X_url"][idx]), U]).tocsr()

    def fit(self, D: Data, tr):
        kw = dict(CFG["tfidf"])
        kw["max_features"] = 20000   # giới hạn để XGBoost khả thi về bộ nhớ trên CPU
        self.vec = TfidfVectorizer(**kw, dtype=np.float32).fit(D.T(tr))
        y = D.y[tr]
        self.m = XGBClassifier(n_estimators=300, max_depth=6, learning_rate=0.1, subsample=0.9,
                               colsample_bytree=0.5, tree_method="hist", max_bin=64, n_jobs=16,
                               scale_pos_weight=_spw(y), random_state=self.seed, verbosity=0)
        self.m.fit(self._X(D, tr), y)
        return self

    def proba(self, D: Data, idx):
        return self.m.predict_proba(self._X(D, idx))[:, 1]


def select_stage1(D: Data, v_sel, cand: dict[str, np.ndarray]) -> tuple[str, dict]:
    """Chọn cấu hình tầng 1 tốt nhất trên V_sel theo TPR@FPR=1% (có B0-G trong tập ứng viên)."""
    y = D.y[v_sel]
    scores = {k: tpr_at_fpr(y, p, 0.01) for k, p in cand.items()}
    best = max(scores, key=lambda k: (scores[k], k.startswith("C3")))
    return best, scores

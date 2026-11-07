"""Suy luận C3-Phish trên email mới (Thuật toán C3-Phish-Predict): parse -> đặc trưng -> tầng 1 ->
(tầng 2 nếu cần) -> ngưỡng conformal 3 vùng -> giải thích theo kênh.

Dùng cho: đo độ trễ (run_latency.py), đánh giá OOD-AI và làm API cho Web App (O5).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import CFG
from .features import build_feature_store, text_of
from .guarantees import three_zone
from .pipeline import META_NAMES_AWARE, C3Model, Data, meta_matrix


def records_to_data(recs: list[dict], E: np.ndarray | None = None) -> Data:
    df = pd.DataFrame(recs)
    if "label_binary" not in df:
        df["label_binary"] = -1
    if "campaign_id" not in df:
        df["campaign_id"] = np.arange(len(df))
    store = build_feature_store(df)
    texts = [text_of(r) for r in recs]
    if E is None:
        E = np.zeros((len(df), 768), dtype=np.float32)
    return Data(df=df, store=store, E=E, texts=texts)


class C3Predictor:
    """mode: 't1' (chỉ tầng 1), 'full' (luôn chạy tầng 2), 'casc' (cascade M4)."""

    def __init__(self, c3: C3Model, encoder=None, mode="casc"):
        self.c3, self.enc, self.mode = c3, encoder, mode
        a_s, a_l = CFG["alpha_strict"], CFG["alpha_loose"]
        self.a_main = CFG["alpha_main"]
        self.t_strict = {"p1": c3.thr["p1"][a_s], "p2": c3.thr["p2"][a_s]}
        self.t_loose = {"p1": c3.thr["p1"][a_l], "p2": c3.thr["p2"][a_l]}

    def predict(self, recs: list[dict], explain=False) -> list[dict]:
        c3 = self.c3
        D = records_to_data(recs)
        idx = np.arange(len(recs))
        p1, z = c3.stage1(D, idx)
        p = p1.copy()
        stage = np.ones(len(recs), int)
        if self.mode == "full":
            need = np.ones(len(recs), bool)
        elif self.mode == "casc" and c3.tau is not None:  # tau của alpha chính
            need = (p1 > c3.tau[0]) & (p1 < c3.tau[1])
        elif self.mode == "casc":
            need = np.ones(len(recs), bool)  # tập chấp nhận rỗng -> luôn chạy tầng 2
        else:
            need = np.zeros(len(recs), bool)
        if need.any():
            sub = idx[need]
            if getattr(c3, "t2", "frozen") == "ft":
                D.ft_full = np.zeros(len(recs), dtype=np.float32)
                D.ft_full[sub] = self.enc.logits([D.texts[i] for i in sub])
            else:
                D.E[sub] = self.enc.encode([D.texts[i] for i in sub])
            p[sub] = c3.stage2(D, sub, {k: v[sub] for k, v in z.items()})
            stage[sub] = 2
        out = []
        for i in idx:
            key = "p2" if stage[i] == 2 else "p1"
            zone = int(three_zone([p[i]], self.t_strict[key], self.t_loose[key])[0])
            r = {"p_phishing": float(p[i]), "stage": int(stage[i]),
                 "label": ["Hợp lệ", "Nghi ngờ", "Phishing"][zone],
                 "is_phishing@alpha_main": bool(p[i] > c3.thr[key][self.a_main])}
            if explain:
                r["channel_contrib"] = channel_contributions(c3, z, D, i)
            out.append(r)
        return out


def channel_contributions(c3: C3Model, z: dict, D: Data, i: int) -> dict:
    """M5 mức kênh: w_j * m_j(x) của meta-learner tầng 1 gom theo kênh URL / Header / Văn bản / Cấu trúc."""
    hh = D.h_h[[i]] if c3.fH is not None else np.zeros(1, int)
    M = meta_matrix({k: v[[i]] for k, v in z.items()}, D.h_u[[i]], hh, D.n_url[[i]], False, c3.channel_aware)[0]
    w = c3.g1.coef_.ravel()
    c = dict(zip(META_NAMES_AWARE, (w * M).tolist()))
    return {"URL": c["h_u*z_U"] + c["h_u"] + c["log1p(n_url)"], "Header": c["h_h*z_H"] + c["h_h"],
            "Text": c["z_T1"], "BodyStructure": c["z_Hbody"], "intercept": float(c3.g1.intercept_[0])}

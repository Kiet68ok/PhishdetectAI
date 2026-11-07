"""Lõi suy luận cho web app C3-Phish (CPU).

Chính sách quyết định (đúng với các đảm bảo trong bài):
  * alpha_main = 1%   : quyết định bằng cascade với tau đã được Learn-then-Test chứng nhận cho alpha = 1%.
  * alpha_strict = 0,1%: ở mức này LTT không chứng nhận cấu hình nào (tau = None), nên quyết định "cách ly" luôn do
    mô hình đầy đủ (tầng 2) đưa ra. Vì ngưỡng chặt cao hơn ngưỡng 1%, chỉ cần chạy tầng 2 cho email đã bị gắn cờ ở
    mức 1% (email hợp lệ ở 1% theo mô hình đầy đủ chắc chắn hợp lệ ở 0,1%).
  * Ba vùng: Hợp lệ (không bị gắn cờ ở 1%), Nghi ngờ (gắn cờ ở 1% nhưng không ở 0,1%), Độc hại (gắn cờ ở 0,1%).
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import joblib  # noqa: E402
import xgboost as xgb  # noqa: E402

from c3phish.features import URL_FEATURE_NAMES  # noqa: E402
from c3phish.guarantees import conformal_threshold  # noqa: E402
from c3phish.io_parse import build_record, parse_raw_message  # noqa: E402
from c3phish.predictor import channel_contributions, records_to_data  # noqa: E402

MODEL_DIR = Path(os.environ.get("C3_MODEL_DIR", ROOT / "models"))
THREADS = int(os.environ.get("C3_THREADS", "8"))
A_MAIN, A_STRICT = 0.01, 0.001
ZONES = ["Hợp lệ", "Nghi ngờ", "Độc hại"]


def _single_thread(c3):
    for ch in (c3.fU, c3.fH, c3.fHb):
        if ch is not None:
            ch.m.set_params(n_jobs=1)


class Engine:
    """Giữ hai mô hình: 'c3-ft' (C3-FT-Casc, mặc định) và 'c3' (C3-Casc, DistilBERT đóng băng)."""

    def __init__(self):
        import torch
        torch.set_num_threads(THREADS)
        from c3phish.text_models import BertEncoder, FTEncoder
        pk = joblib.load(MODEL_DIR / "seed0_models.joblib")
        self.split = pk["split"]
        c3 = pk["c3"]
        c3ft = joblib.load(MODEL_DIR / "seed0_c3ft.joblib")["c3ft"]
        for m in (c3, c3ft):
            _single_thread(m)
        bert_path = MODEL_DIR / "distilbert-base-uncased"
        self.models = {
            "c3-ft": {"m": c3ft, "enc": FTEncoder(MODEL_DIR / "ft_distilbert_seed0", threads=THREADS),
                      "label": "C3-FT-Casc (DistilBERT fine-tune ở tầng 2)"},
            "c3": {"m": c3, "enc": BertEncoder(str(bert_path) if bert_path.exists() else None, threads=THREADS),
                   "label": "C3-Casc (DistilBERT đóng băng ở tầng 2)"},
        }
        self.text_w, self.text_names = c3.fT1.m.linear_weights()   # hai mô hình dùng chung kênh T1
        self.overrides: dict = {}      # ngưỡng hiệu chỉnh lại theo mô hình (None = ngưỡng gốc)
        self.lock = threading.Lock()

    # ------------------------------------------------------------------ ngưỡng
    def thresholds(self, key):
        m = self.models[key]["m"]
        o = self.overrides.get(key)
        thr = o["thr"] if o else m.thr
        return {s: {A_MAIN: float(thr[s][A_MAIN]), A_STRICT: float(thr[s][A_STRICT])} for s in ("p1", "p2")}

    def info(self):
        out = {}
        for k, v in self.models.items():
            m = v["m"]
            out[k] = {"label": v["label"], "tau": {str(a): m.tau_for(a) for a in (A_MAIN, A_STRICT)},
                      "thresholds": {s: {str(a): t for a, t in d.items()} for s, d in self.thresholds(k).items()},
                      "recalibrated": self.overrides.get(k, {}).get("meta")}
        return out

    # ------------------------------------------------------------------ đầu vào
    @staticmethod
    def record_from_raw(raw: bytes, i=0):
        r = parse_raw_message(raw, email_id=f"in{i}", source="api", subsource="api", label_original="?",
                              label_binary=-1)
        if r is None:
            raise ValueError("Không parse được email (định dạng RFC 822).")
        return r

    @staticmethod
    def record_from_fields(subject="", body="", sender="", i=0):
        dom = sender.split("@")[-1].strip(" >").lower() if "@" in (sender or "") else ""
        return build_record(email_id=f"in{i}", source="api", subsource="api", label_original="?", label_binary=-1,
                            subject=subject or "", body_text=body or "", sender_domain=dom)

    # ------------------------------------------------------------------ suy luận
    def predict(self, recs: list[dict], key="c3-ft", explain=False) -> list[dict]:
        spec = self.models[key]
        m, enc = spec["m"], spec["enc"]
        thr = self.thresholds(key)
        t0 = time.perf_counter()
        with self.lock:   # các bộ học không an toàn luồng khi chạy song song
            D = records_to_data(recs)
            n = len(recs)
            idx = np.arange(n)
            p1, z = m.stage1(D, idx)
            t_stage1 = time.perf_counter()
            tau = m.tau_for(A_MAIN)
            exit_ = np.zeros(n, bool) if tau is None else (p1 <= tau[0]) | (p1 >= tau[1])
            flag1 = exit_ & (p1 > thr["p1"][A_MAIN])
            need2 = (~exit_) | flag1          # không chắc chắn, hoặc đã bị gắn cờ (cần quyết định ở mức 0,1%)
            p2 = np.full(n, np.nan)
            if need2.any():
                sub = idx[need2]
                texts = [D.texts[i] for i in sub]
                if getattr(m, "t2", "frozen") == "ft":
                    D.ft_full = np.zeros(n, dtype=np.float32)
                    D.ft_full[sub] = enc.logits(texts)
                else:
                    D.E[sub] = enc.encode(texts)
                p2[sub] = m.stage2(D, sub, {k: v[sub] for k, v in z.items()})
        t_end = time.perf_counter()
        out = []
        for i in idx:
            flag_main = bool(p1[i] > thr["p1"][A_MAIN]) if exit_[i] else bool(p2[i] > thr["p2"][A_MAIN])
            flag_strict = bool(flag_main and p2[i] > thr["p2"][A_STRICT]) if not np.isnan(p2[i]) else False
            zone = 2 if flag_strict else (1 if flag_main else 0)
            score = float(p1[i]) if exit_[i] else float(p2[i])
            r = {"zone": zone, "label": ZONES[zone], "score": score, "p_stage1": float(p1[i]),
                 "p_stage2": None if np.isnan(p2[i]) else float(p2[i]),
                 "decided_by": "tầng 1 (thoát sớm)" if exit_[i] and not flag_strict else "tầng 2 (mô hình đầy đủ)",
                 "flag_alpha_1pct": flag_main, "flag_alpha_0.1pct": flag_strict,
                 "has_url": bool(D.h_u[i]), "has_header": bool(D.h_h[i]), "n_urls": int(D.n_url[i])}
            if explain:
                r["explain"] = self._explain(m, D, z, i)
            out.append(r)
        meta = {"ms_total": 1000 * (t_end - t0), "ms_stage1": 1000 * (t_stage1 - t0), "n": len(recs),
                "n_stage2": int(need2.sum()), "model": key}
        return out, meta

    def _explain(self, m, D, z, i):
        cc = channel_contributions(m, z, D, i)
        x = m.fT1.m.vec.transform([D.texts[i]])
        c = x.multiply(self.text_w).tocsr()
        order = np.argsort(-np.abs(c.data))[:8]
        phrases = [{"term": str(self.text_names[c.indices[t]]), "weight": float(c.data[t])} for t in order]
        res = {"channels": {k: float(v) for k, v in cc.items() if k != "intercept"},
               "text_terms": phrases, "urls": list(D.df.urls.values[i])[:5]}
        if D.h_u[i]:
            contrib = m.fU.m.get_booster().predict(xgb.DMatrix(D.X_U(np.array([i]))), pred_contribs=True)[0]
            k = len(URL_FEATURE_NAMES)
            num = contrib[:k]
            top = np.argsort(-np.abs(num))[:5]
            res["url_factors"] = [{"feature": URL_FEATURE_NAMES[t], "contrib": float(num[t])} for t in top] + \
                                 [{"feature": "url_char_ngrams", "contrib": float(contrib[k:-1].sum())}]
        return res

    # ------------------------------------------------------------------ hiệu chỉnh lại ngưỡng
    def recalibrate(self, recs_legit: list[dict], key="c3-ft"):
        """Tính lại ngưỡng conformal trên email HỢP LỆ của tổ chức (không huấn luyện lại). Cần >= 99 email cho 1%,
        >= 999 cho 0,1%; thiếu thì ngưỡng = +vô cùng (không gắn cờ), đúng với Mệnh đề 1."""
        m = self.models[key]["m"]
        with self.lock:
            D = records_to_data(recs_legit)
            idx = np.arange(len(recs_legit))
            p1, z = m.stage1(D, idx)
            enc = self.models[key]["enc"]
            if getattr(m, "t2", "frozen") == "ft":
                D.ft_full = enc.logits(D.texts).astype(np.float32)
            else:
                D.E[:] = enc.encode(D.texts)
            p2 = m.stage2(D, idx, z)
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            thr = {"p1": {a: conformal_threshold(p1, a) for a in (A_MAIN, A_STRICT)},
                   "p2": {a: conformal_threshold(p2, a) for a in (A_MAIN, A_STRICT)}}
        old = self.thresholds(key)
        self.overrides[key] = {"thr": thr, "meta": {"n_legit": len(recs_legit), "time": time.strftime("%F %T")}}
        return {"n_legit": len(recs_legit), "old": old, "new": self.thresholds(key),
                "flag_rate_old_1pct": float(np.mean(p2 > old["p2"][A_MAIN])),
                "note": "tau của cascade giữ nguyên; FPR <= alpha chỉ đúng khi email mới hoán đổi được với tập này."}

    def reset(self, key):
        self.overrides.pop(key, None)

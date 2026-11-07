"""Kênh văn bản: T1 (TF-IDF + LinearSVC có hiệu chỉnh sigmoid) và T2 (DistilBERT đóng băng + LR)."""
from __future__ import annotations

import time

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC

from .config import CFG

EPS = 1e-6


def logit(p):
    p = np.clip(np.asarray(p, dtype=np.float64), EPS, 1 - EPS)
    return np.log(p / (1 - p))


class T1Model:
    """TF-IDF word 1-2gram + LinearSVC, hiệu chỉnh bằng CalibratedClassifierCV(sigmoid)."""

    def __init__(self, seed=0, max_features=None):
        kw = dict(CFG["tfidf"])
        if max_features:
            kw["max_features"] = max_features
        self.vec = TfidfVectorizer(**kw, dtype=np.float32, strip_accents="unicode")
        self.clf = CalibratedClassifierCV(LinearSVC(C=0.5, class_weight="balanced", random_state=seed),
                                          method="sigmoid", cv=3)

    def fit(self, texts, y):
        X = self.vec.fit_transform(texts)
        self.clf.fit(X, y)
        return self

    def predict_proba(self, texts):
        return self.clf.predict_proba(self.vec.transform(texts))[:, 1]

    def logit(self, texts):
        return logit(self.predict_proba(texts))

    def linear_weights(self):
        """Trung bình trọng số của các LinearSVC con (dùng cho giải thích M5)."""
        W = np.mean([c.estimator.coef_.ravel() for c in self.clf.calibrated_classifiers_], axis=0)
        return W, self.vec.get_feature_names_out()


class T2Head:
    """Logistic Regression trên embedding DistilBERT (đã chuẩn hóa)."""

    def __init__(self, seed=0):
        self.m = make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=3000, class_weight="balanced",
                                                                    random_state=seed))

    def fit(self, E, y):
        self.m.fit(E.astype(np.float32), y)
        return self

    def logit(self, E):
        return self.m.decision_function(E.astype(np.float32))


# ----------------------------------------------------------------------------- DistilBERT
class BertEncoder:
    """Bộ mã hóa đóng băng: mean-pooling lớp cuối của DistilBERT (kịch bản CPU của báo cáo)."""

    def __init__(self, name=None, max_len=None, threads=None, quantize=False, device="cpu"):
        import torch
        from transformers import AutoModel, AutoTokenizer
        torch.set_num_threads(threads or CFG["num_threads"])
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(name or CFG["bert_model"])
        model = AutoModel.from_pretrained(name or CFG["bert_model"]).eval()
        if quantize:
            model = torch.quantization.quantize_dynamic(model, {torch.nn.Linear}, dtype=torch.qint8)
        self.device = device
        self.model = model.to(device)
        self.max_len = max_len or CFG["bert_max_len"]

    def encode(self, texts, batch_size=None, progress=False):
        torch = self.torch
        bs = batch_size or CFG["bert_batch"]
        out = np.zeros((len(texts), self.model.config.dim), dtype=np.float32)
        # sắp theo độ dài để giảm padding
        order = np.argsort([len(t) for t in texts])
        it = range(0, len(texts), bs)
        if progress:
            from tqdm import tqdm
            it = tqdm(it, desc="DistilBERT", mininterval=30)
        with torch.inference_mode():
            for s in it:
                ids = order[s:s + bs]
                enc = self.tok([texts[i][:4000] for i in ids], padding=True, truncation=True,
                               max_length=self.max_len, return_tensors="pt").to(self.device)
                h = self.model(**enc).last_hidden_state
                m = enc["attention_mask"].unsqueeze(-1).float()
                out[ids] = ((h * m).sum(1) / m.sum(1).clamp(min=1)).float().cpu().numpy()
        return out


def embed_all(texts, cache_path, progress=True):
    if cache_path.exists():
        E = np.load(cache_path)
        if len(E) == len(texts):
            return E
    import torch
    dev = "cuda" if torch.cuda.is_available() else "cpu"   # v2: embedding offline trên GPU (fp32); đo độ trễ vẫn trên CPU
    enc = BertEncoder(device=dev)
    t0 = time.time()
    E = enc.encode(texts, batch_size=128 if dev == "cuda" else None, progress=progress)
    print(f"[bert] {len(texts)} email trong {time.time() - t0:.0f}s")
    np.save(cache_path, E.astype(np.float16))
    return E.astype(np.float16)


class FTEncoder:
    """v2: bộ phân loại transformer fine-tune (CPU) trả về logit phishing - kênh T2 của C3-FT / baseline B4."""

    def __init__(self, path, max_len=None, threads=None, quantize=False):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        torch.set_num_threads(threads or CFG["num_threads"])
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(path)
        m = AutoModelForSequenceClassification.from_pretrained(path).eval()
        if quantize:
            m = torch.quantization.quantize_dynamic(m, {torch.nn.Linear}, dtype=torch.qint8)
        self.model, self.max_len = m, max_len or CFG["bert_max_len"]

    def logits(self, texts, batch_size=32):
        torch = self.torch
        out = np.zeros(len(texts), dtype=np.float32)
        order = np.argsort([len(t) for t in texts])
        with torch.inference_mode():
            for s in range(0, len(texts), batch_size):
                ids = order[s:s + batch_size]
                enc = self.tok([texts[i][:6000] for i in ids], padding=True, truncation=True, max_length=self.max_len,
                               return_tensors="pt")
                lo = self.model(**enc).logits
                out[ids] = (lo[:, 1] - lo[:, 0]).numpy()
        return out

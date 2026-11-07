"""Cấu hình trung tâm cho toàn bộ thực nghiệm C3-Phish.

Mọi tham số đều lấy từ báo cáo C3Phish_report.tex; có thể ghi đè bằng biến môi trường
C3_QUICK=1 (chạy nhanh để kiểm thử) hoặc chỉnh trực tiếp tại đây.
"""
from __future__ import annotations

import os
from pathlib import Path

QUICK = os.environ.get("C3_QUICK", "0") == "1"
_SFX = "_quick" if QUICK else ""   # chế độ nhanh ghi ra thư mục riêng, không đè kết quả thật

ROOT = Path(__file__).resolve().parents[1]
DATA_RAW = ROOT / "data" / "raw"
DATA_PROC = ROOT / "data" / f"processed{_SFX}"
CACHE = ROOT / "data" / f"cache{_SFX}"
MODELS = ROOT / "models"
RESULTS = ROOT / ("results_smoke" if os.environ.get("C3_SMOKE") else f"results{_SFX}")
FIGURES = RESULTS / "figures"
TABLES = RESULTS / "tables"
HF_HOME = MODELS / "hf"

for _p in (DATA_PROC, CACHE, MODELS, RESULTS, FIGURES, TABLES):
    _p.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("HF_HOME", str(HF_HOME))

CFG: dict = {
    # ---------------- M0: dữ liệu ----------------
    # Giới hạn số mẫu mỗi nguồn con (lấy mẫu phân tầng theo nhãn) để tổng ~80-100k email
    # như báo cáo dự kiến. None = lấy tất cả.
    "max_per_subsource": {
        "meajor": 40000,
        "kaggle_ceas08": 25000,
        "kaggle_enron": 15000,
        "kaggle_ling": None,
        "kaggle_nigerian": None,
        "nazario": None,
        "spamassassin_ham": None,
        "spamassassin_spam": None,
    },
    "max_body_chars": 20000,          # cắt body quá dài (email vài MB) khi parse
    "minhash_perm": 128,
    "shingle_words": 5,
    "jaccard_theta": 0.8,
    "lsh_params": (25, 5),           # v2: b dải x r hàng; P(bỏ sót | J=0,8) = (1-0,8^5)^25 ~ 5e-5
    "split_fracs": {"train": 0.7, "val": 0.1, "cal": 0.1, "test": 0.1},
    "seeds": [0, 1, 2, 3, 4],
    "ablation_seeds": [0, 1, 2, 3, 4],   # v2: ablation trên đủ 5 seed
    "gen_seeds": [0, 1, 2],              # v2: LOSO / temporal / benchmark 3x3 trên 3 seed (v1: 1 seed)
    "recal_frac": 0.2,                   # v2: tỷ lệ (theo chiến dịch) của nguồn mới dùng để hiệu chỉnh lại ngưỡng
    "weak_text_tokens": 20,              # v2: stress test - kênh văn bản chỉ thấy subject + 20 từ đầu     # ablation tốn kém (huấn luyện lại C3) chạy trên 3 seed đầu
    "cascade_eps_sensitivity": [0.002, 0.005, 0.01, 0.02],

    # ---------------- M1: bộ học kênh ----------------
    "url_hash_features": 2 ** 18,
    "url_char_ngram": (3, 5),
    "tfidf": dict(ngram_range=(1, 2), min_df=3, max_features=200_000, sublinear_tf=True),
    "xgb_url": dict(n_estimators=300, max_depth=6, learning_rate=0.1, subsample=0.9,
                    colsample_bytree=0.8, tree_method="hist", n_jobs=16),
    "rf_header": dict(n_estimators=300, min_samples_leaf=2, n_jobs=16),
    "bert_model": "distilbert-base-uncased",
    "bert_max_len": 256,
    "bert_batch": 32,
    "oof_folds": 5,

    # ---------------- M3 ----------------
    "alpha_strict": 0.001,           # FPR chặt (0,1%)
    "alpha_main": 0.01,              # điểm vận hành chính (1%)
    "alpha_loose": 0.02,             # FPR nới cho vùng "Nghi ngờ"
    "ece_bins": 15,
    "min_per_class_isotonic": 1000,

    # ---------------- M4 ----------------
    # v2: lưới 8x8 rộng hơn (v1: 4x4, mọi cấu hình đều được chấp nhận nên ràng buộc không bao giờ "chặn")
    "tau_low_grid": [0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5],
    "tau_high_grid": [0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.98, 0.99],
    "cascade_eps": 0.002,
    "cascade_eps0": 0.005,           # v2: cận false alarm do thoát sớm gây ra (trên email hợp lệ)
    "cascade_alphas": [0.001, 0.01],  # v2: chọn tau riêng cho điểm vận hành chặt và chính
    "cascade_delta": 0.05,

    # ---------------- Thống kê ----------------
    "n_bootstrap": 1000,
    "latency_warmup": 100,
    "latency_n": 2000,
    "throughput_batch": 64,
    "num_threads": 8,

    # ---------------- Temporal / OOD ----------------
    "temporal_holdout_year": 2020,   # Nazario >= 2020 bị giữ lại làm test temporal
    "ood_llm_era_year": 2023,        # proxy "phishing thời LLM": Nazario 2023-2025
}

if QUICK:
    CFG["max_per_subsource"] = {k: 1500 for k in CFG["max_per_subsource"]}
    CFG["seeds"] = [0]
    CFG["ablation_seeds"] = [0]
    CFG["n_bootstrap"] = 100
    CFG["latency_n"] = 200
    CFG["latency_warmup"] = 20
    CFG["xgb_url"]["n_estimators"] = 100
    CFG["rf_header"]["n_estimators"] = 100
    CFG["url_hash_features"] = 2 ** 16

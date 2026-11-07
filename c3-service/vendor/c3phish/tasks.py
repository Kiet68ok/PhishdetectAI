"""v2: định nghĩa tác vụ và phép chia dùng chung cho mọi script (thực nghiệm CPU và fine-tune GPU).

Tác vụ
  main      : nhị phân "độc hại/không mong muốn" vs hợp lệ trên toàn bộ tập chính (như v1)
  verified  : chỉ giữ phishing/lừa đảo đã xác minh (Nazario + Nigerian/CLAIR) làm lớp dương; lớp âm = mọi email
              hợp lệ. Loại bỏ spam đại trà của CEAS/Enron/Ling/TREC khỏi lớp dương.
  loso:<f>  : giữ lại nguồn f; train/val/cal từ các nguồn còn lại
  temporal  : giữ lại Nazario >= năm cấu hình
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from .config import CFG
from .split import group_split, loso_split, temporal_split

VERIFIED_POS = ("nazario", "kaggle_nigerian")


def task_pool(df: pd.DataFrame, task: str) -> np.ndarray:
    """Vị trí (positional) các email thuộc tác vụ."""
    main = df.label_binary.values >= 0
    if os.environ.get("C3_SMOKE"):          # kiểm thử nhanh đường chạy mã: giữ ~12% chiến dịch
        main &= (df.campaign_id.values % 8) == 0
    if task == "verified":
        keep = main & ((df.label_binary.values == 0) | df.subsource.isin(VERIFIED_POS).values)
        return np.where(keep)[0]
    return np.where(main)[0]


def task_split(df: pd.DataFrame, task: str, seed: int) -> dict[str, np.ndarray]:
    """Trả về dict tên -> vị trí toàn cục (đã sắp xếp)."""
    pool = task_pool(df, task)
    sub = df.iloc[pool]
    if task in ("main", "verified"):
        S = group_split(sub, seed)
    elif task.startswith("loso:"):
        S = loso_split(sub, task.split(":", 1)[1], seed)
    elif task == "temporal":
        S = temporal_split(sub, seed, CFG["temporal_holdout_year"])
    else:
        raise ValueError(task)
    return {k: np.sort(pool[v]) for k, v in S.items()}


def task_labels(df: pd.DataFrame) -> np.ndarray:
    return df.label_binary.values.astype(int)

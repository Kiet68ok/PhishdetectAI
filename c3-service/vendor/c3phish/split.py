"""M0 - Bước 4 & 5: chia dữ liệu theo nhóm (StratifiedGroupKFold) và các giao thức bổ sung."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold, StratifiedShuffleSplit, train_test_split

from .config import CFG


def _strat_key(df: pd.DataFrame) -> np.ndarray:
    # phân tầng đồng thời theo nhãn và nguồn để mỗi phần có đủ các nguồn
    return (df.label_binary.astype(str) + "_" + df.source.astype(str)).values


def group_split(df: pd.DataFrame, seed: int) -> dict[str, np.ndarray]:
    """train 70% / val 10% / cal 10% / test 10% theo campaign_id; val chia tiếp thành V_sel và V_casc.
    Trả về dict tên -> chỉ số vị trí (positional) trong df."""
    y, g = _strat_key(df), df.campaign_id.values
    sgkf = StratifiedGroupKFold(n_splits=10, shuffle=True, random_state=seed)
    fold = np.empty(len(df), dtype=int)
    for f, (_, te) in enumerate(sgkf.split(np.zeros(len(df)), y, g)):
        fold[te] = f
    rng = np.random.RandomState(seed)
    order = rng.permutation(10)  # fold nào làm val/cal/test cũng ngẫu nhiên theo seed
    val_f, cal_f, test_f = order[7], order[8], order[9]
    idx = np.arange(len(df))
    out = {"train": idx[np.isin(fold, order[:7])], "val": idx[fold == val_f],
           "cal": idx[fold == cal_f], "test": idx[fold == test_f]}
    out.update(_split_val(df, out["val"], seed))
    return out


def _split_val(df, val_idx, seed):
    sub = df.iloc[val_idx]
    sgkf = StratifiedGroupKFold(n_splits=2, shuffle=True, random_state=seed + 100)
    a, b = next(sgkf.split(np.zeros(len(sub)), _strat_key(sub), sub.campaign_id.values))
    return {"v_sel": val_idx[a], "v_casc": val_idx[b]}


def random_split(df: pd.DataFrame, seed: int) -> dict[str, np.ndarray]:
    """Cùng tỷ lệ nhưng bỏ qua campaign_id (dùng cho ablation 'bỏ group split')."""
    y = _strat_key(df)
    idx = np.arange(len(df))
    tr, rest = train_test_split(idx, test_size=0.3, stratify=y, random_state=seed)
    val, rest2 = train_test_split(rest, test_size=2 / 3, stratify=y[rest], random_state=seed)
    cal, te = train_test_split(rest2, test_size=0.5, stratify=y[rest2], random_state=seed)
    vs, vc = train_test_split(val, test_size=0.5, stratify=y[val], random_state=seed)
    return {"train": tr, "val": val, "cal": cal, "test": te, "v_sel": vs, "v_casc": vc}


def b0_original_split(df: pd.DataFrame, seed: int) -> dict[str, np.ndarray]:
    """Giao thức gốc của Connolly & Atlam: chia ngẫu nhiên 65/35; phần 35% chia 70/30 cho
    huấn luyện / kiểm thử meta-learner (holdout blending)."""
    y = df.label_binary.values
    idx = np.arange(len(df))
    tr, rest = train_test_split(idx, test_size=0.35, stratify=y, random_state=seed)
    mtr, mte = train_test_split(rest, test_size=0.30, stratify=y[rest], random_state=seed)
    return {"train": tr, "meta_train": mtr, "test": mte, "base_test": rest}


def subsplit_train_pool(df: pd.DataFrame, pool: np.ndarray, seed: int) -> dict[str, np.ndarray]:
    """Chia một tập 'pool' (vd. các nguồn còn lại trong LOSO) thành train/val/cal theo nhóm
    với tỷ lệ 7:1:1 (tương ứng 70/10/10 của giao thức chính)."""
    sub = df.iloc[pool]
    sgkf = StratifiedGroupKFold(n_splits=9, shuffle=True, random_state=seed)
    fold = np.empty(len(sub), dtype=int)
    for f, (_, te) in enumerate(sgkf.split(np.zeros(len(sub)), _strat_key(sub), sub.campaign_id.values)):
        fold[te] = f
    out = {"train": pool[fold < 7], "val": pool[fold == 7], "cal": pool[fold == 8]}
    out.update(_split_val(df, out["val"], seed))
    return out


LOSO_FOLDS = {
    # nguồn chỉ có một lớp (Nazario chỉ phishing, SpamAssassin chỉ ham) được giữ lại cùng nhau
    "kaggle": ["kaggle"],
    "meajor": ["meajor"],
    "nazario+spamassassin": ["nazario", "spamassassin"],
}


def _holdout(df: pd.DataFrame, held: np.ndarray, seed: int) -> dict[str, np.ndarray]:
    """v2: email của pool huấn luyện thuộc cùng chiến dịch (gần trùng) với một email bị giữ lại sẽ bị loại khỏi
    pool, để không có chiến dịch nào bắc cầu giữa nguồn huấn luyện và nguồn kiểm thử."""
    idx = np.arange(len(df))
    held_camps = set(df.campaign_id.values[held])
    bridge = (~held) & df.campaign_id.isin(held_camps).values
    out = subsplit_train_pool(df, idx[~held & ~bridge], seed)
    out["test"] = idx[held]
    out["dropped_bridge"] = idx[bridge]
    return out


def loso_split(df: pd.DataFrame, fold: str, seed: int) -> dict[str, np.ndarray]:
    return _holdout(df, df.source.isin(LOSO_FOLDS[fold]).values, seed)


def temporal_split(df: pd.DataFrame, seed: int, year: int) -> dict[str, np.ndarray]:
    """Giữ lại Nazario từ năm `year` trở đi làm test (chỉ có phishing -> đo recall theo năm)."""
    return _holdout(df, ((df.source == "nazario") & (df.year >= year)).values, seed)


def verify_no_campaign_overlap(df: pd.DataFrame, a: np.ndarray, b: np.ndarray) -> int:
    """Số cụm chiến dịch xuất hiện ở cả hai tập (phải bằng 0 - tiêu chí S2)."""
    return len(set(df.campaign_id.values[a]) & set(df.campaign_id.values[b]))

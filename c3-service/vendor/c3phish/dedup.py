"""M0 - Bước 3: khử trùng lặp hai mức và gom cụm chiến dịch (campaign_id).

* Trùng tuyệt đối: SHA-256 trên subject + body_text đã chuẩn hóa (chữ thường, gộp khoảng trắng).
  Giữ bản đầu tiên; nếu cùng hash mà nhãn mâu thuẫn -> loại cả nhóm.
* Gần trùng: MinHash (128 hoán vị, shingle 5 từ) + LSH, ngưỡng Jaccard theta = 0.8.
  Cặp ứng viên LSH được xác nhận lại bằng Jaccard ước lượng >= theta, rồi nối thành đồ thị;
  mỗi thành phần liên thông (union-find) là một cụm chiến dịch.
* Cụm có nhãn mâu thuẫn bị loại và ghi nhật ký.
"""
from __future__ import annotations

import hashlib
import re
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from datasketch import LeanMinHash, MinHash, MinHashLSH

from .config import CFG

_WS = re.compile(r"\s+")
_TOK = re.compile(r"[a-z0-9]+")


def norm_text(subject: str, body: str) -> str:
    return _WS.sub(" ", f"{subject or ''} {body or ''}".lower()).strip()


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8", errors="ignore")).hexdigest()


def shingles(text: str, k: int) -> set:
    toks = _TOK.findall(text)[:3000]
    if len(toks) < k:
        return {" ".join(toks)} if toks else {""}
    return {" ".join(toks[i:i + k]) for i in range(len(toks) - k + 1)}


def _minhash_chunk(args):
    texts, k, num_perm = args
    out = np.empty((len(texts), num_perm), dtype=np.uint64)
    for i, t in enumerate(texts):
        m = MinHash(num_perm=num_perm, seed=1)
        m.update_batch([s.encode("utf-8", errors="ignore") for s in shingles(t, k)])
        out[i] = m.hashvalues
    return out


def compute_minhashes(texts: list[str], k: int, num_perm: int, workers: int = 8) -> np.ndarray:
    chunk = 2000
    jobs = [(texts[i:i + chunk], k, num_perm) for i in range(0, len(texts), chunk)]
    if workers <= 1 or len(jobs) == 1:
        return np.vstack([_minhash_chunk(j) for j in jobs])
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return np.vstack(list(ex.map(_minhash_chunk, jobs)))


class UnionFind:
    def __init__(self, n):
        self.p = np.arange(n)

    def find(self, x):
        p = self.p
        root = x
        while p[root] != root:
            root = p[root]
        while p[x] != root:
            p[x], x = root, p[x]
        return root

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def _lean(hv: np.ndarray, num_perm: int) -> LeanMinHash:
    return LeanMinHash(seed=1, hashvalues=hv, scheme="affine32")


def near_dup_clusters(H: np.ndarray, theta: float) -> tuple[np.ndarray, int]:
    """Trả về (campaign_id cho mỗi hàng, số cạnh gần trùng)."""
    n, num_perm = H.shape
    # v2: tham số LSH đặt tường minh (b=25 dải x r=5 hàng) để xác suất bỏ sót cặp có J >= theta không đáng kể;
    # v1 dùng mặc định của datasketch (b=9, r=13) -> bỏ sót ~60% cặp có J = 0,8.
    lsh = MinHashLSH(num_perm=num_perm, params=CFG["lsh_params"])
    mhs = [_lean(H[i], num_perm) for i in range(n)]
    for i, m in enumerate(mhs):
        lsh.insert(i, m)
    near_dup_clusters.lsh_params = {"b": int(lsh.b), "r": int(lsh.r), "candidate_verified_by_minhash": True,
                                    # xác suất LSH bỏ sót một cặp có Jaccard đúng bằng theta (và 0.9)
                                    "p_miss_at_theta": float((1 - theta ** lsh.r) ** lsh.b),
                                    "p_miss_at_0.9": float((1 - 0.9 ** lsh.r) ** lsh.b)}
    uf = UnionFind(n)
    n_edges = 0
    for i, m in enumerate(mhs):
        for j in lsh.query(m):
            if j > i and np.mean(H[i] == H[j]) >= theta:
                uf.union(i, j)
                n_edges += 1
    roots = np.array([uf.find(i) for i in range(n)])
    return roots, n_edges


def run_m0_dedup(df: pd.DataFrame, log: dict) -> tuple[pd.DataFrame, np.ndarray]:
    """Áp dụng khử trùng lặp cho tập nhị phân (label 0/1). Email spam phụ trợ (-1) chỉ khử trùng tuyệt đối.
    Trả về DataFrame đã lọc (có cột campaign_id) và ma trận MinHash tương ứng."""
    k, num_perm, theta = CFG["shingle_words"], CFG["minhash_perm"], CFG["jaccard_theta"]
    df = df.copy()
    df["norm"] = [norm_text(s, b) for s, b in zip(df.subject, df.body_text)]
    df["sha"] = df["norm"].map(sha256)
    log["n_parsed"] = int(len(df))

    # --- trùng tuyệt đối
    main = df[df.label_binary >= 0]
    conflict_hash = main.groupby("sha").label_binary.nunique()
    conflict_hash = set(conflict_hash[conflict_hash > 1].index)
    log["exact_conflict_groups"] = len(conflict_hash)
    log["exact_conflict_rows"] = int(main.sha.isin(conflict_hash).sum())
    df = df[~(df.sha.isin(conflict_hash) & (df.label_binary >= 0))]
    before = len(df)
    df = df.drop_duplicates(subset=["sha", "label_binary"], keep="first")
    log["exact_dup_removed"] = int(before - len(df))
    # spam phụ trợ trùng với email trong tập chính -> bỏ khỏi tập phụ
    main_sha = set(df.loc[df.label_binary >= 0, "sha"])
    aux_dup = (df.label_binary < 0) & df.sha.isin(main_sha)
    log["aux_spam_removed_as_dup_of_main"] = int(aux_dup.sum())
    df = df[~aux_dup].reset_index(drop=True)

    # --- gần trùng (MinHash + LSH) trên tập chính
    is_main = (df.label_binary >= 0).values
    H = compute_minhashes(df.norm.tolist(), k, num_perm)
    idx_main = np.where(is_main)[0]
    roots, n_edges = near_dup_clusters(H[idx_main], theta)
    camp = np.full(len(df), -1, dtype=np.int64)
    camp[idx_main] = idx_main[roots]
    # spam phụ trợ: mỗi email một cụm riêng (không dùng để huấn luyện)
    camp[~is_main] = np.where(~is_main)[0]
    df["campaign_id"] = camp
    log["near_dup_edges"] = int(n_edges)
    log["lsh_params"] = near_dup_clusters.lsh_params

    # --- cụm có nhãn mâu thuẫn
    m = df[is_main]
    nun = m.groupby("campaign_id").label_binary.nunique()
    bad = set(nun[nun > 1].index)
    log["conflict_clusters"] = len(bad)
    log["conflict_cluster_rows"] = int(m.campaign_id.isin(bad).sum())
    keep = ~(df.campaign_id.isin(bad) & (df.label_binary >= 0))
    df, H = df[keep.values].reset_index(drop=True), H[keep.values]
    sizes = df[df.label_binary >= 0].groupby("campaign_id").size()
    log["n_campaigns"] = int(len(sizes))
    log["n_multi_email_campaigns"] = int((sizes > 1).sum())
    log["largest_campaign"] = int(sizes.max())
    log["n_after_dedup_main"] = int((df.label_binary >= 0).sum())
    log["n_aux_spam"] = int((df.label_binary < 0).sum())
    mm = df[df.label_binary >= 0]
    ns = mm.groupby("campaign_id").source.nunique()
    log["cross_source_campaigns"] = int((ns > 1).sum())
    log["cross_source_campaign_rows"] = int(mm.campaign_id.isin(set(ns[ns > 1].index)).sum())
    nss = mm.groupby("campaign_id").subsource.nunique()
    log["cross_subsource_campaigns"] = int((nss > 1).sum())
    return df.drop(columns=["norm"]), H


def cross_leak_rate(H: np.ndarray, idx_train: np.ndarray, idx_test: np.ndarray, theta: float) -> float:
    """Tỷ lệ email test có ít nhất một email train với Jaccard ước lượng (MinHash) >= theta.
    v2: so sánh VÉT CẠN mọi cặp train x test (GPU nếu có), độc lập với LSH dùng khi gom cụm."""
    try:
        import torch
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        Tr = torch.from_numpy(H[idx_train].astype(np.int64)).to(dev)
        leak = 0
        for s in range(0, len(idx_test), 32):
            Te = torch.from_numpy(H[idx_test[s:s + 32]].astype(np.int64)).to(dev)
            j = (Te[:, None, :] == Tr[None, :, :]).float().mean(-1)
            leak += int((j.max(1).values >= theta).sum())
        return leak / max(1, len(idx_test))
    except ImportError:  # dự phòng: LSH
        num_perm = H.shape[1]
        lsh = MinHashLSH(num_perm=num_perm, params=CFG["lsh_params"])
        for i in idx_train:
            lsh.insert(int(i), _lean(H[i], num_perm))
        leak = sum(any(np.mean(H[i] == H[j]) >= theta for j in lsh.query(_lean(H[i], num_perm))) for i in idx_test)
        return leak / max(1, len(idx_test))

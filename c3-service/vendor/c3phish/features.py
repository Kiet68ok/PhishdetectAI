"""M1 - trích đặc trưng cho từng kênh (U: URL, H: header, Hbody: cấu trúc body) và đặc trưng B0.

Mọi hàm đều hoạt động trên từng bản ghi (dict/Series) để dùng chung cho xử lý hàng loạt và
đo độ trễ từng email (batch = 1).
"""
from __future__ import annotations

import ipaddress
import json
import math
import re
from collections import Counter
from urllib.parse import unquote, urlsplit

import numpy as np
import pandas as pd
import scipy.sparse as sp
from sklearn.feature_extraction.text import HashingVectorizer

from .config import CFG

# ----------------------------------------------------------------------------- hằng số
RISKY_TLDS = {"zip", "mov", "xyz", "top", "tk", "ml", "ga", "cf", "gq", "work", "click", "link", "info", "ru",
              "cn", "biz", "online", "site", "club", "live", "icu", "buzz", "rest", "fit", "loan", "cam",
              "support", "country", "kim", "science", "party", "review", "date", "win", "stream", "racing"}
SHORTENERS = {"bit.ly", "goo.gl", "tinyurl.com", "t.co", "ow.ly", "is.gd", "buff.ly", "adf.ly", "bit.do",
              "cutt.ly", "shorturl.at", "rb.gy", "tiny.cc", "lnkd.in", "rebrand.ly", "t.ly", "s.id", "v.gd",
              "qrco.de", "shorte.st", "x.co", "trib.al", "soo.gd", "clck.ru", "urlz.fr"}
RISKY_EXT = {"exe", "scr", "js", "vbs", "bat", "cmd", "com", "pif", "jar", "zip", "rar", "7z", "iso", "img",
             "html", "htm", "hta", "docm", "xlsm", "pptm", "lnk", "wsf", "ace", "cab"}
B0_BAD_WORDS = ["link", "click", "confirm", "user", "customer", "client", "suspend", "restrict", "verify",
                "payment", "protect"]
ENC_TYPES = ["7bit", "8bit", "base64", "quoted-printable", "binary", "none", "other"]
DOMAIN_LIKE = re.compile(r"(?i)(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+[a-z]{2,})")


def _entropy(s: str) -> float:
    if not s:
        return 0.0
    c = Counter(s)
    n = len(s)
    return -sum(v / n * math.log2(v / n) for v in c.values())


def _host_is_ip(host: str) -> int:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return 1
    except ValueError:
        return int(bool(re.fullmatch(r"(0x[0-9a-f]+|\d{8,10})", host)))  # IP dạng hex/thập phân


def _reg_domain(host: str) -> str:
    """Domain đăng ký gần đúng (2 nhãn cuối, 3 nếu dạng co.uk/com.vn...)."""
    parts = [p for p in host.lower().split(".") if p]
    if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in {"co", "com", "net", "org", "ac", "gov", "edu"}:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


# ----------------------------------------------------------------------------- kênh U
URL_NUM_NAMES = ["len", "host_len", "path_len", "n_dot", "n_dash", "n_at", "n_q", "n_eq", "n_pct", "n_amp",
                 "digit_ratio", "host_entropy", "path_entropy", "n_subdomain"]
URL_BIN_NAMES = ["is_ip", "has_port", "is_https", "risky_tld", "punycode", "shortener", "dslash_path",
                 "nested_enc", "at_in_url", "host_digits"]


def url_vector(u: str) -> tuple[list[float], list[int], str]:
    try:
        s = urlsplit(u if "://" in u else "http://" + u)
        host = (s.hostname or "").lower()
        port = s.port
    except ValueError:
        host, port, s = "", None, urlsplit("http://x")
    path = (s.path or "") + ("?" + s.query if s.query else "")
    labels = [p for p in host.split(".") if p]
    tld = labels[-1] if labels else ""
    num = [len(u), len(host), len(path), u.count("."), u.count("-"), u.count("@"), u.count("?"), u.count("="),
           u.count("%"), u.count("&"), sum(ch.isdigit() for ch in u) / max(1, len(u)), _entropy(host),
           _entropy(path), max(0, len(labels) - 2)]
    ip = _host_is_ip(host)
    dec_once = unquote(u)
    b = [ip, int(port is not None), int(u.lower().startswith("https")), int(tld in RISKY_TLDS),
         int("xn--" in host), int(host in SHORTENERS or _reg_domain(host) in SHORTENERS), int("//" in s.path),
         int(dec_once != unquote(dec_once) or "%25" in u), int("@" in u.split("//", 1)[-1].split("/")[0]),
         int(bool(re.search(r"\d", _reg_domain(host).split(".")[0])) if host and not ip else 0)]
    return num, b, host


URL_FEATURE_NAMES = ([f"u_{n}_{a}" for n in URL_NUM_NAMES for a in ("max", "mean", "min")]
                     + [f"u_any_{n}" for n in URL_BIN_NAMES]
                     + ["u_n_urls", "u_n_unique_domains", "u_anchor_mismatch", "u_sender_domain_match"])


def url_features(rec) -> np.ndarray:
    urls = list(rec["urls"])
    if len(urls) == 0:
        return np.zeros(len(URL_FEATURE_NAMES), dtype=np.float32)
    nums, bins, hosts = [], [], []
    for u in urls[:50]:
        n, b, h = url_vector(u)
        nums.append(n), bins.append(b), hosts.append(h)
    N, B = np.asarray(nums, dtype=np.float64), np.asarray(bins)
    agg = np.stack([N.max(0), N.mean(0), N.min(0)], axis=1).ravel()
    mism = 0
    for text, href in json.loads(rec["anchors"]) if rec["anchors"] else []:
        m = DOMAIN_LIKE.search(text or "")
        if m and "." in m.group(1):
            try:
                hh = (urlsplit(href if "://" in href else "http://" + href).hostname or "").lower()
            except ValueError:
                hh = ""
            if hh and _reg_domain(m.group(1).lower()) != _reg_domain(hh):
                mism += 1
    reg = {_reg_domain(h) for h in hosts if h}
    sd = (rec.get("sender_domain") or "").lower()
    match = int(bool(sd) and _reg_domain(sd) in reg)
    return np.concatenate([agg, B.max(0), [len(urls), len(reg), mism, match]]).astype(np.float32)


_HASHER = None


def url_hasher():
    global _HASHER
    if _HASHER is None:
        _HASHER = HashingVectorizer(analyzer="char_wb", ngram_range=CFG["url_char_ngram"],
                                    n_features=CFG["url_hash_features"], alternate_sign=False,
                                    binary=True, norm=None, lowercase=True, dtype=np.float32)
    return _HASHER


def url_string(rec) -> str:
    return " ".join(list(rec["urls"])[:50])[:4000]


# ----------------------------------------------------------------------------- kênh H (header)
HDR_FEATURE_NAMES = ["h_n_received", "h_replyto_diff", "h_returnpath_diff", "h_spf_pass", "h_spf_fail",
                     "h_dkim_present", "h_dkim_pass", "h_dmarc_pass", "h_dmarc_fail", "h_auth_results",
                     "h_xmailer_present", "h_n_recipients", "h_msgid_present", "h_msgid_domain_diff",
                     "h_n_fields", "h_date_present", "h_from_display_has_domain", "h_to_undisclosed",
                     "h_x_headers", "h_priority_high", "h_mime_multipart", "h_from_freemail"]
FREEMAIL = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "aol.com", "mail.ru", "yandex.ru",
            "gmx.com", "live.com", "msn.com", "icloud.com", "protonmail.com", "mail.com", "yahoo.co.uk"}
_HLINE = re.compile(r"^([A-Za-z0-9\-]+):\s?(.*)$")


def parse_headers(raw: str) -> list[tuple[str, str]]:
    out = []
    for line in raw.split("\n"):
        m = _HLINE.match(line)
        if m:
            out.append((m.group(1).lower(), m.group(2)))
        elif out and line[:1] in (" ", "\t"):
            out[-1] = (out[-1][0], out[-1][1] + " " + line.strip())
    return out


def _addr_domain(v: str) -> str:
    m = re.search(r"@([A-Za-z0-9.\-]+)", v or "")
    return m.group(1).lower().rstrip(".") if m else ""


def header_features(rec) -> np.ndarray:
    raw = rec["headers_raw"] or ""
    if not raw:
        return np.full(len(HDR_FEATURE_NAMES), np.nan, dtype=np.float32)
    H = parse_headers(raw)
    d: dict[str, list[str]] = {}
    for k, v in H:
        d.setdefault(k, []).append(v)
    g = lambda k: d.get(k, [""])[0]
    frm = g("from")
    fd = _addr_domain(frm)
    rt, rp = _addr_domain(g("reply-to")), _addr_domain(g("return-path"))
    auth = " ".join(d.get("authentication-results", []) + d.get("received-spf", [])).lower()
    msgid_d = _addr_domain(g("message-id"))
    disp = frm.split("<")[0] if "<" in frm else ""
    to = " ".join(d.get("to", []) + d.get("cc", []))
    f = [len(d.get("received", [])),
         int(bool(rt) and bool(fd) and _reg_domain(rt) != _reg_domain(fd)),
         int(bool(rp) and bool(fd) and _reg_domain(rp) != _reg_domain(fd)),
         int("spf=pass" in auth or auth.startswith("pass")), int("spf=fail" in auth or "softfail" in auth),
         int("dkim-signature" in d), int("dkim=pass" in auth), int("dmarc=pass" in auth), int("dmarc=fail" in auth),
         int("authentication-results" in d), int("x-mailer" in d), len(re.findall(r"@", to)),
         int("message-id" in d), int(bool(msgid_d) and bool(fd) and _reg_domain(msgid_d) != _reg_domain(fd)),
         len(H), int("date" in d), int(bool(DOMAIN_LIKE.search(disp))), int("undisclosed" in to.lower() or not to),
         sum(1 for k in d if k.startswith("x-")),
         int(any(x in (g("x-priority") + g("importance")).lower() for x in ("1", "high"))),
         int("multipart" in g("content-type").lower()), int(fd in FREEMAIL)]
    return np.asarray(f, dtype=np.float32)


# ----------------------------------------------------------------------------- kênh Hbody (cấu trúc body)
BODY_FEATURE_NAMES = ["b_has_html", "b_log_html_len", "b_n_form", "b_n_script", "b_n_img", "b_n_iframe",
                      "b_n_a", "b_n_input_pwd", "b_image_link", "b_html_text_ratio", "b_n_attach",
                      "b_risky_attach", "b_n_parts", "b_log_body_len", "b_subject_len", "b_n_lines_proxy",
                      "b_upper_ratio", "b_excl_count", "b_money_symbols"] + [f"b_enc_{e}" for e in ENC_TYPES]


def body_features(rec) -> np.ndarray:
    body = rec["body_text"] or ""
    atts = list(rec["attachments"])
    enc = rec["encoding_type"] or "none"
    enc = enc if enc in ENC_TYPES else "other"
    n_parts = rec["n_parts"]
    has_raw = bool(rec["headers_raw"])  # thông tin MIME chỉ có khi có email thô / MeAJOR
    f = [rec["has_html"], math.log1p(rec["html_len"]), rec["html_n_form"], rec["html_n_script"], rec["html_n_img"],
         rec["html_n_iframe"], rec["html_n_a"], rec["html_n_input_pwd"], rec["html_image_link"],
         rec["html_len"] / (len(body) + 1), len(atts),
         int(any(a.lower().rsplit(".", 1)[-1] in RISKY_EXT for a in atts if "." in a)),
         n_parts if n_parts == n_parts else np.nan, math.log1p(len(body)), len(rec["subject"] or ""),
         body.count(". ") / 10.0, sum(ch.isupper() for ch in body[:5000]) / max(1, min(len(body), 5000)),
         body.count("!"), len(re.findall(r"[$€£]", body))]
    onehot = [float(enc == e) if has_raw else np.nan for e in ENC_TYPES]
    return np.asarray(f + onehot, dtype=np.float32)


# ----------------------------------------------------------------------------- B0 (Connolly & Atlam 2025)
B0_FEATURE_NAMES = ["html_present", "form_present", "script_present", "attachment_num", "image_link_present",
                    "body_bad_words", "subject_bad_words", "RE_present", "num_body_words", "num_body_chars",
                    "body_richness", "num_distinct_words", "num_email_parts", "num_recipients",
                    "IP_URL_present", "num_hyperlinks", "hidden_link_present", "num_unique_href", "num_url_dots",
                    "URL_port_present", "domain_check"] + [f"encoding_type_{e}" for e in ENC_TYPES]
_WORD = re.compile(r"\b\w+\b")


def b0_features(rec) -> np.ndarray:
    """22 đặc trưng thủ công theo Bảng 3 của bài gốc (encoding_type one-hot -> 28 cột).
    Kênh thiếu được điền 0 như cách làm phổ biến (đúng điểm yếu W2 mà C3-Phish xử lý)."""
    body, subj = rec["body_text"] or "", rec["subject"] or ""
    bl, sl = body.lower(), subj.lower()
    words = _WORD.findall(bl)
    anchors = json.loads(rec["anchors"]) if rec["anchors"] else []
    urls = list(rec["urls"])
    hosts = []
    ip = port = 0
    for u in urls[:50]:
        try:
            s = urlsplit(u if "://" in u else "http://" + u)
            h = (s.hostname or "").lower()
            port |= int(s.port is not None)
        except ValueError:
            h = ""
        hosts.append(h)
        ip |= _host_is_ip(h) if h else 0
    hidden = 0
    for text, href in anchors:
        m = DOMAIN_LIKE.search(text or "")
        if m:
            try:
                hh = (urlsplit(href if "://" in href else "http://" + href).hostname or "").lower()
            except ValueError:
                hh = ""
            if hh and _reg_domain(m.group(1).lower()) != _reg_domain(hh):
                hidden = 1
    sd = (rec.get("sender_domain") or "").lower()
    enc = rec["encoding_type"] or "none"
    enc = enc if enc in ENC_TYPES else "other"
    n_parts = rec["n_parts"]
    nrec = rec["n_recipients"]
    f = [rec["has_html"], int(rec["html_n_form"] > 0), int(rec["html_n_script"] > 0), len(list(rec["attachments"])),
         rec["html_image_link"], sum(bl.count(w) for w in B0_BAD_WORDS), sum(sl.count(w) for w in B0_BAD_WORDS),
         int(sl.strip().startswith("re")), len(words), len(body), len(words) / max(1, len(body)), len(set(words)),
         n_parts if n_parts == n_parts else 0, nrec if nrec == nrec else 0,
         ip, len(anchors) if anchors else len(urls), hidden, len(set(a[1] for a in anchors)) if anchors else len(set(urls)),
         sum(u.count(".") for u in urls), port,
         int(bool(sd) and any(_reg_domain(h) == _reg_domain(sd) for h in hosts if h))]
    return np.asarray(f + [float(enc == e) for e in ENC_TYPES], dtype=np.float32)


# ----------------------------------------------------------------------------- hàng loạt
def text_of(rec) -> str:
    return f"{rec['subject'] or ''} . {rec['body_text'] or ''}"


def build_feature_store(df: pd.DataFrame) -> dict:
    """Tính một lần mọi đặc trưng không phụ thuộc seed (TF-IDF được fit riêng theo từng tập train)."""
    recs = df.to_dict("records")
    X_url = np.vstack([url_features(r) for r in recs])
    X_hdr = np.vstack([header_features(r) for r in recs])
    X_body = np.vstack([body_features(r) for r in recs])
    X_b0 = np.vstack([b0_features(r) for r in recs])
    X_uhash = url_hasher().transform([url_string(r) for r in recs]).tocsr()
    return {"X_url": X_url, "X_hdr": X_hdr, "X_body": X_body, "X_b0": X_b0, "X_uhash": X_uhash}


def save_store(store: dict, path):
    np.savez_compressed(path.with_suffix(".npz"), **{k: v for k, v in store.items() if not sp.issparse(v)})
    sp.save_npz(path.with_name(path.stem + "_uhash.npz"), store["X_uhash"])


def load_store(path) -> dict:
    z = np.load(path.with_suffix(".npz"))
    out = {k: z[k] for k in z.files}
    out["X_uhash"] = sp.load_npz(path.with_name(path.stem + "_uhash.npz")).tocsr()
    return out

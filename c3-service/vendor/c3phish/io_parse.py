"""M0 - Bước 1 & 2: đọc các nguồn dữ liệu, parse và hợp nhất lược đồ, hài hòa nhãn.

Lược đồ thống nhất (mỗi dòng một email):
    email_id, source, subsource, subject, body_text, headers_raw, urls (list), anchors (json),
    label_original, label_binary (1=phishing, 0=legitimate, -1=spam phụ trợ),
    has_url, has_header, n_urls, date, year,
    sender_domain, n_recipients, n_parts, encoding_type, attachments (list), html_* (thống kê HTML)

Nguồn:
    spamassassin  : SpamAssassin public corpus (email thô, có header). ham -> 0; spam -> tập phụ (-1)
    nazario       : Nazario phishing corpus (mbox thô, có header, 2004-2025) -> 1
    kaggle        : các thành phần của Kaggle "Phishing Email Dataset" (Champa et al. 2024):
                    CEAS-08, Enron, Ling (mirror HF puyang2025/seven-phishing-email-datasets)
                    và Nigerian Fraud (corpus CLAIR, mirror HF tasksource/CLAIR_email_fraud)
    meajor        : MeAJOR corpus (Zenodo 18471483) - bản phát hành chứa TREC-05/06/07
"""
from __future__ import annotations

import email
import email.policy
import json
import mailbox
import re
import tarfile
import warnings
from datetime import timezone
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from pathlib import Path

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning, XMLParsedAsHTMLWarning
from tqdm import tqdm

from .config import CFG, DATA_RAW, DATA_PROC

warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

URL_RE = re.compile(r"""(?i)\b(?:(?:https?|ftp)://|www\.)[^\s<>"'`\)\]\}]+""")
HTML_HINT_RE = re.compile(r"(?i)<\s*(html|body|div|table|a\s|p>|br\s*/?>|font|span)")
DOMAIN_LIKE_RE = re.compile(r"(?i)^(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)")
MAXC = CFG["max_body_chars"]


# ----------------------------------------------------------------------------- v2: làm sạch artefact
# Artefact do quá trình thu thập/tiền xử lý của từng corpus (không phải nội dung email) và tương quan với
# nguồn/nhãn -> mô hình có thể học "dấu vân tay" nguồn. Phát hiện qua rà soát token tập trung theo nguồn.
PLACEHOLDER_RE = re.compile(r"<\|[A-Z_]{2,30}\|>|\[(?:ADDRESS|DATE|EMAIL_ADDRESS|FILE_NAME|FILE_PATH|FINANCIAL_INFO|"
                            r"INITIALS|IP_ADDRESS|NAME|ORGANIZATION|PHONE_NUMBER|PRODUCT|REFERENCE_NUMBER|TIME|URL|"
                            r"USERNAME|VERSION|[A-Z]{2,20}_[A-Z_]{2,20})\]")      # MeAJOR: phân tách + ẩn danh hóa
QP_RE = re.compile(r"=([0-9A-F]{2})")                                            # quoted-printable chưa giải mã
NAZARIO_RCPT_RE = re.compile(r"(?i)(?:jose)?(?:@|%40)?monkey\.org|\bjose\b")   # người nhận của corpus Nazario
SCRUB_LOG: dict = {}


def _count(key, n=1):
    SCRUB_LOG[key] = SCRUB_LOG.get(key, 0) + n


def scrub_text(text: str, source: str) -> str:
    """Loại artefact tiền xử lý/thu thập khỏi subject/body (v2)."""
    if not text:
        return text
    if source == "meajor":
        text, n = PLACEHOLDER_RE.subn(" ", text)
        if n:
            _count("meajor_placeholders_removed", n)
    if len(QP_RE.findall(text[:20000])) >= 3:          # văn bản còn mã hóa QP (chủ yếu Nigerian/CLAIR)
        text = QP_RE.sub(lambda m: chr(int(m.group(1), 16)) if int(m.group(1), 16) >= 9 else " ", text)
        _count(f"qp_decoded_{source}")
    if source == "nazario":
        text, n = NAZARIO_RCPT_RE.subn(" ", text)
        if n:
            _count("nazario_recipient_tokens_removed", n)
    return text


# ----------------------------------------------------------------------------- helpers
def _clean_url(u: str) -> str:
    u = u.strip().strip(".,;:!?'\"").rstrip(">")
    if u.lower().startswith("www."):
        u = "http://" + u
    return u[:2000]


def html_to_text_and_stats(html: str) -> tuple[str, dict, list, list]:
    """Trả về (text, thống kê HTML, danh sách href, anchors[(text, href)])."""
    html = html[: 4 * MAXC]
    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception:  # pragma: no cover - lxml hiếm khi lỗi
        soup = BeautifulSoup(html, "html.parser")
    for t in soup(["style"]):
        t.decompose()
    anchors, hrefs = [], []
    image_link = 0
    for a in soup.find_all("a"):
        href = (a.get("href") or "").strip()
        if not href or href.startswith(("#", "mailto:", "javascript:")):
            continue
        hrefs.append(_clean_url(href))
        anchors.append([a.get_text(" ", strip=True)[:200], _clean_url(href)])
        if a.find("img") is not None:
            image_link = 1
    stats = {
        "html_len": len(html),
        "html_n_form": len(soup.find_all("form")),
        "html_n_script": len(soup.find_all("script")),
        "html_n_img": len(soup.find_all("img")),
        "html_n_iframe": len(soup.find_all("iframe")),
        "html_n_a": len(anchors),
        "html_n_input_pwd": len(soup.find_all("input", {"type": re.compile("password", re.I)})),
        "html_image_link": image_link,
    }
    for t in soup(["script"]):
        t.decompose()
    text = soup.get_text(" ", strip=True)
    return text, stats, hrefs, anchors


EMPTY_HTML = {"html_len": 0, "html_n_form": 0, "html_n_script": 0, "html_n_img": 0, "html_n_iframe": 0,
              "html_n_a": 0, "html_n_input_pwd": 0, "html_image_link": 0}


def _to_naive_utc(dt):
    if dt is None:
        return pd.NaT
    try:
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        if not (1995 <= dt.year <= 2026):
            return pd.NaT
        return pd.Timestamp(dt)
    except Exception:
        return pd.NaT


def _domain_of_addr(addr: str) -> str:
    _, a = parseaddr(addr or "")
    return a.split("@")[-1].lower().strip(">").strip() if "@" in a else ""


def _decode_part(part) -> str:
    try:
        payload = part.get_payload(decode=True)
        if payload is None:
            p = part.get_payload()
            return p if isinstance(p, str) else ""
        cs = part.get_content_charset() or "latin-1"
        try:
            return payload.decode(cs, errors="replace")
        except LookupError:
            return payload.decode("latin-1", errors="replace")
    except Exception:
        return ""


def build_record(*, email_id, source, subsource, label_original, label_binary, subject, body_text,
                 body_html="", headers_raw="", date=pd.NaT, sender_domain="", n_recipients=np.nan,
                 n_parts=np.nan, encoding_type="none", attachments=None, extra_urls=None) -> dict:
    """Chuẩn hóa một email về lược đồ thống nhất; trích URL từ text + href HTML."""
    subject = (subject or "")[:500]
    body_text = body_text or ""
    stats, hrefs, anchors = dict(EMPTY_HTML), [], []
    if not body_html and HTML_HINT_RE.search(body_text[:5000]):
        body_html = body_text  # CSV có HTML trong body
    if body_html:
        text_from_html, stats, hrefs, anchors = html_to_text_and_stats(body_html)
        if len(body_text.strip()) < 20 or body_text is body_html:
            body_text = text_from_html
    subject = scrub_text(subject, source)
    body_text = scrub_text(re.sub(r"\s+", " ", body_text), source)[:MAXC]
    if source == "nazario":
        anchors = [[NAZARIO_RCPT_RE.sub(" ", t), h] for t, h in anchors if "monkey.org" not in h.lower()]
        hrefs = [h for h in hrefs if "monkey.org" not in h.lower()]
    urls = [_clean_url(u) for u in URL_RE.findall(body_text)] + hrefs + list(extra_urls or [])
    seen, uniq = set(), []
    for u in urls:
        if source == "nazario" and "monkey.org" in u.lower():
            continue
        if u and u not in seen and len(u) > 7:
            seen.add(u)
            uniq.append(u)
    uniq = uniq[:100]
    try:
        date = pd.NaT if date is None or pd.isna(date) else _to_naive_utc(pd.Timestamp(date).to_pydatetime())
    except Exception:
        date = pd.NaT
    rec = {
        "email_id": email_id, "source": source, "subsource": subsource,
        "subject": subject, "body_text": body_text, "headers_raw": headers_raw[:20000],
        "urls": uniq, "anchors": json.dumps(anchors[:100]),
        "label_original": str(label_original), "label_binary": int(label_binary),
        "has_url": int(len(uniq) > 0), "has_header": int(bool(headers_raw)), "n_urls": len(uniq),
        "date": date, "sender_domain": sender_domain or "", "n_recipients": n_recipients,
        "n_parts": n_parts, "encoding_type": (encoding_type or "none").lower()[:30],
        "attachments": list(attachments or [])[:50], "has_html": int(bool(body_html)),
    }
    rec.update(stats)
    return rec


def parse_raw_message(raw: bytes | str, **meta) -> dict | None:
    """Parse một email thô (RFC 822) -> record."""
    try:
        if isinstance(raw, str):
            msg = email.message_from_string(raw, policy=email.policy.compat32)
        else:
            msg = email.message_from_bytes(raw, policy=email.policy.compat32)
    except Exception:
        return None
    try:
        subject = str(email.header.make_header(email.header.decode_header(msg.get("Subject", "") or "")))
    except Exception:
        subject = str(msg.get("Subject", "") or "")
    if "FOLDER INTERNAL DATA" in subject:
        return None
    texts, htmls, attachments, n_parts = [], [], [], 0
    enc = (msg.get("Content-Transfer-Encoding") or "none").strip()
    for part in msg.walk():
        if part.is_multipart():
            continue
        n_parts += 1
        ctype = part.get_content_type()
        fname = part.get_filename()
        disp = str(part.get("Content-Disposition") or "").lower()
        if fname or "attachment" in disp:
            attachments.append(str(fname or "unnamed"))
            continue
        if ctype == "text/plain":
            texts.append(_decode_part(part))
        elif ctype == "text/html":
            htmls.append(_decode_part(part))
        if enc == "none":
            enc = (part.get("Content-Transfer-Encoding") or "none").strip()
    header_lines = [f"{k}: {v}" for k, v in msg.items()]
    headers_raw = "\n".join(header_lines)
    try:
        date = parsedate_to_datetime(msg.get("Date")) if msg.get("Date") else None
    except Exception:
        date = None
    rcpts = getaddresses([str(v) for v in (msg.get_all("To", []) + msg.get_all("Cc", []))])
    return build_record(
        subject=subject, body_text="\n".join(texts), body_html="\n".join(htmls), headers_raw=headers_raw,
        date=date if date is not None else meta.pop("fallback_date", pd.NaT),
        sender_domain=_domain_of_addr(str(msg.get("From", ""))),
        n_recipients=len([a for _, a in rcpts if a]), n_parts=n_parts, encoding_type=enc,
        attachments=attachments, **{k: v for k, v in meta.items() if k != "fallback_date"})


# ----------------------------------------------------------------------------- loaders
def load_spamassassin() -> list[dict]:
    d = DATA_RAW / "spamassassin"
    recs = []
    for tb in sorted(d.glob("*.tar.bz2")):
        is_spam = "spam" in tb.name
        sub = "spamassassin_spam" if is_spam else "spamassassin_ham"
        with tarfile.open(tb, "r:bz2") as tf:
            members = [m for m in tf.getmembers() if m.isfile() and not m.name.endswith("cmds")]
            for m in tqdm(members, desc=tb.name, leave=False):
                raw = tf.extractfile(m).read()
                r = parse_raw_message(raw, email_id=f"sa_{tb.stem}_{Path(m.name).name[:12]}", source="spamassassin",
                                      subsource=sub, label_original="spam" if is_spam else "ham",
                                      label_binary=-1 if is_spam else 0)
                if r:
                    recs.append(r)
    return recs


SKIPPED_FILES: list[str] = []
NAZARIO_YEAR = {"phishing0.mbox": 2005, "phishing1.mbox": 2005, "phishing2.mbox": 2006,
                "phishing3.mbox": 2007, "20051114.mbox": 2005}


def load_nazario() -> list[dict]:
    d = DATA_RAW / "nazario"
    recs = []
    for f in sorted(p for p in d.iterdir() if p.is_file() and not p.name.endswith(".txt")):
        m = re.search(r"(\d{4})$", f.name)
        year = int(m.group(1)) if m else NAZARIO_YEAR.get(f.name, 2005)
        try:
            with open(f, "rb") as fh:
                fh.read(1)
        except OSError as e:
            # Thường do phần mềm diệt virus chặn file chứa mẫu mã độc thật -> bỏ qua, ghi log
            print(f"[parse][CẢNH BÁO] không đọc được {f.name}: {e}. Bỏ qua file này.")
            SKIPPED_FILES.append(f.name)
            continue
        box = mailbox.mbox(str(f), create=False)
        for i, key in enumerate(tqdm(box.keys(), desc=f.name, leave=False)):
            try:
                raw = box.get_bytes(key)
            except Exception:
                continue
            r = parse_raw_message(raw, email_id=f"nz_{f.name}_{i}", source="nazario", subsource="nazario",
                                  label_original="phishing", label_binary=1,
                                  fallback_date=pd.Timestamp(year=year, month=7, day=1))
            if r:
                # năm của file mbox đáng tin hơn header Date bị giả mạo
                if pd.isna(r["date"]) or abs(r["date"].year - year) > 1:
                    r["date"] = pd.Timestamp(year=year, month=7, day=1)
                recs.append(r)
        box.close()
    return recs


def _cap(df: pd.DataFrame, key: str, label_col: str, seed: int = 0) -> pd.DataFrame:
    cap = CFG["max_per_subsource"].get(key)
    if cap is None or len(df) <= cap:
        return df
    frac = cap / len(df)
    keep = []
    for _, idx in df.groupby(label_col).groups.items():
        idx = pd.Index(idx)
        n = max(1, int(round(len(idx) * frac)))
        keep.append(pd.Series(idx).sample(n=n, random_state=seed).values)
    return df.loc[np.sort(np.concatenate(keep))]


def load_kaggle_mirror() -> list[dict]:
    d = DATA_RAW / "kaggle"
    df = pd.concat([pd.read_parquet(p) for p in sorted(d.glob("seven_*.parquet"))], ignore_index=True)
    recs = []
    for name, key in [("CEAS-08", "kaggle_ceas08"), ("Enron", "kaggle_enron"), ("Ling", "kaggle_ling")]:
        part = df[df.dataset_name == name].copy()
        part = _cap(part, key, "label")
        for i, r in enumerate(tqdm(part.itertuples(index=False), total=len(part), desc=name, leave=False)):
            rcv = str(r.receiver) if isinstance(r.receiver, str) else ""
            recs.append(build_record(
                email_id=f"kg_{key}_{i}", source="kaggle", subsource=key,
                label_original=f"{name}:{r.label}", label_binary=int(r.label),
                subject=r.subject if isinstance(r.subject, str) else "",
                body_text=r.text if isinstance(r.text, str) else "",
                date=r.date if not pd.isna(r.date) else pd.NaT,
                sender_domain=_domain_of_addr(r.sender) if isinstance(r.sender, str) else "",
                n_recipients=len([x for x in re.split(r"[,;]", rcv) if "@" in x]) if rcv else np.nan))
    # Nigerian Fraud (CLAIR) - chỉ lấy lớp FRAUD như Kaggle
    cl = pd.concat([pd.read_json(p, lines=True) for p in sorted((DATA_RAW / "clair").glob("*.json"))],
                   ignore_index=True)
    cl = cl[cl.label == "FRAUD"].drop_duplicates("text")
    cl = _cap(cl, "kaggle_nigerian", "label")
    for i, r in enumerate(cl.itertuples(index=False)):
        recs.append(build_record(email_id=f"kg_nigerian_{i}", source="kaggle", subsource="kaggle_nigerian",
                                 label_original="Nigerian:FRAUD", label_binary=1, subject="", body_text=r.text))
    return recs


def load_meajor() -> list[dict]:
    df = pd.read_parquet(DATA_RAW / "meajor" / "meajor_cleaned_preprocessed.parquet.gzip")
    df = df[df.label.notna()].copy()
    df["label"] = df.label.astype(int)
    df = _cap(df, "meajor", "label")
    recs = []
    for i, r in enumerate(tqdm(df.itertuples(index=False), total=len(df), desc="MeAJOR", leave=False)):
        urls = [u for u in str(r.urls).split("\n") if u and u != "nan"] if isinstance(r.urls, str) else []
        ctypes = str(r.content_types or "")
        atts = [a for a in str(r.attachment_types).split(";") if a and a != "nan"] if isinstance(r.attachment_types, str) else []
        body = r.body if isinstance(r.body, str) else ""
        body = body.replace("<|URL|>", " ").replace("<|PHONE|>", " ").replace("<|EMAIL|>", " ")
        try:
            date = pd.Timestamp(r.date)
        except Exception:
            date = pd.NaT
        rec = build_record(
            email_id=f"mj_{i}", source="meajor", subsource=f"meajor_{r.source}",
            label_original=f"{r.source}:{r.label}", label_binary=int(r.label),
            subject=r.subject if isinstance(r.subject, str) else "", body_text=body, date=date,
            sender_domain=str(r.sender_domain or "") if isinstance(r.sender_domain, str) else "",
            n_recipients=1 if isinstance(r.receiver, str) else np.nan,
            n_parts=len([c for c in ctypes.split(";") if c]) + int(r.attachment_count or 0),
            attachments=atts or (["unnamed"] * int(r.attachment_count or 0)), extra_urls=urls)
        rec["has_html"] = int("text/html" in ctypes or rec["has_html"])
        recs.append(rec)
    return recs


def load_ood_ai() -> pd.DataFrame | None:
    """Tập OOD-AI tùy chọn (vd. Opara et al. 2025, Greco et al.) do người dùng tự đặt vào
    data/raw/ood_ai/*.csv với cột: subject (tùy chọn), body, label (1=phishing,0=legit)."""
    d = DATA_RAW / "ood_ai"
    files = sorted(d.glob("*.csv")) if d.exists() else []
    if not files:
        return None
    recs = []
    for f in files:
        df = pd.read_csv(f)
        body_col = next(c for c in df.columns if c.lower() in ("body", "text", "email", "content"))
        for i, r in df.iterrows():
            recs.append(build_record(email_id=f"ood_{f.stem}_{i}", source="ood_ai", subsource=f.stem,
                                     label_original=str(r.get("label", 1)), label_binary=int(r.get("label", 1)),
                                     subject=str(r.get("subject", "") or ""), body_text=str(r[body_col])))
    return finalize(pd.DataFrame(recs))


def finalize(df: pd.DataFrame) -> pd.DataFrame:
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["year"] = df["date"].dt.year.astype("float")
    for c in ("n_recipients", "n_parts"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.reset_index(drop=True)


def load_all() -> pd.DataFrame:
    parts = []
    for name, fn in [("spamassassin", load_spamassassin), ("nazario", load_nazario),
                     ("kaggle", load_kaggle_mirror), ("meajor", load_meajor)]:
        recs = fn()
        print(f"[parse] {name}: {len(recs)} email")
        parts.extend(recs)
    df = finalize(pd.DataFrame(parts))
    # Nazario: áp giới hạn nếu cấu hình (chế độ nhanh)
    cap = CFG["max_per_subsource"].get("nazario")
    if cap is not None:
        nz = df[df.subsource == "nazario"]
        if len(nz) > cap:
            df = df.drop(nz.sample(n=len(nz) - cap, random_state=0).index)
    for key in ("spamassassin_ham", "spamassassin_spam"):
        cap = CFG["max_per_subsource"].get(key)
        s = df[df.subsource == key]
        if cap is not None and len(s) > cap:
            df = df.drop(s.sample(n=len(s) - cap, random_state=0).index)
    return df.reset_index(drop=True)


if __name__ == "__main__":
    out = load_all()
    out.to_parquet(DATA_PROC / "parsed.parquet")
    print(out.groupby(["source", "subsource", "label_binary"]).size())

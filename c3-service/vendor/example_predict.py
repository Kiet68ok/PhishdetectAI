"""Ví dụ suy luận một email .eml bằng mô hình C3-Phish đã huấn luyện (seed 0) - nền cho API Web App (O5).

Chạy:  python example_predict.py duong_dan/mail.eml
       python example_predict.py            (không tham số: dùng 2 email mẫu tự tạo)
"""
from __future__ import annotations

import json
import sys

import joblib

from c3phish.config import MODELS
from c3phish.io_parse import parse_raw_message
from c3phish.predictor import C3Predictor
from c3phish.text_models import BertEncoder

DEMO = [
    b"From: \"PayPal Security\" <service@paypa1-secure.xyz>\nTo: user@example.com\nSubject: Your account has been "
    b"limited\nContent-Type: text/html\n\n<html><body>Dear customer, we noticed unusual activity. Please "
    b"<a href=\"http://192.168.10.5/paypal/login.php?verify=1\">www.paypal.com</a> to verify your account within "
    b"24 hours or it will be suspended.</body></html>",
    b"From: Alice <alice@university.edu>\nTo: bob@university.edu\nSubject: Re: meeting notes\n\nHi Bob,\n"
    b"Thanks for the notes from yesterday. I will send the revised draft of chapter 3 on Friday.\nBest, Alice",
]


def main():
    pk = joblib.load(MODELS / "seed0_models.joblib")
    pred = C3Predictor(pk["c3"], BertEncoder(), mode="casc")
    raws = [open(p, "rb").read() for p in sys.argv[1:]] or DEMO
    recs = [parse_raw_message(r, email_id=f"in{i}", source="api", subsource="api", label_original="?",
                              label_binary=-1) for i, r in enumerate(raws)]
    for rec, out in zip(recs, pred.predict(recs, explain=True)):
        print(f"--- {rec['subject'][:70]}")
        print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

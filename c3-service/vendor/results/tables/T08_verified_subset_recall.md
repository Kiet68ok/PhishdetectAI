**Phishing recall at α=1% by subset (task=verified), mean over seeds**

| model | S0_no_url | S1_has_url | src:kaggle_ceas08 | src:kaggle_enron | src:kaggle_ling | src:kaggle_nigerian | src:meajor_trec5 | src:meajor_trec6 | src:meajor_trec7 | src:nazario | src:spamassassin_ham |
|---|---|---|---|---|---|---|---|---|---|---|---|
| B0-G | 0.6843 | 0.9879 |  |  |  | 0.7068 |  |  |  | 0.9796 |  |
| B1 | 0.984 | 0.9897 |  |  |  | 0.9911 |  |  |  | 0.9849 |  |
| B2 | 0.0 | 0.951 |  |  |  | 0.2667 |  |  |  | 0.7957 |  |
| B3 | 0.9689 | 0.9867 |  |  |  | 0.9809 |  |  |  | 0.979 |  |
| B4 DistilBERT-FT | 0.9939 | 0.9964 |  |  |  | 0.9986 |  |  |  | 0.9932 |  |
| B5 RoBERTa-FT | 0.9967 | 0.996 |  |  |  | 0.9986 |  |  |  | 0.9948 |  |
| B6 LLM zero-shot | 0.7956 | 0.4771 |  |  |  | 0.9119 |  |  |  | 0.3923 |  |
| C3-Casc | 1.0 | 0.9997 |  |  |  | 1.0 |  |  |  | 0.9997 |  |
| C3-Full | 1.0 | 0.9997 |  |  |  | 1.0 |  |  |  | 0.9997 |  |
| C3-T1 | 0.9986 | 0.9997 |  |  |  | 1.0 |  |  |  | 0.9988 |  |
| C3-noH-Casc | 0.9986 | 0.9994 |  |  |  | 1.0 |  |  |  | 0.9985 |  |

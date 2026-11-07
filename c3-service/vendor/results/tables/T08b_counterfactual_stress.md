**URL-removal counterfactual on test phishing with URLs, and weak-text stress test (for weak-text rows the three columns are MCC, S0 recall, S1 recall)**

| model | recall_original / mean | recall_original / std | recall_url_removed / mean | recall_url_removed / std | drop / mean | drop / std |
|---|---|---|---|---|---|---|
| B0-G | 0.8571 | 0.0143 | 0.4704 | 0.0232 | 0.3867 | 0.0123 |
| B1 (content only) | 0.975 | 0.0044 | 0.9724 | 0.0061 | 0.0026 | 0.0019 |
| C3-T1 (aware) | 0.9932 | 0.0019 | 0.9872 | 0.0008 | 0.006 | 0.0024 |
| C3-T1 (zero-fill) | 0.9943 | 0.0016 | 0.9865 | 0.0023 | 0.0078 | 0.0025 |
| weak-text C3-T1 (aware) | 0.989 | 0.002 | 0.9666 | 0.0047 | 0.0224 | 0.0047 |
| weak-text C3-T1 (zero-fill) | 0.9897 | 0.0013 | 0.966 | 0.0041 | 0.0238 | 0.0032 |
| weak-text aware (MCC / S0 / S1) | 0.9541 | 0.0015 | 0.9303 | 0.0065 | 0.989 | 0.002 |
| weak-text zero-fill (MCC / S0 / S1) | 0.9536 | 0.0012 | 0.9287 | 0.0057 | 0.9897 | 0.0013 |

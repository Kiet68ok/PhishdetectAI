# C3-Phish v2: kết quả chạy lại thực nghiệm sau review

- Thư mục v1 (`../C3Phish_experiment`) được giữ nguyên. v2 dùng chung dữ liệu gốc qua symlink `data/raw`.
- Máy chạy: AMD Ryzen 9 9950X (đo độ trễ với 8 luồng), 123 GB RAM, RTX 4070 12 GB (chỉ dùng cho fine-tune, LLM và embedding offline). Linux, Python 3.12.3.
- Phiên bản thư viện giống v1, gồm torch 2.14.1, transformers 5.18.0, scikit-learn 1.9.1 và xgboost 3.2.0.
- Bảng chi tiết nằm trong `results/tables/` (CSV + MD), tổng hợp ở `results/REPORT_v2.md`, hình ở `results/figures/`.
- Mọi số liệu là trung bình ± độ lệch chuẩn qua 5 seed (thực nghiệm chính, ablation, tác vụ verified) hoặc 3 seed (LOSO, temporal, benchmark 3×3).

## 1. Đối chiếu góp ý review → thay đổi → kết quả

| Góp ý | Thay đổi trong v2 | Kết quả |
|---|---|---|
| A1. Nhãn "phishing" phần lớn là spam | Thêm tác vụ **verified** (lớp dương chỉ gồm Nazario + Nigerian/CLAIR; lớp âm là mọi email hợp lệ), 5 seed, đủ mọi baseline | C3-Casc: MCC 0,970 ± 0,006; recall@α=0,1% 0,997. DistilBERT-FT: 0,972 / 0,980. RoBERTa-FT: 0,970 / 0,986. Trên tác vụ này C3 **không hơn** baseline transformer về MCC, chỉ hơn về recall ở FPR chặt (T03_verified, T12_verified) |
| A2. Nhiễu theo nguồn, artefact | (i) Bỏ `<\|EMAIL_SEPARATOR\|>` và 718 nghìn placeholder ẩn danh hóa của MeAJOR; (ii) giải mã quoted-printable còn sót (2.000 email Nigerian); (iii) xóa địa chỉ người nhận `jose@monkey.org` của Nazario (5.240 lần xuất hiện, **phát hiện mới**); (iv) thêm biến thể **C3-noH** (tắt kênh header) | Tác vụ main: C3-noH ≈ C3 (ΔMCC 0,0006). **Temporal: tắt header làm recall@α=0,1% giảm từ 0,883 xuống 0,698** và recall@1% năm 2024–2025 giảm từ 0,98 xuống 0,94, nên một phần kết quả temporal của v1 đến từ nhiễu header. Text vẫn còn dấu vết năm (2023–2025 nghiêng về phishing, 2002/2008 nghiêng về hợp lệ) |
| A3. Baseline yếu | Thêm B4 DistilBERT fine-tune, B5 RoBERTa-base fine-tune, B6 LLM zero-shot (Qwen3-4B-Instruct-2507). Thêm **C3-FT** (kênh T2 = DistilBERT fine-tune, logit OOF 5 fold) | Main: B5 0,980 > C3-Casc 0,975 (B5 hơn ở 3/5 seed). **C3-FT-Casc 0,982 ≈ B5 0,980** (CI chứa 0 ở 4/5 seed); recall@0,1% 0,934 so với 0,927. **Độ trễ CPU: C3-FT-Casc 13,4 ms, RoBERTa 47,5 ms, DistilBERT-FT 24,6 ms.** LLM zero-shot yếu (MCC 0,67) |
| A4. Đóng góp chưa được thực nghiệm ủng hộ | Ablation trên 5 seed; stress test văn bản yếu (subject + 20 từ đầu); phản thực tế xóa URL khỏi phishing có URL | **Chỉ báo kênh: không có tác dụng đo được** (MCC 0,9752 so với 0,9750; phản thực tế: recall giảm 0,006 so với 0,008; văn bản yếu: như nhau). **Hiệu chỉnh: không có tác dụng** với C3. Ngược lại, **B0-G sụp đổ khi xóa URL** (recall 0,857 → 0,470) |
| A4. Cascade làm mất lợi ích DistilBERT ở FPR chặt | τ chọn riêng cho α=0,1% và 1%; lưới 8×8 | Ở α=0,1%, **không cấu hình nào được chấp nhận** ở mọi seed, nên cascade tự quay về mô hình đầy đủ (không mất recall, nhưng không tiết kiệm chi phí). Ở α=1%: cascade xử lý sớm 94–98% email, ΔAcc ≤ 0,04 điểm % |
| A4. LTT không bao giờ "chặn" | Lưới 8×8 | 6–20/64 cấu hình được chấp nhận, nên ràng buộc thực sự có tác dụng. Tác vụ verified: không cấu hình nào đạt (V_casc ≈ 2.800 < khoảng 3.900 email thoát sớm cần cho ε=0,2%) |
| A5. FPR của cascade chưa được chứng minh | Thêm rủi ro thứ hai trong LTT: tỷ lệ email hợp lệ "bị lật thành phishing do thoát sớm" ≤ ε0 = 0,5% (Bonferroni trên 2\|G\|). Hệ quả: FPR_casc ≤ FPR_full + ε0 với xác suất ≥ 1−δ | Trên test: 0–1 email bị lật mỗi seed; FPR_casc ≤ FPR_full ở mọi seed |
| A5. Property 1 "deterministic" | Đặt tham số LSH tường minh b=25, r=5; kiểm tra rò rỉ bằng **so sánh vét cạn mọi cặp train × test trên GPU** | **v1 dùng mặc định b=9, r=13, bỏ sót khoảng 60% cặp có J=0,8.** v2: P(bỏ sót) = 4,9·10⁻⁵ tại J=0,8; số cụm nhiều email tăng từ 2.748 lên 3.148. Rò rỉ: chia theo campaign 0%, chia ngẫu nhiên 11,9%, giao thức B0 gốc 10,8% |
| A5. Campaign xuyên nguồn trong LOSO | Loại khỏi pool huấn luyện các email thuộc campaign bắc cầu sang nguồn bị giữ lại | 113 campaign xuyên nguồn (365 email); mỗi fold loại bỏ 24–218 email |
| A5. LOSO fold Nazario+SA không có header | Ghi nhận `header_channel_trained=False` | C3 = C3-noH ở fold này |
| A5. McNemar p cực nhỏ | Bootstrap theo campaign cho **hiệu** giữa từng cặp mô hình (T12) | Giữ McNemar làm phụ (T12b) |
| A7. Antivirus chặn Nazario | Chạy trên Linux | Đủ 16 tệp: 6.481 email Nazario (v1: 4.951), các năm 2004–2007 và 2015–2025 |
| B. Thống kê một seed | LOSO, temporal, benchmark: 3 seed; ablation: 5 seed | |
| B. Throughput C3-Full batch 64 thấp | Kiểm tra: DistilBERT 256 token trên CPU bị giới hạn bởi tính toán, batch gần như không giúp (≈30 email/s ở cả batch 1 và 64) | Không phải lỗi |
| B. Lệch 1 email | Có 1 email spam phụ trợ trùng với một email của tập chính và bị loại khỏi tập phụ | Đã ghi vào nhật ký M0 |
| Reproducibility | `results/tables/raw_data_manifest.json` (SHA-256 mọi tệp gốc) | |

## 2. Các phát hiện mới cần đưa vào bản thảo

1. **Đảm bảo FPR, trường hợp vượt nhẹ.** Ở α=1%, FPR thực nghiệm của C3-Casc là 1,23% ± 0,24% (C3-T1 1,23%, B1 1,20%), nhưng của DistilBERT-FT là 1,03% và C3-FT-Casc 1,09%.
   - Phân tích chia lại (T05b): gộp email hợp lệ của cal và test rồi chia lại ngẫu nhiên 200 lần theo campaign thì FPR trung bình là **1,00%**, đúng như Mệnh đề 1.
   - Cặp fold thực tế do StratifiedGroupKFold tạo ra lại luôn nằm ở phân vị 66–95.
   - Kết luận: phương pháp hợp lệ khi tập cal được rút ngẫu nhiên theo campaign. Fold dựng bằng thuật toán tham lam phân tầng thì không hoán đổi hoàn toàn được. Khuyến nghị: tách tập cal bằng phép chia ngẫu nhiên theo campaign.
2. **Hiệu chỉnh lại ngưỡng khi đổi nguồn (T09c).**
   - Trước: FPR 2,7% (Kaggle), 11,6% (MeAJOR), 4,0% (Nazario+SA).
   - Sau, dùng 20% có nhãn của nguồn mới, không huấn luyện lại: 0,83% / 0,85% / 0,63%.
   - Cái giá là recall giảm (0,84 → 0,67; 0,95 → 0,65; 0,69 → 0,46). Với Nazario+SA, phần hiệu chỉnh chỉ có khoảng 800 email hợp lệ, không đủ cho α=0,1% (cần ≥ 999).
3. **Cascade, độ trễ CPU** (Ryzen 9950X, 8 luồng, batch 1):
   - C3-T1 9,1 ms; C3-Full 37,7 ms; C3-Casc 12,2 ms (nhanh hơn 3,1 lần; dự đoán theo Mệnh đề 3 là 10,7 ms).
   - C3-FT-Full 37,8 ms; C3-FT-Casc 13,4 ms (nhanh hơn 2,8 lần).
   - B0-G 2,4 ms; DistilBERT-FT 24,6 ms; RoBERTa 47,5 ms.
4. **Spam phụ trợ:** C3-Casc gán nhãn phishing cho 78% spam SpamAssassin (B1: 89%), củng cố việc đổi framing sang "malicious/unsolicited".
5. **Benchmark 3×3** (3 seed): TF-IDF + SVM vẫn tốt nhất (MCC 0,963), DistilBERT đóng băng + XGBoost 0,926. Fine-tune (B4 0,975) vượt cả hai.

## 3. Kết quả chính (tác vụ main, 5 seed; T03_main_results)

| Mô hình | MCC | Recall@α=1% | FPR@α=1% | Recall@α=0,1% | FPR@α=0,1% |
|---|---|---|---|---|---|
| B0-G | 0,702 ± 0,008 | 0,681 | 0,95% | 0,396 | 0,07% |
| B1 TF-IDF+SVM | 0,956 ± 0,003 | 0,968 | 1,20% | 0,710 | 0,09% |
| B3 early fusion | 0,915 ± 0,011 | 0,924 | 1,04% | 0,709 | 0,11% |
| B4 DistilBERT-FT | 0,975 ± 0,004 | 0,986 | 1,03% | 0,843 | 0,10% |
| B5 RoBERTa-FT | 0,980 ± 0,002 | 0,991 | 1,11% | 0,927 | 0,07% |
| B6 LLM zero-shot | 0,671 ± 0,016 | 0,642 | 0,91% | 0,276 | 0,08% |
| C3-T1 | 0,972 ± 0,003 | 0,985 | 1,23% | 0,848 | 0,07% |
| C3-Casc | 0,975 ± 0,002 | 0,987 | 1,23% | 0,858 | 0,07% |
| C3-noH-Casc | 0,974 ± 0,003 | 0,987 | 1,29% | 0,853 | 0,07% |
| **C3-FT-Casc** | **0,982 ± 0,001** | **0,993** | 1,09% | **0,934** | 0,11% |

## 4. Đánh giá lại các claim của bản thảo

| Claim v1 | Trạng thái sau v2 |
|---|---|
| "MCC 0,979 so với 0,701 của B0-G" | Vẫn đúng (0,975 so với 0,702) nhưng **không còn là con số chính phù hợp**. Nên so với B1 (+0,019) và với transformer fine-tune |
| Chỉ báo kênh chống shortcut | **Không được ủng hộ** trên dữ liệu này, kể cả với stress test và phản thực tế. Nên hạ thành "safeguard" hoặc bỏ khỏi danh sách đóng góp; giữ phát hiện rằng mô hình đặc trưng thủ công (B0-G) học shortcut URL |
| Hiệu chỉnh cải thiện C3 | **Không được ủng hộ**; chỉ có ích cho baseline |
| FPR ≤ α | Đúng dưới chia ngẫu nhiên theo campaign (1,00%); vượt nhẹ (1,23%) với fold phân tầng nhóm. Cần viết lại S1 và phần thảo luận |
| Cascade giữ lợi ích DistilBERT, rẻ | Đúng ở α=1% (3,1× với DistilBERT đóng băng, 2,8× với bản fine-tune, ΔAcc ≈ 0). Ở α=0,1% cascade tự tắt |
| Temporal recall 99,2% | Còn 98,9%, nhưng **phụ thuộc kênh header** (không có header: 95,8%; ở α=0,1%: 0,70 so với 0,88) |
| "Faithful reimplementation" | Nên bỏ; B0 đạt 90,8% theo giao thức gốc so với 99,53% được báo cáo |

## 5. Chạy lại

```
./run_all.sh           # hoặc từng bước: prepare_data → gpu_queue.sh → cpu_queue2.sh
```
Thứ tự: `prepare_data.py` → (GPU) `fine_tune.py` (main OOF, verified, RoBERTa, LOSO/temporal) + `llm_score.py` → `run_benchmark3x3.py` → `run_experiments.py --task main|verified` → `run_generalization.py` → `run_conformal_resplit.py` → `run_explain.py` → `run_latency.py` (khi máy rảnh) → `make_report_v2.py`.
Tổng thời gian khoảng 8 giờ (GPU khoảng 6 giờ, trong đó LLM 1,3 giờ).

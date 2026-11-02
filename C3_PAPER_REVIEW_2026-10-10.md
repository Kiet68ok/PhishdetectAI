# Đọc tài liệu C3-Phish và đối chiếu PhishDetect

Ngày đọc: 10/10/2026. Đã đọc 37 trang của `C:\Users\dotha\OneDrive\Desktop\srs\c3phish_vi.pdf`, gồm phương pháp, thực nghiệm, thảo luận, phụ lục và danh mục tham khảo; xem trực tiếp sơ đồ, thuật toán và các bảng chính trong PDF. Không kiểm chứng độc lập các công trình trong danh mục tham khảo.

SHA-256 PDF: `b120cdbacbd33d13c6ffc0d31b4accd7951e5585667128ae9dc3e1175322f727`.

Các con số dưới đây được **tài liệu của thầy báo cáo**, không phải kết quả vừa huấn luyện hay đo lại trên máy này. Việc đọc tài liệu không đồng nghĩa hoàn thành kiểm thử toàn bộ PhishDetect.

## 1. Phạm vi nghiên cứu

Đối tượng chính là **email**, kết hợp văn bản, URL, header và cấu trúc thân thư. Tác vụ `main` phân biệt thư độc hại/không mong muốn với thư hợp lệ; lớp dương có nhiều spam. Tác vụ `verified` giới hạn lớp dương ở phishing Nazario và lừa đảo Nigeria đã xác minh (trang 15–16, 30).

Chức năng kiểm tra một URL riêng của PhishDetect dùng lại kênh URL; nó không phải toàn bộ bộ phát hiện email đã được đánh giá trong bài. Không gán MCC/recall của C3-FT-Casc cho URL scanner hoặc extension.

## 2. Luồng mô hình cần giữ nguyên

| Thành phần | Theo tài liệu | Trang |
|---|---|---|
| M0 | Làm sạch artefact, khử trùng, gom chiến dịch bằng MinHash/LSH, chia dữ liệu theo chiến dịch | 9–10 |
| M1 | URL: XGBoost; header và cấu trúc thân thư: Random Forest; văn bản rẻ: TF-IDF + SVM; văn bản tầng 2: DistilBERT đóng băng hoặc tinh chỉnh | 10–11 |
| M2 | Logistic meta-learner hợp nhất logit out-of-fold, có chỉ báo kênh vắng mặt | 11–12 |
| M3 | Hiệu chỉnh điểm và chọn ngưỡng conformal trên email hợp lệ trong tập calibration | 12 |
| M4 | Cascade; Learn-then-Test chọn điều kiện thoát sớm theo từng điểm vận hành | 13–15 |
| M5 | Đóng góp các kênh vào tầng 1; TreeSHAP trong kênh cây; trọng số × TF-IDF cho cụm từ | 14 |

**Chính sách ba vùng của ứng dụng** nằm trong Thuật toán 2, trang 15:

1. Tính điểm tầng 1. Dùng điều kiện thoát sớm đã chứng nhận ở mức α = 1%; nếu không thoát thì tính tầng 2.
2. Xác định cờ chính ở mức 1% bằng ngưỡng tương ứng với tầng được dùng.
3. Nếu cờ chính bật, luôn cần điểm tầng 2 để xét cờ chặt α = 0,1%. Không có cấu hình cascade nào được chứng nhận ở mức chặt này trong thực nghiệm báo cáo.
4. Không bật cờ chính → `safe`; chỉ bật cờ chính → `suspicious`; bật cờ chặt → `malicious`.

Không thay chính sách này bằng các mốc phần trăm 30/70 hay ngưỡng 0,5 cho email. Dấu so sánh conformal là `>`.

Đã đối chiếu với `c3-service/vendor/webapp/engine.py`: `need2 = (~exit_) | flag1` và cách tính hai cờ phù hợp luồng trên. Điểm trả về `score` vẫn có thể là `p_stage1` khi tầng 2 đã chạy để xét cờ chặt. Không suy ra nguồn của `score` chỉ từ `decided_by`, cũng không tự đổi nó sang `p_stage2`.

## 3. Kết quả nghiên cứu đáng trình bày

| Nội dung | Số liệu tài liệu báo cáo | Phạm vi |
|---|---|---|
| Dữ liệu | 96.183 email; 86.955 chiến dịch | Sau giao thức M0, trang 15–16 |
| C3-FT-Casc | MCC 0,982 ± 0,001; F1 0,991; recall tại ngưỡng α = 0,1% là 0,934 | Tác vụ main, trung bình 5 seed; Bảng 6, trang 19 |
| C3-FT-Casc | FPR thực nghiệm ở ngưỡng α = 1% là 1,09% | Bảng 6; đây không phải FPR luôn bằng 1% |
| Chi phí CPU | C3-FT-Casc 13,4 ms/email; RoBERTa-FT 47,5 ms/email | Benchmark Ryzen 9 9950X, 8 luồng; Bảng 12, trang 23 |
| Kiểm chứng ứng dụng gốc | 9.618 email seed 0; quyết định khớp 100% với kết quả đã lưu | Tác giả báo cáo, trang 31 |

MCC 0,982 **không phải accuracy 98,2%**. Recall 0,934 là tỷ lệ phát hiện lớp dương trong thiết lập kiểm thử tương ứng, không phải xác suất của email người dùng vừa nhập. Độ trễ benchmark không phải cam kết độ trễ HTTP của web: HTTP còn có tiền xử lý, giải thích, database và môi trường phần cứng khác.

## 4. Các giới hạn ảnh hưởng trực tiếp đến giao diện

- **Định dạng đầu vào:** trang 31 cho biết khi chỉ giữ tiêu đề/thân thư, mất header/HTML, FPR ở α = 1% tăng lên 1,54% và recall ở α = 0,1% giảm từ 0,949 xuống 0,886 trong kiểm tra được báo cáo. Cần ưu tiên tùy chọn `.eml`/raw khi có email gốc, và nói rõ form nhập text cung cấp ít tín hiệu hơn.
- **Mục tiêu FPR có điều kiện:** phụ thuộc quan hệ giữa tập calibration và luồng dữ liệu mới. Dưới dịch chuyển nguồn, FPR của C3-Casc lên 2,8–11,6% ở mục tiêu 1%. Hiệu chỉnh lại giảm FPR nhưng mất recall (trang 26, 28–30).
- **Ý nghĩa nhãn:** `malicious` có thể bao gồm spam; không chuyển mọi kết quả này thành khẳng định “phishing đã xác nhận”.
- **Giải thích:** thanh đóng góp kênh giải thích tầng 1, không phải toàn bộ DistilBERT hay SHAP của toàn cascade. Đóng góp TreeSHAP URL và đóng góp meta dùng các mô hình/phạm vi khác nhau.
- **Thoát sớm:** tầng 2 có thể bị bỏ qua đúng thiết kế; không hiển thị điểm tầng 2 giả hoặc coi thiếu điểm đó là lỗi.
- **Tác động vận hành:** tài liệu mô tả giao thư/cảnh báo/cách ly như chính sách triển khai. PhishDetect hiện là hệ thống phân tích; hiển thị verdict không đồng nghĩa đã chặn URL hay cách ly email.
- **Kết quả âm:** không trình bày chỉ báo kênh và hiệu chỉnh hậu kiểm như cải thiện hiệu năng đã được chứng minh; H3/H4 không được ủng hộ trong bộ thí nghiệm này (trang 25, 28, 30).

## 5. Đối chiếu với mã nguồn tích hợp hiện có

| Hạng mục | Quan sát từ mã nguồn | Việc cần giữ khi hoàn thiện |
|---|---|---|
| Model email | `webapp.Engine` gốc; hai lựa chọn `c3-ft`/`c3` | Giữ artifacts, thuật toán và ngưỡng của bên ATTT |
| Input | `EmailScanPage` có compose/raw/.eml, đã nhắc `.eml` giữ header/MIME | Kiểm thử cả ba định dạng và giải thích khác biệt, không chỉ demo text |
| Kết quả email | `C3AnalysisPanel` trình bày hai tầng, hai cờ, link/header; có ghi chú phạm vi | Kiểm thử nhãn/điểm/giải thích ở cả 3 vùng; giữ đúng cờ từ backend |
| URL độc lập | `predictor_service.py` dùng `engine.models['c3']['m'].fU.m`; ngưỡng ứng dụng mặc định 0,5; không truy cập website | Ghi rõ là URL channel, chưa hiệu chỉnh riêng cho URL; không áp dụng bảo đảm email |
| Lịch sử | Backend lưu snapshot quyết định/giải thích | Xem lại phải giữ kết quả và độ chính xác điểm, không chạy model mới |
| Tái lập bảng | `webapp/reproduce.py` tính lại từ predictions đã lưu; main 12 dòng, verified 9 dòng | Nói đúng phạm vi 21 dòng hỗ trợ. Bảng 6 PDF có thêm B2; không gọi 21 dòng là mọi ô của hai bảng |
| Hiệu chỉnh lại | Ứng dụng gốc có chức năng; PhishDetect hiện không mở endpoint thay ngưỡng dùng chung | Phân biệt rõ trong báo cáo tính năng đã tích hợp và tính năng thí nghiệm gốc |

Đây là đối chiếu source với tài liệu; không thay thế kết quả kiểm thử trình duyệt của bản giao diện đang sửa.

## 6. Phân biệt ba mức “chạy lại”

1. **Tái tính bảng từ predictions có sẵn:** dùng reproduction trong Model Lab; không huấn luyện, không chứng minh model vừa chạy lại toàn bộ.
2. **Chạy lại inference từ artifacts:** dùng model hiện có trên các record gốc rồi so với prediction đã lưu. Báo cáo local `c3-service/runtime-reports/validation-2026-10-10.json` hiện ghi 64 record, khớp 64/64 cả hai cờ, điểm tầng 1 sai khác 0; chưa phải kiểm tra lại toàn bộ 9.618 record của tác giả.
3. **Tái thực hiện toàn bộ nghiên cứu:** chuẩn bị dữ liệu, chia campaign, train/OOF, calibration, LTT, các baseline và đánh giá qua nhiều seed. Phụ lục trang 31–32 chỉ ra các script; không thể gọi vài lượt quét web là đã hoàn tất quy trình này. Tài liệu báo khoảng 8 giờ trên phần cứng của tác giả, không phải ước lượng cho máy người dùng.

Lời thầy trong ảnh yêu cầu đọc hiểu và theo phương pháp/thiết kế để chạy lại. Cần ghi rõ nhóm đã thực hiện mức nào và giữ kết quả chạy mới tách khỏi artifacts gốc. Không tự chạy `run_all.sh` hay thay model chỉ vì tài liệu có liệt kê các lệnh đó.

## 7. Dùng cho báo cáo phần Software Engineering

Phần SE nên mô tả hệ thống đã hiện thực theo SRS: kiến trúc React–FastAPI–C3–PostgreSQL–Redis; API contract; tài khoản/phân quyền; validation/lỗi dịch vụ; scan–history–explanation–feedback–admin; extension và kiểm thử các luồng thực tế.

Tài liệu C3 này cung cấp căn cứ cho hợp đồng tích hợp, ý nghĩa kết quả và thiết kế kiểm chứng. Nó không thay SRS, và không biến kết quả nghiên cứu của bên ATTT thành số đo do phần SE tự thực hiện. Báo cáo tách rõ nguồn số liệu: **tài liệu thầy**, **tái tính từ artifacts**, **inference local**, **kiểm thử hệ thống**.

Khi hoàn thiện giao diện kết quả, ưu tiên: verdict dễ nhìn, score có nhãn đúng, trạng thái hai tầng, bằng chứng theo kênh, nội dung đã quét, thời gian/model, lưu lịch sử/feedback/xuất báo cáo. Dùng giá trị thật trong response; không đổi model để tạo verdict mong muốn cho ví dụ demo.

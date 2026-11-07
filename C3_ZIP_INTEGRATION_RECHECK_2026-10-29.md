# Đối chiếu trực tiếp ZIP C3 với bản tích hợp — 29/10/2026

Kết luận: phần suy luận C3/C3-FT đang phục vụ web ở cổng 18000 tích hợp đúng với `webapp/engine.py` và `webapp/DEPLOY.md` trong ZIP thầy bàn giao, trong phạm vi các phép kiểm chứng dưới đây. Không phát hiện sai lệch điểm, zone, cờ quyết định hoặc cách dựng biểu đồ URL trong các đầu vào đã thử. Đây là xác nhận tính nhất quán tích hợp, không phải cam kết model phân loại đúng mọi website/email.

Đợt này chỉ kiểm tra và ghi báo cáo/artifact; không sửa ứng dụng, vendor, ZIP, model, ngưỡng hoặc cấu hình môi trường. Không build/restart container, không gọi route quét của backend thật. Mọi POST suy luận trực tiếp đều gửi đến C3, nơi không ghi lịch sử ứng dụng.

**1. File ZIP và thành phần được tích hợp**

Đọc trực tiếp `C:\Users\dotha\OneDrive\Desktop\srs\C3Phish_experiment_v2.zip`, kích thước **12.077.096.538 byte**. Đã giải nén từng tệp cần so sánh vào bộ nhớ qua `ZipFile.open`, tính SHA-256 và đối chiếu với vendor cùng manifest; không giải nén/ghi đè thư mục ATTT.

**106/106 tệp khớp ba bên ZIP ↔ vendor ↔ manifest**, tổng kích thước các tệp đã tích hợp 804.473.802 byte. Không chỉ dựa vào manifest tự có trong dự án.

| Thành phần DEPLOY.md yêu cầu | Đã có | Đối chiếu với ZIP |
|---|---:|---|
| `models/seed0_models.joblib` | 1 tệp | Khớp SHA-256 |
| `models/seed0_c3ft.joblib` | 1 tệp | Khớp SHA-256 |
| `models/ft_distilbert_seed0/` | 4 tệp | Tất cả khớp |
| `models/distilbert-base-uncased/` | 4 tệp | Tất cả khớp |
| `c3phish/` | 13 tệp | Tất cả khớp; không thiếu tệp nguồn gốc trong nhóm này |
| `webapp/` | 8 tệp | Tất cả khớp; không thiếu tệp nguồn gốc trong nhóm này |
| `results/raw/` | 10 tệp parquet | Tất cả khớp |

Không sao chép toàn bộ ZIP vào runtime. Trong nhóm `models/`, 4 tệp `ft_roberta_seed0/` và 89 tệp dưới `hf/` (cache model, Qwen/RoBERTa, lock/log…) không nằm trong vendor. Chúng thuộc các baseline/cache thí nghiệm; Engine web gốc chỉ nạp C3-Casc và C3-FT-Casc với hai bộ DistilBERT ở bảng trên. `DEPLOY.md` mục 2 không yêu cầu đưa các baseline này vào dịch vụ web. Bảng nghiên cứu có kết quả RoBERTa/Qwen không đồng nghĩa ứng dụng đang chạy các model đó cho từng lượt quét.

Bằng chứng: [archive-results.json](test-results/c3-zip-recheck-2026-10-29/archive-results.json), [script đọc ZIP](test-results/c3-zip-recheck-2026-10-29/archive_check.py).

**2. Model, tiền xử lý, thư viện và ngưỡng đang chạy**

- Engine thực tế được import từ `/opt/c3/vendor/webapp/engine.py`; features/predictor đều từ `/opt/c3/vendor/c3phish/`.
- C3 và C3-FT đều được nạp. Mặc định email của backend là `c3-ft`, revision `seed0-v2`.
- Cả **14 dependency có version pin** trong `webapp/requirements-web.txt` khớp runtime, gồm NumPy 2.4.6, scikit-learn 1.9.1, XGBoost 3.2.0, transformers 5.18.0. PyTorch đang chạy `2.14.1+cpu`.
- `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`; vendor mount read-only ở cả hai dịch vụ.
- Thông tin ngưỡng và tau từ C3 đang phục vụ khớp `Engine()` mới nạp độc lập từ model gốc. Không có hiệu chỉnh lại đang áp dụng.
- Wrapper nạp Engine trong lifespan một lần, dùng lại Engine này cho kênh URL. Không đăng ký thêm startup callback gốc để tránh nạp model lần hai trong cùng service process.
- Backend không nạp joblib hoặc tự làm lại pipeline ML; adapter chuyển đầu vào và kiểm hợp đồng phản hồi. Sai hợp đồng/upstream lỗi trả lỗi, không sinh kết quả heuristic thay thế.

Đọc mã xác nhận đường email là:

```text
RAW/.eml → record_from_raw → parser/feature store gốc → Engine.predict
FIELDS   → record_from_fields → feature store gốc → Engine.predict
                                             ↓
                       zone / score / p1 / p2 / flags / explain
                                             ↓
                   kiểm hợp đồng backend → snapshot → giao diện
```

Đường URL là adapter SE dùng đúng kênh U gốc:

```text
URL → build_record(extra_urls=[url]) → records_to_data → X_U
    → C3.fU.m.predict_proba → score → ngưỡng ứng dụng 0.5
```

`X_U` gồm 56 đặc trưng số và 262.144 chiều hash ký tự, tổng 262.200. Đây là **kênh URL XGBoost**, không phải toàn bộ cascade email C3-FT. Kênh được học bằng nhãn email. Việc chạy đúng kênh không chứng minh score là xác suất phishing đã hiệu chuẩn cho website.

**3. Chạy lại thực nghiệm trong đợt này**

| Phép kiểm tra | Kết quả |
|---|---|
| 100 email test seed 0, cân bằng 50/50, Engine C3 so parquet gốc | p1 lệch tối đa **0**; cờ chính **100/100**, cờ nghiêm ngặt **100/100** |
| Cùng 100 email, Engine C3-FT | p1 lệch tối đa **0**; hai loại cờ đều **100/100** |
| 20 URL: hàm feature/predict gốc ↔ wrapper Python ↔ API C3 | Điểm và nhãn khớp **20/20**, sai lệch điểm **0** |
| 6 thư tổng hợp × 2 model × RAW/FIELDS/EML | **36/36** đường gọi khớp tham chiếu tương ứng |
| Chạy cùng đầu vào trên C3 Compose và C3 độc lập | Mỗi dịch vụ khớp **20 URL + 36 đường email**; các trường score, p1/p2, zone, flags, header và URL count khớp |
| Tái lập bảng main | **12/12** dòng khớp từ 5 seed |
| Tái lập bảng verified | **9/9** dòng khớp từ 5 seed |
| Backend: test_c3_integration + test_result_consistency + test_url_scan_flow | **33 passed** |
| C3 service pytest | **16 passed** |

Mẫu 100 email có chỉ số dòng và SHA-256 nội dung để tái hiện. Các thư tổng hợp có RAW và hash để phân biệt đúng đầu vào. Phép kiểm tra không đặt nhãn chuẩn tự tạo cho URL rồi dùng để công bố accuracy.

Đợt này không chạy lại toàn bộ 9.618 email. Việc tái lập 21 dòng từ parquet là tính lại chỉ số lưu sẵn, khác với chạy inference toàn tập. Hai việc được báo cáo riêng.

Bằng chứng: [live-reference.json](test-results/c3-zip-recheck-2026-10-29/live-reference.json), [script kiểm model đang chạy](test-results/c3-zip-recheck-2026-10-29/run_live_reference.py), [đối chiếu hai stack](test-results/c3-zip-recheck-2026-10-29/running-stacks.json).

**4. Các thanh giải thích trên giao diện có lấy đúng từ model không?**

Đã kiểm tra riêng cho cả 20 URL:

1. Dựng lại ma trận bằng hàm ATTT gốc.
2. Gọi trực tiếp booster với `pred_contribs=True`.
3. So từng đặc trưng số, giá trị cơ sở, tổng đóng góp nhóm hash ký tự, thứ tự và giá trị 8 đóng góp lớn nhất với API.
4. Cộng đầy đủ đóng góp và bias, đổi từ log-odds sang score, so lại với `predict_proba`.

**20/20 bộ feature/base/top factors khớp chính xác.** Độ lệch tối đa khi tính lại score từ tổng đóng góp là `1.2522768411127316e-7`, phù hợp sai số float32; margin lệch tối đa `2.487995516275987e-6`. Đây là sai số cộng/chuyển đổi số, không phải wrapper đổi dự đoán. Điểm `predict_proba` giữa các tầng vẫn khớp bằng nhau như bảng trên.

Frontend chỉ sắp theo trị tuyệt đối, hiển thị dấu và chuẩn hóa độ dài thanh theo đóng góp lớn nhất. Các số này không phải luật cộng điểm do SE tự đặt. Chỉ 8 đóng góp được hiển thị, nên không thể cộng riêng chúng để tính đủ điểm cuối.

**5. Một khác biệt cần hiểu giữa example_predict.py và webapp**

Hai tệp đều có trong ZIP nhưng không có chính sách trình bày hoàn toàn giống nhau:

- `example_predict.py` dùng `C3Predictor`, với vùng loose theo `alpha_loose=0.02` và strict `0.001`, đồng thời xuất riêng cờ ở alpha main `0.01`.
- `webapp/engine.py` và `DEPLOY.md` quy định ba vùng dựa trên cờ chính `0.01` và cờ nghiêm ngặt `0.001`. Với thư đã bị gắn cờ chính, Engine chạy tầng hai để quyết định cờ nghiêm ngặt.
- PhishDetect theo **webapp/Engine/DEPLOY**, là chuẩn bàn giao API và chính sách triển khai, giữ nguyên mã gốc này.

Đã chạy cả hai cách trên hai DEMO gốc. Với thư PayPal mẫu, example báo stage 1 / “Phishing”; webapp giữ cùng score `0.9999999999993835` nhưng có thêm p2 và quyết định zone 2 bằng mô hình đầy đủ. Thư meeting mẫu cùng score `3.803969169676201e-12` và không bị gắn cờ. Khác cách biểu diễn stage này đến từ chính các đường mã gốc, không phải SE đã thay model.

**6. Trạng thái hai dịch vụ và giới hạn còn lại**

| Dịch vụ | Kết luận |
|---|---|
| Web/backend `127.0.0.1:18000` | Cấu hình runtime trỏ `http://c3:8001`, mặc định email `c3-ft`; metadata URL fingerprint khớp Engine/wrapper đã kiểm |
| `phishdetect-c3-1` trong Compose | api_server và predictor_service đang chạy khớp workspace; có fingerprint cache mới |
| `phishdetect-c3` qua host `127.0.0.1:8001` | Model/ngưỡng/điểm vẫn khớp trên toàn bộ fixture đã chạy; predictor wrapper cũ, chưa có fingerprint |

C3 độc lập cũ là điểm chưa đồng bộ về wrapper/cache metadata, không phải bằng chứng model dự đoán sai. Backend mới bỏ cache khi upstream không có fingerprint. Đợt này không rebuild/recreate do yêu cầu giữ nguyên môi trường và không build.

Form/Gmail thiếu header/MIME vẫn có thể cho kết quả khác RAW/.eml; khác biệt đó cũng xuất hiện trong Engine gốc. Các model ngoài C3/C3-FT của ZIP không được đưa vào đường quét web. Chức năng sửa ngưỡng của webapp thí nghiệm bị khóa có chủ đích để giữ ngưỡng ATTT; không phải quên tích hợp. Gmail đăng nhập thật và cấp quyền Chrome thật vẫn là phần chưa được kiểm chứng trực tiếp bằng phiên người dùng; các kiểm thử browser trước dùng Chrome APIs giả lập.

Đợt này chỉ đọc số lượng DB hiện tại: Compose 264 và dev 73. Không dùng số 263 ở báo cáo trước làm baseline cho phiên mới; người dùng có thể tiếp tục quét giữa hai đợt. Không có POST quét nào của đợt kiểm tra này gửi vào backend thật.

Đối chiếu backend → DB tạm → lịch sử → web/popup đã thực hiện ở đợt sửa ngay trước đó; xem [báo cáo giai đoạn C](C3_ALIGNMENT_FIXES_2026-10-29.md). Đợt kiểm tra ZIP này không nhận lại các kiểm thử UI/DB đó là kết quả vừa chạy mới.

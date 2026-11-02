# Tích hợp C3-Phish vào PhishDetect — cập nhật 10/10/2026

Kiểm tra và sửa lỗi mới nhất: [PROJECT_REVIEW_2026-10-10.md](./PROJECT_REVIEW_2026-10-10.md). Luồng source, predictor/API và lệnh kiểm chứng chỉ đọc: [c3-service/README.md](./c3-service/README.md).

## Trạng thái và phạm vi

Archive đầy đủ `C3Phish_experiment_v2.zip` đã được tìm thấy và đối chiếu với `c3-service/vendor/`: 106 tệp khớp SHA-256, gồm source, hai model joblib, hai bộ DistilBERT và prediction artifacts. C3 đã khởi động local qua Docker, nạp model thật thành công và trả dự đoán thử cho cả hai model email cùng URL. Backend PhishDetect đã kết nối tới C3; smoke scan email và URL qua API PhishDetect đều thành công, sau đó các hàng lịch sử thử nghiệm được xóa. Đây là smoke test, **không phải đo lại độ chính xác nghiên cứu**. Các con số trong DEPLOY vẫn là kết quả thầy báo cáo cho đến khi chạy riêng quy trình kiểm chứng.

PhishDetect gọi API của C3 qua backend. C3 tự xử lý email, trích đặc trưng, chạy cascade và áp dụng ngưỡng gốc. URL riêng dùng learner XGBoost của kênh URL với ngưỡng ứng dụng 0,5; ngưỡng này không thuộc hiệu chỉnh conformal của email. Môi trường PyTorch/scikit-learn/XGBoost được tách khỏi backend quản lý tài khoản.

```mermaid
flowchart LR
  UI[React: nhập email / raw / EML] --> API[FastAPI PhishDetect :8000]
  API --> C3[API C3-Phish :8001 hoặc máy chủ riêng]
  C3 --> Models[C3-FT-Casc / C3-Casc]
  C3 --> URLModel[C3 XGBoost URL channel]
  API --> PG[(PostgreSQL: tài khoản, lịch sử, giải thích, feedback)]
  API --> Redis[(Redis: rate limit; cache URL)]
```

| Chức năng | Triển khai trong PhishDetect | Phụ thuộc để dùng thật |
|---|---|---|
| Email dạng form | Sender, subject, body; chọn `c3-ft` hoặc `c3` | `/api/predict` của C3 |
| Raw email | Giữ header và nội dung RFC 822 | `/api/predict` với `raw` |
| File `.eml` | Gửi multipart nguyên byte, tối đa 5 MiB | `/api/predict-eml` |
| Kết quả | Ba vùng, điểm từng tầng, tầng quyết định, cờ 1%/0,1% | Response model đúng contract |
| Giải thích | Đóng góp kênh tầng 1, cụm từ; TreeSHAP URL hiển thị ngay ở kết quả quét hiện tại | C3 trả `explain`; scan/email explanation đã lưu vẫn kiểm tra owner/admin |
| Lịch sử, feedback | Lưu snapshot kết quả, phân quyền, feedback cũ hoạt động với nhãn mới | PostgreSQL/Redis |
| Admin → C3 Model Lab | Thông tin model, CSV evaluation, tải predictions, tái lập bảng | `/api/info`, `/api/evaluate`, `/api/reproduce` |
| Hiệu chỉnh/khôi phục ngưỡng | Thực hiện tại ứng dụng thí nghiệm C3 gốc | Tập calibration riêng, vận hành C3 |
| Quét URL riêng | C3 XGBoost URL channel chạy khi cache miss; cache hit tái sử dụng score/TreeSHAP đã lưu. Endpoint scan không tra threat feed. | `/api/v1/scan`; điểm URL không calibrated và không phải conformal guarantee |

Không mở lại `/recalibrate` và `/reset` trong PhishDetect: chúng thay đổi ngưỡng dùng chung của tiến trình C3, chỉ lưu trong RAM; code gốc không chứng nhận lại `tau` sau thay đổi. Quy trình thí nghiệm này vẫn được giữ ở ứng dụng C3 của thầy. Không có bước huấn luyện model trong PhishDetect.

## Chạy PhishDetect hiện tại

Toàn bộ web/API, PostgreSQL, Redis và C3 có thể chạy cùng lúc bằng Compose ở thư mục gốc; hướng dẫn nhanh nằm trong [DEMO_GUIDE.md](./DEMO_GUIDE.md). Stack demo phục vụ giao diện và API tại `http://127.0.0.1:18000`, giữ PostgreSQL trong volume riêng và bind web chỉ trên loopback. Dockerfile web/API chạy bằng user không đặc quyền. Docker build context của C3 loại trừ `vendor/`; artifacts chỉ được mount read-only khi chạy.

Docker Desktop cần đang chạy. Khởi động dịch vụ C3 từ thư mục gốc dự án:

```powershell
docker compose -f c3-service\compose.yml up --build -d
Invoke-RestMethod http://127.0.0.1:8001/api/health
```

Tại lần kiểm tra 09/10/2026, C3 đã nạp model và health trả `ok`. Cấu hình `.env` hiện có của backend được giữ nguyên, chỉ bổ sung các giá trị kết nối bên dưới; `C3_API_KEY` để trống vì service local hiện không yêu cầu key:

```dotenv
EMAIL_PROVIDER=c3
URL_PROVIDER=c3_url
C3_BASE_URL=http://127.0.0.1:8001
C3_API_KEY=
C3_MODEL=c3-ft
C3_MODEL_REVISION=seed0-v2
```

Mở hai terminal từ thư mục gốc dự án.

Terminal backend:

```powershell
cd phishdetect-backend
docker compose up -d
python -m uvicorn app.main:app --reload --port 8000
```

Terminal frontend:

```powershell
cd phishdetect-frontend
npm run dev
```

Mở `http://localhost:5173`. Giữ `VITE_API_BASE_URL` trống để dùng Vite proxy. Khi `.env` trỏ tới C3, email gọi model thật; nếu C3 chưa kết nối, UI báo chưa kết nối và không sinh kết quả thay thế. URL cache miss gọi URL channel; cache hit tái sử dụng phân tích XGBoost/TreeSHAP đã lưu. URL scanner không truy vấn threat feed; các tiến trình đồng bộ feed còn trong backend nhưng không ảnh hưởng verdict URL. Nếu C3 chưa kết nối và URL cache miss, request báo lỗi thay vì tự quay về heuristic. `/health` chỉ kiểm tra PostgreSQL/Redis; trạng thái model nằm ở `/api/email-engine` và `/api/url-engine`.

Luồng quét hiện chỉ dùng C3-Phish; nếu service chưa kết nối, API báo lỗi/trạng thái chưa sẵn sàng thay vì trả kết quả heuristic. Không có chế độ fallback giả lập.

## Kết nối C3 từ máy khác

Đặt URL gốc và API key vào `.env` **backend**. URL không có đuôi `/api` hoặc `/predict`; không đặt key trong `VITE_*`, React hay localStorage.

```dotenv
EMAIL_PROVIDER=c3
C3_BASE_URL=http://127.0.0.1:8001
C3_API_KEY=
C3_MODEL=c3-ft
C3_MODEL_REVISION=seed0-v2
C3_TIMEOUT_SECONDS=60
C3_RESEARCH_TIMEOUT_SECONDS=600
```

`C3_MODEL_REVISION` là mã phiên bản do người vận hành cung cấp (tối đa 30 ký tự chữ/số/dấu chấm/gạch); service local hiện báo `seed0-v2`. Đây không phải hash mà PhishDetect tự xác thực. Khởi động lại backend sau khi sửa `.env`, vào Email → Retry connection.

Để chạy service C3 local đã đóng gói trong dự án:

```text
docker compose -f c3-service\compose.yml up --build -d
docker compose -f c3-service\compose.yml ps
```

Compose mount `c3-service\vendor` dạng chỉ đọc, chạy một worker ở cổng loopback `8001`, giới hạn 4 GB RAM/4 CPU và giữ nguyên artifacts gốc. ZIP ban đầu được nhập bằng `c3-service/prepare_vendor.py`; không cần giải nén lại nếu manifest hiện tại đã khớp. Không cài thư viện ML vào môi trường backend PhishDetect.

Service C3 local đã qua 15 unit/contract tests; health trả `ok`, `/api/info` liệt kê được hai model; dự đoán synthetic email chạy với cả `c3-ft` và `c3`, URL endpoint trả feature factors/TreeSHAP. Backend `/api/email-engine` và `/api/url-engine` đều báo `ready`. Playwright đã xác nhận UI C3 và URL model; quét URL, email compose, raw email và EML từ giao diện đều thành công bằng model thật. API với tài khoản tạm cũng đã xác nhận đăng ký/kích hoạt/đăng nhập, quét C3, history/explanation theo owner, gửi/list feedback, chặn feedback trùng và xóa scan. Model Lab thật trả thông tin hai model, đánh giá một dòng CSV synthetic, và reproduction `main` trả 5 seeds/12 hàng/5 tệp nguồn có hash. Tài khoản, các scan synthetic có marker cùng CSV/EML tạm đã được dọn. Đây là kiểm chứng luồng và contract, **không phải đánh giá độ chính xác hoặc bảo đảm FPR tổng quát**. `webapp.verify_deployment` chưa chạy. Không đưa model vào container Render free của PhishDetect; với máy chủ khác, backend phải truy cập được địa chỉ C3 và API key phải trùng cấu hình dịch vụ.

## API, dữ liệu và cách diễn giải

| API PhishDetect | API C3 | Quyền |
|---|---|---|
| `GET /api/email-engine` | `/api/info` kiểm tra kết nối/key/model | Guest; chỉ trả trạng thái đã lược bỏ thông tin nhạy cảm |
| `POST /api/check-email` | `/api/predict` | Guest/user; rate limit hiện có |
| `POST /api/check-email-eml` | `/api/predict-eml` | Guest/user; rate limit hiện có |
| `GET /api/admin/c3/info` | `/api/info` | Admin |
| `POST /api/admin/c3/evaluate` | `/api/evaluate` | Admin; UTF-8 CSV ≤30 MiB, ≤20.000 rows |
| `GET /api/admin/c3/reproduce?task=main\|verified` | `/api/reproduce` | Admin |

Upstream 401/403 được chuyển thành 503 của dịch vụ model, tránh làm đăng xuất người dùng PhishDetect vì sai key C3. Timeout trả 504; response hỏng/không nhất quán trả 502. Không ghi lịch sử scan khi inference thất bại. API key/nội dung lỗi nội bộ C3 không chuyển xuống trình duyệt. C3 URL do quản trị viên cấu hình, không lấy URL đích từ request của người dùng.

- `zone=0/1/2` lần lượt lưu `safe/suspicious/malicious`. Không đổi nhãn `malicious` thành `phishing`, vì tác vụ main của thầy bao gồm spam. Mức low/medium/high là ánh xạ hiển thị của PhishDetect.
- `score`, `p_stage1`, `p_stage2` là đầu ra model; UI không gọi chúng là xác suất phishing. Điểm cascade có thể là p1 dù tầng 2 đã chạy để kiểm tra mức 0,1%. Hiển thị tầng quyết định theo `decided_by` của C3.
- Cờ 1% và 0,1% là các điểm vận hành với giả định hiệu chỉnh; không bảo đảm FPR cho mọi dữ liệu. Không tự chặn link, cách ly email hay mở tệp đính kèm.
- Giải thích kênh áp dụng cho tầng 1; yếu tố URL dùng TreeSHAP của XGBoost URL. Không gọi toàn bộ biểu đồ là SHAP của cascade/DistilBERT.
- Compose/raw được lưu dưới dạng text trong `scan_history.input_data` theo nghiệp vụ lịch sử của PhishDetect. `.eml` chỉ lưu sender/subject, kích thước, SHA-256, kết quả và giải thích; không lưu file/attachment gốc. Giải thích vẫn có thể chứa URL/cụm từ trích từ email. Guest scan cũng được lưu phục vụ quản trị, nhưng guest không đọc lại qua API history/explain. UI có thông báo về việc lưu dữ liệu này.
- Snapshot quyết định và giải thích nằm trong JSONB của `shap_explanations`. Mở history không gọi lại model. Trường DB cũ `confidence_score` vẫn được giữ tương thích nhưng với C3 chứa model score.
- Startup thực hiện thêm giá trị `malicious` vào PostgreSQL enum `result_label` bằng `ADD VALUE IF NOT EXISTS`. Không xóa bảng/dữ liệu; tài khoản DB cần sở hữu enum. Backup DB trước triển khai môi trường quan trọng. Bản code cũ chưa hiểu nhãn mới nên không rollback code tùy tiện sau khi đã có scan `malicious`.

## Kiểm thử và giới hạn đã biết

Kết quả kiểm tra bản tích hợp:

| Kiểm tra | Kết quả | Phạm vi |
|---|---|---|
| Backend unit/contract tests | 57/57 đạt | Input, schema C3, HTTP lỗi, CSV, JWT, cache, snapshot, feed matching và lịch sync |
| Feed PostgreSQL regression | 19/19 đạt | Migration v2, URL case/slash, hết hạn, atomic refresh/rollback; fixture không tồn tại sau test |
| C3 integration audit | 31/31 lượt API đạt | PostgreSQL/Redis thật, C3 fixture; snapshot, quyền truy cập, EML, feedback, admin |
| Audit luồng quản trị cũ | 22/22 lượt HTTP đạt | Login, quyền admin, history, xử lý feedback, logout |
| Playwright toàn web | 35/35 đạt | Giao diện, phiên đăng nhập, history, feedback, admin, PDF và luồng tài khoản với model thật |
| API release audit | 56 lượt đạt | PostgreSQL/Redis/C3 thật, hai model email, raw/EML/URL, quyền truy cập và ghi chú feedback |
| Model Lab API thật | info/evaluate/reproduce đạt | CSV tổng hợp 1 dòng; `main` trả 5 seeds, 12 hàng và 5 tệp nguồn |
| Production build | Đạt | TypeScript và Vite; đã tách bundle admin, không còn cảnh báo chunk vượt 500 kB |

Khi cấu hình C3, không có mock được bật trong ứng dụng thật. Kiểm tra mới ngày 10/10 xác nhận Redis outage cho phép quét bằng model thật; không ghi cache khi Redis lỗi. Cache v5 dùng đúng toàn bộ chuỗi đầu vào và tách namespace theo provider/phiên bản/địa chỉ model. Thay model hoặc ngưỡng cần đổi revision. Đồng bộ feed phụ thuộc mạng và cấu hình của nhà cung cấp; các bản ghi blacklist đã có vẫn dùng được.

Backend:

```powershell
cd phishdetect-backend
python -m unittest discover -s tests -v
python tests/audit_c3_integration.py
```

`audit_c3_integration.py` chỉ cho DB localhost, tạo tài khoản/scan riêng và dọn các bản ghi đó. Nó dùng PostgreSQL/Redis thật và phản hồi C3 tổng hợp để kiểm tra contract, lưu trữ và phân quyền. **Không đánh giá chất lượng ML.**

Frontend, khi backend và Vite đang chạy:

```powershell
cd phishdetect-frontend
npm run build
npm run test:e2e
```

`c3.spec.ts` kiểm thử giao diện bằng API fixture: mất kết nối, sai key, compose/raw/EML, điểm từng tầng, early exit, feedback, admin batch/download/reproduction, desktop/mobile. `demo.spec.ts` có luồng tài khoản/URL qua backend thật; khi C3 chưa cấu hình sẽ kiểm tra trạng thái bị vô hiệu hóa của email. Tài khoản demo sinh bởi bài kiểm thử này dùng email `demo.<timestamp>@example.com`.

Các điểm cần lưu ý trong source thầy gửi: CSV không có hàng có thể gây lỗi upstream (adapter chặn trước); ngưỡng vô cực sau recalibration có thể không serialize được JSON (adapter báo lỗi thay vì tạo số khác); giao diện C3 gốc có lỗi truy cập key metric `recall@0.1%` (Model Lab dùng đúng key); quá trình recalibration dùng trạng thái RAM chung. Không sửa hoặc khẳng định đã khắc phục bản C3 ở máy chủ khi chưa có bộ triển khai.

`DEMO_READINESS_2026-10-06.md` là lịch sử audit trước tích hợp. Hiện đã có extension quét thủ công, Print / Save PDF, lọc ngày/xóa nhiều history, comment feedback và model thật. Email xác thực production, extension tự giám sát/chặn trang, monitoring CPU/RAM và một số chi tiết SRS vẫn chưa hoàn thành; xem báo cáo 10/10 thay cho kết luận trạng thái cũ.

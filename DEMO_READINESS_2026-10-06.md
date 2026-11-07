# PhishDetect — audit demo và phạm vi Software Engineering

Ngày kiểm tra: 06/10/2026 (Asia/Saigon).

## Kết luận

Luồng demo web cốt lõi đã qua kiểm thử local: đăng ký/kích hoạt demo, đăng nhập, khôi phục phiên, quét URL/email, cache, lịch sử, chi tiết, feedback, admin và đăng xuất. Có thể demo các luồng này khi PostgreSQL, Redis và API hoạt động.

Chưa đủ căn cứ tuyên bố hoàn thành toàn bộ SRS hoặc sẵn sàng production. PDF, extension, model/SHAP thật chưa có; monitoring và một số yêu cầu nghiệp vụ mới làm một phần. Redis lỗi hiện làm API quét trả 500. Việc thu hẹp phạm vi bảo vệ cần được nhóm/giảng viên thống nhất, không tự xem các yêu cầu còn thiếu là đã bỏ khỏi SRS.

Audit này bổ sung cho báo cáo ngày 01/10, không ghi đè kết quả lịch sử. Không thay đổi mã nghiệp vụ, schema hoặc tài khoản admin có sẵn. Đã thêm script kiểm tra local `phishdetect-backend/tests/audit_demo_readiness.py`.

## Bằng chứng kiểm thử mới

| Kiểm tra | Kết quả | Giới hạn |
|---|---|---|
| `python -m unittest discover -s tests -v` | 16/16 qua | Unit/regression; nhiều dependency được mock |
| `python tests/audit_integration.py` | 35 bước API qua | ASGI với PostgreSQL/Redis local thật; không qua HTTP server |
| `python tests/audit_demo_readiness.py` | 22 bước HTTP qua | API đang chạy tại `127.0.0.1:8000`; admin tạo riêng cho test |
| `npm run build` | Thành công | JS 704,19 kB, gzip 205,05 kB; cảnh báo chunk >500 kB |
| `npm run test:e2e` | 12/12 qua, 39,5 giây | Edge headless; 1 scenario luồng tài khoản tích hợp thật, 11 scenario còn lại mock API một phần/toàn bộ |
| `/health` trên server thật | 200 | Tại thời điểm kiểm tra, truy vấn DB và Redis ping thành công |
| Mô phỏng DB lỗi trong ASGI client riêng | `/health` trả 503 | Không dừng database thực tế |
| Mô phỏng Redis lỗi trong ASGI client riêng | `/api/check-url` trả 500 | Chưa triển khai fallback của UC32 |

Build lần đầu bị sandbox Windows chặn đọc thư mục cha; chạy ngoài sandbox thành công. Đây là hạn chế môi trường kiểm thử, không phải lỗi TypeScript. Docker CLI bị sandbox chặn truy cập pipe; audit xác minh DB/Redis qua ứng dụng thay vì suy ra container bị dừng.

Script mới kiểm tra user không truy cập được admin; admin đọc thống kê/lịch sử/audit, xem chi tiết scan, đổi feedback qua reviewed → resolved → new; người dùng đọc đúng trạng thái và `resolved_at` được xóa khi mở lại; access token bị từ chối sau logout.

Hai script cũ và Playwright tạo tài khoản `audit_`/`demo_` và dữ liệu local; có thể xuất hiện trong pgweb. Script mới xóa đúng hai tài khoản UUID mà nó tạo và các scan của chúng sau khi chạy, giữ audit events. Không thay đổi mật khẩu admin có sẵn.

## Threat feed

Truy vấn metadata local tại thời điểm audit cho thấy 75.073 threat indicators. Con số này là số bản ghi, không đồng nghĩa số URL duy nhất hoặc tất cả còn hiệu lực.

- OpenPhish: bản ghi gần nhất `completed`, nhận 300 URL, bắt đầu 00:51:27 ngày 06/10/2026 giờ Việt Nam.
- PhishTank: bản ghi gần nhất `failed`, nhận 0 URL, bắt đầu 00:51:29 cùng ngày.
- Đây là đọc lịch sử đồng bộ, chưa chủ động chạy lại tải feed trong lượt audit.
- `main.py` lên lịch 6 giờ; SRS UC34/35 ghi 12 giờ và retry sau 1 giờ. Code chưa có retry riêng sau 1 giờ.
- `render.yaml` tắt PhishTank cho cấu hình demo đó. Chưa kiểm chứng deployment Render.

## Ma trận SRS ↔ code

Đã đọc phần văn bản trích xuất từ toàn bộ SRS DOCX, gồm 41 use case, phân quyền, mô tả 8 bảng, integrity/retention và NFR. Chưa kiểm tra trực quan từng hình/diagram nhúng trong DOCX. “Có” bên dưới là chức năng hiện diện; các bằng chứng chạy thực tế nằm ở bảng kiểm thử trên, không có nghĩa mọi alternative flow đều đã test.

| UC | Yêu cầu | Trạng thái thực tế / phần thiếu |
|---|---|---|
| 01 | Đăng ký | Có tạo user pending, validation, bcrypt; activation link demo, chưa SMTP thật |
| 02 | Đăng nhập | Có JWT, role landing và refresh; access token ở RAM, refresh token ở localStorage |
| 03 | Đăng xuất | Có thu hồi session server và xóa local; access JWT có `sid` bị vô hiệu hóa theo session |
| 04 | Hồ sơ | Có `/api/auth/me`, SRS ghi `/api/users/me`; UI chưa hiển thị user ID |
| 05 | Đổi mật khẩu | Có; giữ phiên hiện tại, thu hồi phiên khác. SRS yêu cầu đăng xuất cả phiên hiện tại |
| 06 | Quét URL | Pipeline thật, classifier heuristic; blacklist trước cache; chưa XGBoost thật |
| 07 | Quét email | Subject/body và link signals hoạt động; chưa tokenizer/model thật; code cho body không trống thay vì tối thiểu 10 ký tự như SRS |
| 08 | Kết quả | Có safe/suspicious/phishing, risk, demo score; chưa xác suất đã hiệu chuẩn |
| 09 | SHAP | Có API, polling và biểu diễn contribution; chưa SHAP thật, chưa chart tương tác như mô tả |
| 10 | Gửi feedback | Có API comment; UI gửi một nút theo verdict, chưa popup chọn loại và nhập comment |
| 11 | Trạng thái feedback | Có `/api/feedback/mine`, khác tên endpoint trong SRS |
| 12 | Lịch sử cá nhân | Có phân trang và kiểm tra ownership |
| 13 | Lọc lịch sử | UI có keyword/type/label; date range có backend nhưng chưa UI; filter chưa lưu query URL |
| 14 | Xóa lịch sử | Xóa từng scan có confirm và cascade; bulk-delete có API nhưng chưa UI chọn nhiều |
| 15 | PDF cá nhân | Chưa triển khai |
| 16 | Extension tự quét | Chưa triển khai |
| 17 | Extension badge | Chưa triển khai |
| 18 | Extension popup | Chưa triển khai |
| 19 | Extension chặn trang | Chưa triển khai |
| 20 | Extension feedback | Chưa triển khai |
| 21 | Extension deep link | Web `/scan/:id` đã có; phía extension chưa có |
| 22 | Admin dashboard | Có thống kê 24 giờ; biểu đồ lấy tối đa 100 scan gần nhất, không phải toàn bộ dữ liệu |
| 23 | Thống kê hệ thống | Có số scan, tỷ lệ phishing/cache, mean processing và pending feedback; thiếu CPU/RAM/connections/throughput thời gian thực |
| 24 | Global history | Có list/detail, phân trang và quyền admin |
| 25 | Lọc global history | Có type/label, API có user_id; thiếu UI user filter, IP/source/score/date/keyword theo các mô tả SRS |
| 26 | Chi tiết admin | Có raw input, metadata và explanation; chưa lưu/hiển thị đầy đủ feature vector và feedback gắn chung bản ghi |
| 27 | Danh sách feedback admin | Có list và status filter; chưa phân trang |
| 28 | Duyệt feedback | Có trạng thái/note/reviewer; đã test DB thật cả mở lại resolved |
| 29 | PDF admin | Chưa triển khai |
| 30 | Performance audit | Có audit events; chưa biểu đồ latency, CPU và cảnh báo ngưỡng/API error như SRS |
| 31 | Validation | Có URL HTTP(S), host/port/độ dài và body; chưa chứng minh đầy đủ RFC3986; HTML dùng regex, chưa xử lý nội dung script đầy đủ |
| 32 | Rate limit | Redis fixed-minute counter, cấu hình 60 URL/email request mỗi IP; Redis lỗi trả 500, chưa fallback |
| 33 | Cache | URL MD5 namespace v3, TTL 24 giờ; cache hit đã test thật; chưa fallback khi Redis lỗi/full |
| 34 | PhishTank sync | Có scheduler/upsert; lần gần nhất local thất bại; lịch/retry khác SRS |
| 35 | OpenPhish sync | Có bản ghi thành công local gần nhất; lịch/retry khác SRS |
| 36 | Blacklist | Có tra hash và ưu tiên trước cache; chưa áp dụng `expires_at`; normalization lowercase cả path/query |
| 37 | URL features | Có trích xuất lexical/structural thật; chưa chốt schema/order với model bàn giao; không khẳng định “30+” hay vector đã tương thích |
| 38 | Email preprocessing | Có strip tag, NFKC, lowercase, từ khóa, tối đa 20 link để chấm điểm; chưa tokenizer/model input IDs |
| 39 | ML/DL | Mock heuristic cho URL và email; chưa model huấn luyện/benchmark |
| 40 | XAI nền | FastAPI BackgroundTasks với trạng thái DB; contribution demo, chưa durable queue/retry sau restart |
| 41 | Audit log | Có register/login/logout/password/delete/feedback events; chưa ghi tập trung mọi lỗi API, chưa request correlation/purge job |

Nguồn code: `phishdetect-backend/app/api/routes/`, `app/services/`, `app/models/`; `phishdetect-frontend/src/pages/`, `src/api/`, `src/context/AuthContext.tsx`, `src/components/ScanResultPanel.tsx`.

## Điểm phải thống nhất trong báo cáo

1. SRS phần use case mô tả access token ở localStorage/cookie, còn code dùng RAM + refresh token localStorage. Mô tả đúng cơ chế hiện tại và session `sid`.
2. UC05 yêu cầu logout sau đổi password, code giữ phiên đang dùng. Đây là quyết định nghiệp vụ cần thống nhất, không tự đổi code chỉ để khớp một đoạn văn.
3. UC06 ghi cache trước blacklist; code ưu tiên blacklist để dữ liệu cache cũ không che kết quả blacklist. Cập nhật luồng mô tả tương ứng nếu nhóm chấp nhận.
4. Bảng phân quyền SRS cấm admin dùng một số màn cá nhân; code cho admin scan, xem lịch sử cá nhân và dùng chung scan detail. Phải thống nhất ma trận quyền.
5. SRS ghi nhiều chức năng chưa có là Must Have, bao gồm PDF và extension. Phân biệt demo phần mềm hiện tại với nghiệm thu đủ SRS.
6. SRS cố định DistilBERT, nhưng DEMO_GUIDE và `ml_service.py` để nhóm nghiên cứu quyết định model email/hybrid. Không trình bày một lựa chọn chưa chốt như đã triển khai.
7. NFR 10.000 user, 300 concurrent, 50.000 operation/ngày, accuracy/F1 và latency chưa được kiểm chứng. `processing_time_ms` hiện kết thúc trước ghi DB/commit, không đại diện toàn bộ HTTP latency.
8. SRS RE-2 ghi MTBF “less than 24 hours”: cần kiểm tra lại ý định yêu cầu; không lấy câu này làm mục tiêu vận hành. Nhiều ngày trong use case là 10/10 và 20/10/2026, sau ngày audit; cần xác minh metadata tài liệu. Các mục UI Description còn trống nhiều chỗ.

## Database và điểm kỹ thuật còn mở

- Đã có 8 ORM tables khớp danh sách bảng SRS; không cần tạo database thứ hai chỉ để tích hợp ML.
- Có unique email/username không phân biệt hoa thường, FK và cascade scan → explanation/feedback. Chưa có unique `(user_id, scan_id)` cho feedback; check trước insert vẫn có race condition. Đăng ký đồng thời trùng email có DB constraint nhưng chưa bắt IntegrityError thành 409.
- `create_all` không thay thế migration; chưa có thư mục/revision Alembic dù dependency đã khai báo.
- SRS yêu cầu retention configurable và purge có audit; chưa có job đó. Mã ứng dụng lưu input dưới dạng text; chưa có bằng chứng xác minh encryption-at-rest ở hạ tầng.
- `input_hash` hiện hash input lưu lại, chưa có normalization chung như mô tả SRS. Blacklist lowercase cả URL có thể gộp path/query phân biệt hoa thường; cache thì giữ case của path/query.
- Bcrypt cắt ở 72 byte; chưa có chính sách giới hạn/di trú mật khẩu dài. Auth chưa rate limit riêng. Stub email ghi activation link vào log.
- Refresh token chưa rotate; còn ở localStorage. Logout khi mất mạng chỉ xóa local, chưa đảm bảo đã thu hồi session trên server.
- `shap_service.py` chưa có durable retry và cần xử lý scan bị xóa khi task nền còn chạy. Chưa tái hiện race này trong audit.
- Indicator hết hạn chưa được lọc bằng `expires_at`, chưa có cơ chế vô hiệu hóa indicator cũ. Lỗi DB khi upsert feed cần xử lý rollback trước khi lưu failure; hiện cùng transaction có thể khiến failure record không commit được. Đây là nhận xét code, chưa tái hiện.

## Phạm vi Software Engineering để trình bày

Bạn giải thích và chứng minh được: route React → Axios → FastAPI schema/dependency → service → PostgreSQL/Redis → response → UI; guest/user/admin; session JWT + refresh + sid; ownership; validation; cache và blacklist; feedback lifecycle; DB relations; trạng thái loading/error/retry; build/deploy configuration và kiểm thử.

Phần nghiên cứu model: lựa chọn model, dữ liệu train/test, huấn luyện, đánh giá accuracy/F1, calibration và phương pháp giải thích. Phần tích hợp là công việc phối hợp: nhóm nghiên cứu bàn giao artifact/schema và SE kiểm soát API, runtime, version, lỗi và lưu trữ. Phân công chính thức vẫn do nhóm xác nhận.

## Hợp đồng bàn giao ML — chuẩn bị, chưa triển khai

Giữ API công khai `POST /api/check-url`, `POST /api/check-email` và response đang dùng. Ranh giới hiện có là `MLPrediction(label, confidence, risk_level, model_version, features, contributions)` trong `ml_service.py` và explainer trong `shap_service.py`.

| Nhóm nghiên cứu cần bàn giao | SE cần xác minh |
|---|---|
| Artifact, version/checksum, runtime dependencies | Load một lần, lỗi startup rõ ràng, tương thích môi trường |
| URL feature names, thứ tự, kiểu, preprocessing và missing-value rules | Adapter đúng training pipeline; không lấy dict hiện tại làm vector tùy ý |
| Email tokenizer, giới hạn độ dài, ngôn ngữ và cách kết hợp URL/text | Subject/body và fusion khớp mô hình được chọn |
| Label mapping, threshold, ý nghĩa confidence | Nhãn/risk nhất quán; điểm số không bị gọi sai là xác suất |
| Explainer và payload mẫu | Giải thích gắn đúng model/input; xác định có cần lưu thêm feature snapshot |
| Mẫu input/output tham chiếu và báo cáo đánh giá | Contract tests, kiểm tra timeout/lỗi, đo latency trên máy chạy thực tế |

Khi tích hợp: đổi namespace cache theo phiên bản model/preprocessing; đưa inference nặng khỏi event loop; xác định xử lý timeout và explainer retry; không thay ngầm model lỗi bằng kết quả “safe”. Chỉ bỏ banner demo khi classifier và explainer thật được triển khai và kiểm chứng.

## Trình tự tiếp theo

1. Dùng ma trận trên để chốt phạm vi demo/bảo vệ và sửa các khẳng định không đúng trong báo cáo; chưa tự bỏ yêu cầu SRS.
2. Ưu tiên xử lý lỗi phụ thuộc Redis/DB có thông báo rõ và chính sách fallback đã thống nhất; sau đó race đăng ký/feedback và giới hạn mật khẩu.
3. Hoàn thiện các UI còn thiếu trong phạm vi đã chốt (date filter, bulk delete, feedback comment…). PDF/extension là hạng mục riêng nếu còn bắt buộc.
4. Chốt migration, backup/restore và rehearsal trên đúng máy demo. Audit này chưa kiểm thử khôi phục backup, load test hay deploy online.
5. Nhận artifact và hợp đồng ML rồi tích hợp. Không mở rộng framework ML trước khi biết preprocessing/model thực tế.

## Chạy lại

Backend (database local đang bật; API 8000 cần cho script HTTP):

```powershell
cd phishdetect-backend
python -m unittest discover -s tests -v
python tests/audit_integration.py
python tests/audit_demo_readiness.py
```

Frontend (bật `npm run dev` ở terminal khác):

```powershell
cd phishdetect-frontend
npm run build
$env:UI_BASE_URL = 'http://127.0.0.1:5173'
npm run test:e2e
```

Các integration test tạo dữ liệu; chỉ chạy với môi trường demo/test. Screenshots nằm ở `phishdetect-frontend/test-results`. Build/test local không chứng minh độ chính xác model hay khả năng chịu tải production.

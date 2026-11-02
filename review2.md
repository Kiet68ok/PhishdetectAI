# BÁO CÁO TIẾN ĐỘ ĐỒ ÁN PHISHDETECT — LẦN 2

**Vai trò:** Software Engineering  
**Phạm vi:** Frontend, backend/API, cơ sở dữ liệu, tích hợp C3-Phish, Chrome Extension và triển khai.  
**Căn cứ:** Source code và tài liệu hiện có trong workspace; trạng thái dưới đây mô tả những gì mã nguồn thể hiện, không phải chứng nhận production hay đánh giá độc lập độ chính xác mô hình.

## 1. Tóm tắt điều hành

PhishDetect hiện có một **bản demo tích hợp end-to-end chạy bằng Docker trên máy local**: React phục vụ giao diện, FastAPI cung cấp API, PostgreSQL lưu tài khoản/lượt quét, Redis hỗ trợ cache và rate limit, còn C3-Phish chạy trong service Python riêng. Đây là mức hoàn thiện phù hợp cho trình diễn và tiếp tục kiểm thử; chưa nên gọi là hệ thống production hoàn chỉnh.

- **Frontend:** Có các màn hình quét URL/email, đăng nhập/đăng ký, lịch sử, báo cáo, hồ sơ, quản trị và kết quả phân tích. Các luồng gọi API thật, không phải dữ liệu quét giả. Bằng chứng: [App.tsx](./phishdetect-frontend/src/App.tsx), [api/index.ts](./phishdetect-frontend/src/api/index.ts), [C3AnalysisPanel.tsx](./phishdetect-frontend/src/components/C3AnalysisPanel.tsx).
- **Backend/API:** Có xác thực, phân quyền, scan, lưu snapshot kết quả, lịch sử, feedback, quản trị và kết nối service C3. Khi model lỗi hoặc không sẵn sàng, backend trả lỗi/trạng thái tương ứng thay vì tự tạo dự đoán thay thế. Bằng chứng: [main.py](./phishdetect-backend/app/main.py), [routes/scan.py](./phishdetect-backend/app/api/routes/scan.py), [c3_service.py](./phishdetect-backend/app/services/c3_service.py).
- **Database:** Các model PostgreSQL và kết nối Redis đã được triển khai cho luồng demo. Tuy nhiên, tạo schema hiện dựa trên `create_all()` và các câu lệnh nâng cấp cộng thêm; chưa thấy hệ thống migration Alembic trong backend. Dữ liệu đầu vào scan còn được lưu dạng text, nên cần hoàn thiện yêu cầu retention/bảo vệ dữ liệu trước khi mở cho người dùng thật. Bằng chứng: [database.py](./phishdetect-backend/app/core/database.py), [models/scan.py](./phishdetect-backend/app/models/scan.py), [cache_service.py](./phishdetect-backend/app/services/cache_service.py).
- **AI/C3-Phish:** Đã tích hợp runtime suy luận với artifacts C3 được cung cấp; đây không phải bằng chứng nhóm Software Engineering đã tự huấn luyện mô hình hoặc tái lập độc lập toàn bộ nghiên cứu. Email dùng cascade C3; URL dùng riêng learner XGBoost của kênh URL và có giới hạn đánh giá/calibration khác. Bằng chứng: [C3_INTEGRATION.md](./C3_INTEGRATION.md), [c3-service/README.md](./c3-service/README.md), [predictor_service.py](./c3-service/predictor_service.py).
- **Chrome Extension:** Extension MV3 hiện tại đã có mã cho Auto URL Scan và Gmail scan có opt-in, hiển thị overlay không chặn trang và gọi API thật. Đây vẫn là phần cần kiểm thử/hoàn thiện: overlay xuất hiện **sau khi nội dung trang đã tải**, Gmail chỉ gửi nội dung đọc được của email đang mở, cấu hình API hiện chỉ chấp nhận localhost, và yêu cầu quyền cần xác nhận trên Chrome thực tế. Bằng chứng: [manifest.json](./phishdetect-extension/manifest.json), [README.md](./phishdetect-extension/README.md), [service-worker.js](./phishdetect-extension/service-worker.js), [gmail-content.js](./phishdetect-extension/gmail-content.js).
- **Deployment:** Docker Compose root là đường triển khai demo local hiện có. Blueprint Render mô tả web/API cùng container với PostgreSQL bên ngoài và Redis; C3 phải được triển khai riêng và cấu hình URL/key, nên blueprint hiện tại chưa tự dựng trọn bộ AI service. Bằng chứng: [compose.yaml](./compose.yaml), [Dockerfile](./Dockerfile), [render.yaml](./render.yaml).

## 2. Tiến độ theo phân hệ

| Phân hệ | Đã triển khai trong source | Đang hoàn thiện / giới hạn cần nêu |
|---|---|---|
| **Frontend — React + TypeScript** | Router và layout; dashboard; scan URL; scan email ở dạng compose, raw RFC 822 và `.eml`; màn hình kết quả C3/URL; đăng ký, đăng nhập, xác minh email; history, scan detail, feedback, profile, shared scan và admin. Kết quả gồm các trường backend trả về, không tự dựng điểm mô hình. | UI vẫn phụ thuộc trạng thái kết nối API/model. Quy trình gửi email xác minh thật chưa được cấu hình; môi trường development/demo trả token kích hoạt để trình diễn. Kiểm thử giao diện chưa đồng nghĩa đã nghiệm thu mọi tiêu chí SRS. Bằng chứng: [App.tsx](./phishdetect-frontend/src/App.tsx), [EmailScanPage.tsx](./phishdetect-frontend/src/pages/EmailScanPage.tsx), [UrlScanPage.tsx](./phishdetect-frontend/src/pages/UrlScanPage.tsx), [api/index.ts](./phishdetect-frontend/src/api/index.ts). |
| **Backend — FastAPI/API** | Auth và refresh session; guest scan và scan đã đăng nhập; API `/api/check-url`, `/api/check-email`, `/api/check-email-eml`, `/api/v1/scan`; health/model status; history, giải thích, shared scan, feedback, admin và research/model endpoints. Có kiểm tra schema phản hồi C3 và xử lý timeout/unavailable rõ ràng. | Cần duy trì contract giữa frontend, extension, backend và C3. Kiểm thử API thành công không chứng minh model tốt trên dữ liệu triển khai thật. Feed threat-intelligence có scheduler nhưng không tham gia endpoint suy luận URL hiện tại. Bằng chứng: [routes/scan.py](./phishdetect-backend/app/api/routes/scan.py), [c3_service.py](./phishdetect-backend/app/services/c3_service.py), [threat_feed_service.py](./phishdetect-backend/app/services/threat_feed_service.py). |
| **Database/cache** | PostgreSQL lưu user, auth session, scan history, giải thích, feedback, audit log và dữ liệu threat feed/sync. Redis dùng cho URL-result cache và giới hạn request; dữ liệu demo root Compose dùng named volume. | Chưa thấy migration framework/versioned migration scripts; `create_all()` và các nâng cấp SQL additive không thay thế đầy đủ quy trình migration có version/rollback. `ScanHistory.input_data` là text nhạy cảm; model còn ghi chú rằng cần encryption-at-rest cho production. Cần chốt retention, quyền truy cập, mã hóa, backup/restore và migration trước khi public launch. Bằng chứng: [database.py](./phishdetect-backend/app/core/database.py), [models/user.py](./phishdetect-backend/app/models/user.py), [models/scan.py](./phishdetect-backend/app/models/scan.py), [models/shap.py](./phishdetect-backend/app/models/shap.py), [models/feedback.py](./phishdetect-backend/app/models/feedback.py), [models/audit.py](./phishdetect-backend/app/models/audit.py), [models/threat.py](./phishdetect-backend/app/models/threat.py). |
| **C3-Phish AI integration** | Runtime Python riêng nạp artifacts seed0; backend gọi C3 qua HTTP nội bộ, kiểm tra/chuẩn hóa contract và lưu kết quả thật. Có test cho API/runtime cùng artifacts và kết quả nghiên cứu được lưu trong `vendor`. | Tích hợp suy luận đã có; không đồng nghĩa nhóm SE đã làm xong nghiên cứu, huấn luyện lại hay chứng minh hiệu năng ngoài bộ đánh giá gốc. URL model là kênh riêng, chưa calibrated cho URL độc lập. Cần tiếp tục kiểm chứng đầu vào thực tế, độ trễ và vận hành trên server đích. Bằng chứng: [api_server.py](./c3-service/api_server.py), [pipeline.py](./c3-service/vendor/c3phish/pipeline.py), [engine.py](./c3-service/vendor/webapp/engine.py), [RESULTS_v2.md](./c3-service/vendor/RESULTS_v2.md). |
| **Chrome Extension** | MV3 extension hiện tại có popup/manual URL scan, Auto URL notification, Gmail opt-in scan email đang mở, Shadow DOM overlay, dedupe/cache và trạng thái lỗi/unknown. Có đường gọi API backend guest; scan không cần API secret trong extension. | Không chặn điều hướng trước khi website tải; không nên mô tả là email/browser blocking. Gmail trích subject/sender/body hiển thị được, không gồm MIME headers/attachments nên tín hiệu có thể ít hơn file `.eml`. `lib.mjs` hiện từ chối API/web address ngoài `localhost`/`127.0.0.1`; cần mở rộng có kiểm soát trước khi extension dùng server public. Kiểm thử permission mock không thay thế xác nhận prompt/quyền trên Chrome profile người dùng. Bằng chứng: [lib.mjs](./phishdetect-extension/lib.mjs), [page-guard.js](./phishdetect-extension/page-guard.js), [overlay-ui.js](./phishdetect-extension/overlay-ui.js), [gmail-content.js](./phishdetect-extension/gmail-content.js), [tests/](./phishdetect-extension/tests). |
| **Deployment** | Có Compose local đầy đủ và Dockerfile multi-stage build React rồi để FastAPI phục vụ static frontend cùng API. Có cấu hình Render Blueprint tham chiếu Neon/Redis. | Render config ghi rõ C3 chạy bên ngoài và cần cấu hình `C3_BASE_URL`/key riêng; chưa thấy hạ tầng C3 được khai báo trong Blueprint. Compose root là demo, bind loopback và dùng giá trị mặc định dành cho phát triển; không được expose trực tiếp ra Internet. Bằng chứng: [compose.yaml](./compose.yaml), [Dockerfile](./Dockerfile), [render.yaml](./render.yaml), [DEMO_GUIDE.md](./DEMO_GUIDE.md). |

## 3. AI Pipeline C3-Phish

### 3.1 Tiền xử lý dữ liệu — M0/M1

Code C3 mô tả các nguồn email gồm SpamAssassin, Nazario, các bộ dữ liệu Kaggle/Enron/Ling/Nigerian và MeAJOR/TREC. Parser chuyển email/`.eml` về record thống nhất, đọc MIME/header, tách subject/body/HTML, lấy URL và anchor, làm sạch một số artefact phụ thuộc corpus, rồi chuẩn hóa nhãn. Bước này thuộc pipeline dữ liệu C3 đã được cung cấp, không phải tác vụ chạy mỗi lần người dùng scan. Bằng chứng: [io_parse.py](./c3-service/vendor/c3phish/io_parse.py).

Dữ liệu được khử trùng và nhóm gần trùng theo campaign trước khi chia train/validation/calibration/test, nhằm hạn chế cùng chiến dịch rơi vào cả train và test. `split.py` định nghĩa `StratifiedGroupKFold`, tỷ lệ chính 70/10/10/10 và các giao thức LOSO/temporal; `pipeline.py` mô tả OOF để tạo tín hiệu cho meta learner. Bằng chứng: [split.py](./c3-service/vendor/c3phish/split.py), [pipeline.py](./c3-service/vendor/c3phish/pipeline.py), [tasks.py](./c3-service/vendor/c3phish/tasks.py).

Các kênh đặc trưng/học được thể hiện trong source:

- **URL (U):** đặc trưng độ dài/ký tự/host/path, cờ cấu trúc và char n-gram hashing; learner XGBoost.
- **Header và cấu trúc body (H/Hb):** đặc trưng header, authentication fields, URL/HTML/body signals; Random Forest.
- **Văn bản tầng 1 (T1):** TF-IDF và mô hình tuyến tính theo code C3.
- **Tầng 2 (T2):** DistilBERT; artifact runtime hỗ trợ biến thể fine-tuned và frozen.
- **Meta learner:** Logistic Regression kết hợp tín hiệu kênh, có chỉ báo kênh bị thiếu.

Bằng chứng đặc trưng: [features.py](./c3-service/vendor/c3phish/features.py); cấu hình học OOF/meta/cascade: [pipeline.py](./c3-service/vendor/c3phish/pipeline.py).

### 3.2 Training và calibration

Trong nghiên cứu C3, các kênh được huấn luyện trên train split; các dự đoán out-of-fold được dùng để huấn luyện meta learner. Calibration và ngưỡng conformal được tính trên tập calibration của email hợp lệ. Sau đó Learn-then-Test chọn điều kiện thoát sớm cho cascade trên tập validation tương ứng. Các bước calibration/cascade được hiện thực trong [pipeline.py](./c3-service/vendor/c3phish/pipeline.py) và [guarantees.py](./c3-service/vendor/c3phish/guarantees.py).

**Ranh giới trách nhiệm:** runtime PhishDetect không chạy lại quá trình train này. Service nạp các model/encoder đã có, gồm `seed0_models.joblib`, `seed0_c3ft.joblib` và thư mục DistilBERT trong `c3-service/vendor`. Vì vậy nên trình bày với giảng viên là **nhóm SE tích hợp mô hình/artifacts C3 do nhóm ATTT cung cấp**, không nói nhóm SE đã tự huấn luyện hoặc tự xác nhận kết quả nghiên cứu. Bằng chứng runtime: [engine.py](./c3-service/vendor/webapp/engine.py), [c3-service/README.md](./c3-service/README.md).

### 3.3 Evaluation — kết quả nghiên cứu được lưu

Tài liệu/bảng kết quả trong vendor báo cáo tập `main` sau M0 gồm 96.183 email và 86.955 campaign; kết quả chính là trung bình ± độ lệch chuẩn qua 5 seed. Với **C3-FT-Casc trên tác vụ email `main`**, bảng ghi MCC `0,9821 ± 0,0012`, recall ở điểm vận hành α=1% là `0,9929`, FPR thực nghiệm `0,0109`; recall strict ở α=0,1% là `0,9335`. Nguồn: [RESULTS_v2.md](./c3-service/vendor/RESULTS_v2.md), các bảng CSV trong [vendor/results/tables/](./c3-service/vendor/results/tables/), và bản đối chiếu [C3_PAPER_REVIEW_2026-10-10.md](./C3_PAPER_REVIEW_2026-10-10.md).

Đây là số liệu nghiên cứu **email** được báo cáo trong artifacts; không phải kết quả benchmark mới chạy cho URL, Gmail extension hoặc lưu lượng production. MCC không phải accuracy; α là mục tiêu kiểm soát FPR theo giả định calibration, không phải xác suất email cụ thể là phishing.

### 3.4 Inference đang tích hợp trong ứng dụng

1. Frontend hoặc extension gửi email đến FastAPI; với `.eml`, backend chuyển file đến API C3 tương ứng.
2. Backend adapter gửi request đến C3 service và kiểm tra schema/consistency của zone, score, flags và metadata; upstream timeout/unavailable/invalid response không được biến thành verdict giả. Bằng chứng: [c3_service.py](./phishdetect-backend/app/services/c3_service.py), [routes/scan.py](./phishdetect-backend/app/api/routes/scan.py).
3. C3 parse email, tạo đặc trưng và chạy tầng 1; cascade chỉ chạy DistilBERT/tầng 2 khi điều kiện nghiên cứu yêu cầu. Phản hồi chứa zone, điểm từng tầng nếu có, cờ α và thời gian. Bằng chứng: [engine.py](./c3-service/vendor/webapp/engine.py).
4. FastAPI chuyển zone thành nhãn giao diện, lưu scan snapshot/giải thích vào PostgreSQL, và trả kết quả cho client. Lịch sử được xem lại từ snapshot, không chạy lại model. Bằng chứng: [routes/scan.py](./phishdetect-backend/app/api/routes/scan.py), [models/scan.py](./phishdetect-backend/app/models/scan.py), [models/shap.py](./phishdetect-backend/app/models/shap.py).

**URL cần được trình bày tách biệt:** URL scan dùng `PredictorService.predict_url()` gọi learner XGBoost của kênh URL C3. Kênh này tạo đặc trưng URL, trả score và TreeSHAP; ngưỡng ứng dụng hiện là `0,5`, chưa calibrated/evaluated riêng cho bài toán URL độc lập và không phải conformal threshold của email. Model cũng không mở URL, truy vấn DNS hay xác nhận website đang hoạt động. Bằng chứng: [predictor_service.py](./c3-service/predictor_service.py), [C3_INTEGRATION.md](./C3_INTEGRATION.md), [url_model_service.py](./phishdetect-backend/app/services/url_model_service.py).

## 4. System Architecture

```mermaid
flowchart LR
    User[Người dùng] --> React[React + TypeScript]
    User --> Extension[Chrome Extension MV3]
    React -->|REST: /api/check-url, /api/check-email| FastAPI[FastAPI PhishDetect]
    Extension -->|REST: /api/v1/scan, /api/check-email| FastAPI
    FastAPI -->|email prediction API| C3[C3-Phish inference service]
    FastAPI -->|URL prediction API| C3
    C3 -->|email cascade: C3-FT-Casc / C3-Casc| EmailModel[Model + DistilBERT artifacts]
    C3 -->|URL-only: XGBoost channel| URLModel[URL learner artifacts]
    C3 ---|read-only vendor artifacts| Vendor[(c3-service/vendor)]
    FastAPI -->|users, scans, results, feedback| PostgreSQL[(PostgreSQL)]
    FastAPI -->|URL result cache + rate limit| Redis[(Redis)]
    Scheduler[Feed sync scheduler] -->|periodic import| ThreatFeeds[OpenPhish / PhishTank]
    Scheduler --> PostgreSQL
    Note[Threat-feed sync không nằm trong đường quyết định URL hiện tại]
    Scheduler -.-> Note
```

**Luồng chính:** React/extension chỉ gửi request đến FastAPI; backend giữ phần xác thực, validation, rate limit, persistence và điều phối sang C3. C3 là service riêng để cô lập dependencies/model ML khỏi ứng dụng web. PostgreSQL giữ nghiệp vụ và snapshot; Redis dùng cho cache/rate limit. Feed scheduler vẫn là subsystem backend, nhưng source scan URL hiện tại gọi URL model/cache chứ không tra threat-feed trước khi trả verdict. Bằng chứng tổng hợp: [compose.yaml](./compose.yaml), [routes/scan.py](./phishdetect-backend/app/api/routes/scan.py), [cache_service.py](./phishdetect-backend/app/services/cache_service.py), [threat_feed_service.py](./phishdetect-backend/app/services/threat_feed_service.py).

## 5. Deployment — từ local đến server

### 5.1 Demo local hiện có

Root Compose khởi chạy PostgreSQL, Redis, C3 và app web/API. Dockerfile nhiều stage build React bằng Node, sau đó đóng gói FastAPI/Python và frontend `dist` vào image ứng dụng; FastAPI phục vụ cả API lẫn SPA. C3 được build riêng, model vendor mount read-only. Port demo bind vào loopback; PostgreSQL lưu trong named volume. Có thể khởi động bằng:

```powershell
docker compose up --build -d
docker compose ps
```

Ứng dụng demo: `http://127.0.0.1:18000`; hướng dẫn và giới hạn dữ liệu được mô tả ở [DEMO_GUIDE.md](./DEMO_GUIDE.md). Không dùng `docker compose down -v` nếu cần giữ volume database. Demo defaults/secret không phù hợp để mở trực tiếp ra Internet.

### 5.2 Cấu hình server đang được mô tả

[render.yaml](./render.yaml) định nghĩa web/API container, PostgreSQL managed bên ngoài (Neon) và Redis/Key Value. Tuy nhiên, cấu hình nêu C3 chạy riêng và cần nhập `C3_BASE_URL`/`C3_API_KEY` khi có service; C3 chưa phải một service do Blueprint này tự deploy. Do đó, đây là **khung triển khai web/API**, chưa phải bằng chứng hệ thống public đầy đủ đã chạy thành công với C3.

### 5.3 Lộ trình đưa lên server an toàn

1. **Chuẩn hóa cấu hình:** tách secret khỏi image/source; đặt JWT secret, database URL, Redis URL, C3 URL/key, CORS origins và proxy trust theo môi trường. Không đưa C3 key vào React, extension hoặc `VITE_*`.
2. **Triển khai dữ liệu:** dùng PostgreSQL managed có backup/restore, TLS và quyền truy cập nội bộ; bổ sung migration có version và quy trình rollback trước khi nâng schema production. Cấu hình Redis private network và chính sách eviction phù hợp cache/rate limit.
3. **Triển khai C3:** chạy container C3 riêng trên máy có đủ RAM/CPU (và GPU nếu chọn), gắn artifacts đã kiểm hash ở chế độ read-only; giới hạn network, một worker theo hướng dẫn runtime, health-check `/api/health`, và cấp C3 endpoint/key cho backend qua secret store.
4. **Triển khai ứng dụng:** build/publish image web/API, bật HTTPS qua managed ingress/reverse proxy, đặt health-check `/health`, xác minh kết nối PostgreSQL/Redis/C3 và kiểm tra `/api/email-engine` + `/api/url-engine`.
5. **Nghiệm thu sau deploy:** chạy smoke scan URL/email, `.eml`, guest/auth/history, timeout/offline, quyền owner/admin, extension trên browser thật; kiểm tra logs không ghi nội dung email/token, đo tải/latency và kiểm tra phục hồi database.
6. **Phát hành extension:** trước khi dùng public API, hoàn thiện cấu hình origin HTTPS và host permissions có chọn lọc; sau đó kiểm tra consent Gmail và API permissions ở Chrome/Edge thật. Hiện extension ghi rõ chỉ chấp nhận địa chỉ localhost.

## 6. Trạng thái và kế hoạch tiếp theo

| Ưu tiên | Công việc | Tiêu chí hoàn thành đề xuất |
|---|---|---|
| **P0 — dữ liệu và triển khai** | Chốt retention/consent cho email; đánh giá mã hóa dữ liệu scan lưu trong DB; thiết lập backup/restore, migration versioned, secret management và cấu hình production. | Có chính sách dữ liệu được công bố; có migration/rollback và thử restore; production không dùng demo defaults; kiểm tra quyền truy cập và log. |
| **P0 — Extension thực tế** | Hoàn thành test trên Chrome/Edge thật với API target thực; xử lý permissions/reload/tắt bật; xác nhận Gmail chỉ quét thư đang mở. | Đã cấp optional permissions thật; pass các ca URL/Gmail/chuyển nhanh/backend offline và không hiện kết quả cũ; manual scan vẫn chạy; tài liệu nêu rõ chỉ overlay sau khi trang render. |
| **P1 — C3 deployment** | Provision service C3 riêng, cố định model revision/artifact hash, resource limits, network/API key, health và monitor. | Server backend và C3 kết nối ổn định; health hai engine ready; có xử lý timeout/503; không có prediction fallback. |
| **P1 — đánh giá URL** | Thiết kế test set URL độc lập, tránh leakage theo domain/campaign/time; đo precision/recall/FPR, threshold và calibration phù hợp deployment. | Có báo cáo URL riêng được kiểm chứng; không dùng số liệu email để quảng bá chất lượng URL. |
| **P1 — CI và kiểm thử liên phân hệ** | Tự động hóa frontend build/e2e, backend API/DB contract, C3 runtime contract và extension unit/smoke tests. | Pipeline chạy nhất quán; test có mock được phân biệt với test model thật và test browser permission thật. |
| **P2 — hoàn thiện sản phẩm/SRS** | Đối chiếu use cases còn thiếu; cấu hình email delivery thật nếu yêu cầu; hoàn thiện monitoring, audit, retention và runbook vận hành. | Có bảng traceability requirement → code → test và checklist release. |

## 7. Kiểm thử và giới hạn xác nhận

- **Frontend:** có lệnh `npm run build`, Playwright e2e và các test URL/C3/session/UI trong [package.json](./phishdetect-frontend/package.json) và [tests/](./phishdetect-frontend/tests/).
- **Backend:** có unit/regression/integration audits trong [phishdetect-backend/tests/](./phishdetect-backend/tests/) và hướng dẫn chạy trong [README.md](./phishdetect-backend/README.md).
- **C3:** có unit/contract tests ở [c3-service/tests/](./c3-service/tests/); tài liệu [c3-service/README.md](./c3-service/README.md) ghi nhận kiểm tra consistency trên runtime artifacts. Kiểm tra consistency không phải huấn luyện hoặc đánh giá độc lập mô hình.
- **Extension:** có unit và browser smoke tests ở [phishdetect-extension/tests/](./phishdetect-extension/tests/); ghi nhận kiểm thử gần nhất gồm 17/17 unit tests và các smoke test popup/Gmail/page guard. Các bài test mock quyền Chrome; permission prompt và hành vi thực tế vẫn cần xác nhận trên profile trình duyệt người dùng.

Báo cáo này chỉ tạo tài liệu và **không chạy lại build/test**, không kiểm tra trực tiếp một server production đang hoạt động, không đo lại benchmark C3, và không xác nhận permission prompt trên Chrome thật.

## Kết luận

PhishDetect đã đạt mức **MVP/demo tích hợp có mã nguồn và đường chạy rõ ràng**, nhất là ở lớp web/API, persistence và tích hợp inference C3. Phần nhóm Software Engineering nên bảo vệ trong báo cáo là kiến trúc, API integration, data flow, lưu trữ, giao diện, Docker và kiểm thử tích hợp. C3-Phish nên được mô tả là model/runtime do nhóm ATTT cung cấp và được ứng dụng tích hợp; Auto Scan Extension nên mô tả là prototype đang kiểm thử, có overlay thông báo nhưng không chặn trước khi tải. Server public, an toàn dữ liệu production, đánh giá URL độc lập và kiểm thử permission/browser cuối vẫn là các bước tiếp theo, không nên báo cáo như đã hoàn thành.
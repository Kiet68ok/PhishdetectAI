# PHISHDETECT — BÁO CÁO TIẾN ĐỘ KTPM

**Nhóm Software Engineering:** Kiệt và Nhân  
**Thời lượng:** khoảng 4–5 phút  
**Quy ước:** “Đã triển khai” nghĩa là có trong source và phục vụ demo local; không đồng nghĩa đã triển khai public. “Cần xác nhận” là có code/test mô phỏng nhưng chưa kiểm tra đầy đủ trên môi trường người dùng thật.

## Slide 1/4 — System Architecture

```mermaid
flowchart LR
    U[Người dùng] --> FE[React + TypeScript]
    U --> EX[Chrome Extension MV3]
    FE -->|REST API| BE[FastAPI]
    EX -->|REST API| BE
    BE -->|Email / URL inference| C3[C3-Phish service]
    C3 --> M[(Model artifacts)]
    BE --> PG[(PostgreSQL)]
    BE --> R[(Redis)]
```

- Web và extension gửi yêu cầu đến **FastAPI**; backend điều phối sang C3 và trả kết quả thực tế.
- PostgreSQL lưu tài khoản, lịch sử và kết quả; Redis hỗ trợ cache URL và giới hạn request.
- C3 chạy thành service riêng, tách khỏi API nghiệp vụ.

**Lời thuyết trình — Kiệt (khoảng 55 giây):**  
“Em xin giới thiệu kiến trúc tổng thể. Người dùng thao tác trên website React hoặc extension Chrome. Cả hai gọi API FastAPI, không gọi trực tiếp database hay mô hình. Backend kiểm tra request, chuyển nội dung cần phân tích sang service C3, sau đó lưu kết quả và trả về cho giao diện. PostgreSQL quản lý tài khoản, lịch sử và kết quả; Redis hỗ trợ cache và giới hạn tần suất. Việc tách C3 thành service riêng giúp cô lập các thư viện mô hình khỏi backend chính và thuận lợi hơn khi triển khai từng thành phần. Sơ đồ này mô tả kiến trúc hiện có của demo, chưa có nghĩa là hệ thống đã được public.”**

**Bằng chứng:** [compose.yaml](./compose.yaml), [main.py](./phishdetect-backend/app/main.py), [api/index.ts](./phishdetect-frontend/src/api/index.ts).

---

## Slide 2/4 — System Implementation

**Đã triển khai trong bản demo**

- **Frontend:** React/TypeScript; quét URL, quét email (soạn nội dung, raw, `.eml`), hiển thị kết quả, tài khoản, history, feedback và trang quản trị.
- **Backend:** FastAPI; API scan, xác thực/phân quyền, lưu snapshot kết quả, history, giải thích, feedback và trạng thái kết nối mô hình.
- **Database:** PostgreSQL lưu user, session, scan, explanation, feedback và audit; Redis dùng cho cache URL/rate limit.
- Khi dịch vụ mô hình lỗi, API thể hiện lỗi/trạng thái không sẵn sàng, không tự tạo kết quả thay thế.

**Lời thuyết trình — Nhân (khoảng 60 giây):**  
“Về triển khai chức năng, website hiện hỗ trợ quét URL và ba cách nhập email: nhập nội dung, email raw và tải file EML. Người dùng có thể đăng ký, đăng nhập, xem lịch sử và gửi phản hồi; admin có trang quản trị riêng. FastAPI cung cấp các API tương ứng và lưu snapshot kết quả để khi mở lại history thì xem đúng kết quả ban đầu, không chạy lại mô hình. PostgreSQL lưu dữ liệu nghiệp vụ, còn Redis hỗ trợ cache URL và rate limit. Điểm quan trọng là khi C3 không sẵn sàng, hệ thống báo lỗi thay vì hiển thị một verdict giả.”

**Bằng chứng:** [App.tsx](./phishdetect-frontend/src/App.tsx), [EmailScanPage.tsx](./phishdetect-frontend/src/pages/EmailScanPage.tsx), [routes/scan.py](./phishdetect-backend/app/api/routes/scan.py), [models/scan.py](./phishdetect-backend/app/models/scan.py).

---

## Slide 3/4 — AI Integration & Chrome Extension

- **Tích hợp AI:** FastAPI gọi API C3, kiểm tra cấu trúc phản hồi, lưu và trả kết quả cho web/extension. Nhóm KTPM tích hợp runtime/artifacts được cung cấp; không tuyên bố tự huấn luyện mô hình.
- **Extension MV3:** Có Auto URL Scan và Gmail scan theo opt-in; overlay góc màn hình hiển thị trạng thái và kết quả từ backend.
- **Giới hạn cần nói rõ:** overlay xuất hiện sau khi trang đã render, không chặn điều hướng. Gmail chỉ đọc email đang mở và phần nội dung hiển thị được sau khi người dùng đồng ý.
- **Chưa xác nhận đầy đủ:** quyền Chrome và luồng Gmail trên profile/trình duyệt thật; API extension hiện cấu hình cho localhost.

**Lời thuyết trình — Kiệt (khoảng 65 giây):**  
“Ở phần AI, website và extension gửi dữ liệu về backend; backend mới là thành phần giao tiếp với C3, xác thực cấu trúc kết quả rồi trả về cho client. Phần KTPM của nhóm là tích hợp và trình bày kết quả, không phải huấn luyện lại mô hình. Extension hiện có code cho tự quét URL và Gmail có sự đồng ý; kết quả hiện bằng overlay ngay trên trang. Tuy nhiên đây là thông báo sau khi trình duyệt đã tải nội dung, không phải cơ chế chặn trước khi truy cập. Với Gmail, extension chỉ xử lý email đang mở và nội dung đọc được. Một số smoke test dùng mock quyền Chrome, nên vẫn cần xác nhận cấp quyền và chạy luồng thật trên trình duyệt người dùng.”**

**Bằng chứng:** [c3_service.py](./phishdetect-backend/app/services/c3_service.py), [manifest.json](./phishdetect-extension/manifest.json), [gmail-content.js](./phishdetect-extension/gmail-content.js), [README.md](./phishdetect-extension/README.md).

---

## Slide 4/4 — Deployment & Progress

- **Demo local:** Docker Compose chạy web/API, PostgreSQL, Redis và C3; website tại `http://127.0.0.1:18000`.
- **Kiểm thử đã ghi nhận:** extension có 17/17 unit tests và browser smoke tests đạt với quyền được mock; backend/C3 có bộ contract và regression tests.
- **Chưa hoàn thành:** chưa deploy public; prompt/quyền Chrome thật chưa xác nhận; C3 server public chưa được cấu hình; cần hoàn thiện migration và chính sách bảo vệ/retention dữ liệu.
- **Tiếp theo:** kiểm thử end-to-end trên Chrome/Edge thật; triển khai C3 và web/API với HTTPS, secrets và database managed; bổ sung migration, backup và kiểm thử release.

**Lời thuyết trình — Nhân (khoảng 65 giây):**  
“Hiện nhóm chạy được demo bằng Docker Compose tại địa chỉ local, gồm frontend/backend, database, Redis và C3. Các kiểm thử unit và smoke test extension đã chạy, nhưng một phần dùng mock quyền trình duyệt; vì vậy chúng em chưa khẳng định toàn bộ luồng đã được nghiệm thu trên Chrome thật. Hệ thống cũng chưa được deploy public. Công việc tiếp theo là kiểm tra end-to-end với quyền thật, chuẩn bị service C3 trên môi trường server, cấu hình HTTPS và secrets, đồng thời bổ sung migration, backup và chính sách lưu trữ dữ liệu. Như vậy, kết quả hiện tại là một bản demo tích hợp đang hoàn thiện, không phải sản phẩm production đã phát hành.”

**Bằng chứng:** [DEMO_GUIDE.md](./DEMO_GUIDE.md), [compose.yaml](./compose.yaml), [render.yaml](./render.yaml), [phishdetect-extension/tests/](./phishdetect-extension/tests/).
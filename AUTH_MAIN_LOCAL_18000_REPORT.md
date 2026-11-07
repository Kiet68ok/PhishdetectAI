# Authentication main local 18000 — report

Ngày thực hiện: 04/11/2026 (UTC+07:00)  
Phạm vi: Docker Compose local tại `http://127.0.0.1:18000`. Không SSH, deploy VPS, commit, push, reset database/volume, sửa C3 hay sửa Chrome Extension.

## 1. Trạng thái ban đầu

- App chính, PostgreSQL, Redis và C3 local đang chạy trong Compose project `phishdetect`.
- Database chính có 11 user, 58 `auth_sessions`, 294 `scan_history` và chưa có `alembic_version`, `email_verification_tokens` hoặc `auth_identities`.
- Admin cũ vẫn tồn tại: `role=admin`, `status=active`, email đã xác minh và password hash có đúng cấu trúc bcrypt. Không đọc giá trị hash, không kiểm tra/đổi mật khẩu, role, ID hay dữ liệu của admin.
- Source/image đã có router Email Verification và Google OAuth, nhưng Compose chưa truyền cấu hình SMTP/Mailpit hoặc Google OAuth cho app chính.

## 2. Backup và restore kiểm chứng

1. Tạo backup PostgreSQL chính có timestamp tại:
   `.tmp/main-18000-auth-migration-20261104-172437/main-pre-auth.dump`
2. SHA-256 backup: `37886F50FF84CE60AAEE5DB7E88308442BCC7FDD501087E0CC311A7227E2648D`.
3. Tạo schema-only dump cùng thư mục.
4. Restore backup vào PostgreSQL cô lập `phishdetect-main-auth-restore-20261104-172437` (cổng loopback `16433`), không dùng volume chính.
5. Bản restore có đúng 11 user, 58 session, 294 lịch sử quét; admin cũ vẫn `admin`, `active`, bcrypt hợp lệ.

Container restore cô lập vẫn được giữ lại để đối chiếu; không xóa volume/database nào.

## 3. Migration

Pilot trên bản restore rồi mới áp dụng vào database chính:

- `20261103_01_email_verification`: thêm bảng token xác minh một lần, lưu hash.
- `20261103_02_google_identity`: thêm `auth_identities`, thêm `email_verified_via`, cho phép `password_hash` NULL cho tài khoản Google-only.

Sau pilot và trên database chính, revision là `20261103_02`.

Kết quả preservation sau migration chính:

| Dữ liệu | Trước | Sau migration + E2E | Ghi chú |
| --- | ---: | ---: | --- |
| Users | 11 | 12 | +1 fixture Email Verification E2E được giữ lại |
| Admin | 1 | 1 | Admin cũ không đổi role/status/hash structure |
| Sessions | 58 | 59 | +1 session fixture đã logout/revoked |
| Scan history | 294 | 294 | Không chạy scan, không thay đổi history |
| Google identities | 0 | 0 | Google OAuth chưa thực hiện trên 18000 |
| Verification tokens | 0 | 1 | Token fixture đã dùng, lưu hash |

Không chạy downgrade vì schema hiện có dữ liệu auth và migration chủ động từ chối rollback phá hủy.

## 4. Thay đổi source/config local

Các file chỉnh trong lượt đưa auth lên 18000:

- `compose.yaml`: thêm Mailpit local (UI `127.0.0.1:18026`), biến SMTP/Email Verification/Google OAuth cho `app`; không thay C3, Redis hoặc PostgreSQL.
- `.env.local.example`: thêm mẫu cấu hình Email Verification và Google cho callback 18000.
- `.env` (ignored): chỉ tạo khung Google local, mặc định `GOOGLE_OAUTH_ENABLED=false`; không có secret.
- `phishdetect-backend/.env.example`: sửa callback/origin mẫu sang 18000.
- `README.md`, `phishdetect-backend/README.md`, `phishdetect-frontend/README.md`: bỏ hướng dẫn kích hoạt demo và ghi đúng luồng Email Verification/Mailpit 18000.

Các module auth, frontend và migration đang có trong working tree là phần triển khai từ các giai đoạn Email Verification/Google OAuth trước đó; không có file C3/vendor/model/Extension nào bị sửa trong lượt này.

## 5. Docker đã thao tác

- Rebuild duy nhất image `phishdetect:local` (FastAPI + frontend build).
- Recreate duy nhất service `app` bằng `docker compose up -d --no-deps app`.
- Tạo service/volume Mailpit local riêng cho Compose chính.
- Không rebuild/restart C3, PostgreSQL hoặc Redis chính. Không tác động VPS.

## 6. Kết quả kiểm thử

| Hạng mục | Kết quả | Bằng chứng/phạm vi |
| --- | --- | --- |
| Frontend production build | PASS | TypeScript + Vite build thành công |
| Backend auth unit/regression | PASS | 28 tests: edge, Email Verification, Google OAuth, admin bootstrap |
| Restore backup | PASS | Restore độc lập, count/user admin đúng |
| Pilot migration trên restore | PASS | `20261103_02`, user/session/history/admin giữ nguyên |
| Migration chính | PASS | Revision `20261103_02`, preservation query PASS |
| Email Verification 18000 | PASS | Register → Mailpit → verify → login → refresh → logout |
| App health/root | PASS | `/health` OK, web root HTTP 200 sau recreate |
| C3 runtime | Chưa thực hiện scan mới | Không gửi scan để tránh thêm lịch sử/cache trong lượt auth |
| Đăng nhập admin cũ bằng mật khẩu thật | FAIL (401 đã quan sát) | Xem chẩn đoán ở mục 11; không reset password |
| Google OAuth configuration/authorization start 18000 | PASS | Credentials có mặt/đúng dạng, app nhận config, status enabled, Google authorize URL đúng callback + state/nonce/PKCE |
| Google Login thật 18000 | CHƯA KIỂM THỬ | Cần chủ tài khoản chọn Gmail và hoàn tất callback thật trong Chrome |
| Liên kết Google 18000 | BLOCKED | Phụ thuộc Google Login 18000 |

Lần E2E đầu dùng domain `.invalid` và bị API validation chặn trước khi tạo record. Lần sau dùng fixture `@example.com` và PASS; không in email fixture hoặc token.

## 7. Google OAuth — bước chủ tài khoản cần làm

1. Trong Google Cloud Console, mở OAuth client Web Application đang dùng cho test.
2. Thêm **Authorized redirect URI** chính xác:
   `http://127.0.0.1:18000/api/auth/google/callback`
3. Không xóa callback 18010 nếu vẫn muốn giữ môi trường test cũ.
4. Mở root `.env` (file Git ignored) và tự điền:

   ```dotenv
   GOOGLE_OAUTH_ENABLED=true
   GOOGLE_CLIENT_ID=<Client ID>
   GOOGLE_CLIENT_SECRET=<Client Secret>
   GOOGLE_REDIRECT_URI=http://127.0.0.1:18000/api/auth/google/callback
   ```

5. Không gửi Client Secret, access token, refresh token hay authorization code vào chat.
6. Báo lại sau khi hoàn tất. Khi đó chỉ cần recreate service `app`; sau đó kiểm thử Google login mới, login lần hai, Google-only và liên kết từ Profile.

Google trên 18000 đang **tắt có chủ đích** cho tới khi các bước trên hoàn tất. Không được coi đây là lỗi mật khẩu hay lỗi C3.

## 8. Admin cũ

- Database chính vẫn chứa account admin cũ ở trạng thái active và hash bcrypt hợp lệ.
- Migration không UPDATE user cũ, không reset password, không thay role, ID, session hay scan history.
- Lỗi 401 đã từng thấy ở 18010 là do account admin chính không tồn tại trong database test độc lập, không phải do migration làm sai mật khẩu.
- Cần chủ tài khoản tự đăng nhập bằng UI 18000 để xác nhận mật khẩu thật còn hoạt động. Nếu thất bại, dừng tại thông báo lỗi; không đặt lại password. Khi đó sẽ đối chiếu log/status và đề xuất reset một lần có xác minh quyền sở hữu để bạn phê duyệt riêng.

## 9. Khởi động local về sau

```powershell
cd C:\Users\dotha\OneDrive\Desktop\phishdetect
docker compose up -d --build
docker compose ps
```

- Website: `http://127.0.0.1:18000`
- Mailpit chính: `http://127.0.0.1:18026`
- Pgweb local: `http://127.0.0.1:8082`

Không dùng `docker compose down -v`, `docker volume prune`, reset database hoặc copy database 18010 sang 18000.

## 10. Xác nhận giới hạn

- Không commit/push GitHub.
- Không deploy/SSH VPS.
- Không reset password admin, không cấp admin tự động.
- Không xóa database/volume.
- Không sửa C3/service vendor/model weights hoặc Chrome Extension.

## 11. Chẩn đoán hồi quy đăng nhập ngày 04/11

### Admin email/mật khẩu

Kết quả kiểm tra runtime, không lộ secret:

- Container `app` dùng host database `postgres`, database `phishdetect`; PostgreSQL chính có kết nối app đang mở.
- Lưu ý đối chiếu: lần kiểm tra ban đầu dùng địa chỉ admin được cung cấp ở phiên trước và thấy một admin hợp lệ. Ngày 04/11, chủ dự án xác nhận lại một **địa chỉ admin khác** đang nhập trên UI. Truy vấn read-only bằng digest cho địa chỉ vừa xác nhận trả về **0 bản ghi** trong PostgreSQL chính 18000.
- Vì account vừa xác nhận không tồn tại trong database này, backend không thể đến bước bcrypt cho account đó.
- App log đã ghi các lượt `POST /api/auth/login` với HTTP `401`, không có traceback, lỗi database hay HTTP 503.
- `auth.py` chỉ trả 401 tại nhánh không tìm thấy user hoặc `bcrypt.checkpw` trả false. Với địa chỉ admin vừa xác nhận, nguyên nhân thực tế của 401 là nhánh **không tìm thấy user**. API giữ thông báo chung để không tiết lộ email nào đã đăng ký.
- Migration `20261103_01` chỉ thêm bảng token; `20261103_02` chỉ thêm cột/bảng và nới `password_hash` nullable. Không migration nào UPDATE hash, role, status, ID, session hoặc history. Hàm verify vẫn dùng bcrypt và giữ tương thích hash legacy bằng cách cắt input ở 72 byte.

Kết luận: không có bằng chứng lỗi code hoặc hạ tầng làm admin bị khóa. Địa chỉ đang dùng thuộc một môi trường/database khác hoặc chưa từng được tạo trong volume chính hiện tại. Chưa được phép reset password nên không thực hiện khôi phục. Không dùng password thật từ chat/terminal để thử. Nếu cần đưa account này vào 18000, cần quyết định riêng: xác định đúng email của admin đã có, hoặc quy trình tạo/khôi phục có xác minh quyền sở hữu và phê duyệt.

### Google OAuth

Sau khi chủ dự án cấu hình Google Cloud và root `.env`, runtime/Compose đã đọc đúng biến `GOOGLE_OAUTH_*`:

- `GOOGLE_OAUTH_ENABLED=true`.
- Client ID và Client Secret đều có mặt, không rỗng và có định dạng bề ngoài hợp lệ; giá trị không được ghi ra log/báo cáo.
- Redirect URI runtime: `http://127.0.0.1:18000/api/auth/google/callback`.
- App đã được recreate riêng để nạp `.env`; PostgreSQL, Redis và C3 không bị restart.
- `/health` trả `ok`; `/api/auth/google/status` trả `enabled=true`.
- `POST /api/auth/google/start` trả 200 và URL ủy quyền có host Google, đúng redirect URI, có `state`, `nonce` và PKCE `S256`. Lượt này chỉ tạo state Redis TTL ngắn; không tạo user/session hay callback.

Nút Google trên frontend phải được bật theo status backend. Google Login thật, Google-only, refresh/logout/login lại và liên kết account vẫn cần chủ tài khoản hoàn tất callback trong Chrome; chưa đánh dấu PASS trước bước đó.

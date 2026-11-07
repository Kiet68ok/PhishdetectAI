# Email Verification — môi trường test local riêng

> Giai đoạn 3 đã bổ sung Google OAuth và migration `20261103_02`.
> Với source mới, dùng virtualenv và lệnh khởi động trong [AUTH_GOOGLE_LOCAL.md](AUTH_GOOGLE_LOCAL.md).
> Hướng dẫn email/Mailpit bên dưới vẫn áp dụng; Google mặc định tắt nếu chưa cấu hình.

Phạm vi: giai đoạn 2, không Google OAuth, không đổi JWT/refresh-token/logout,
không áp dụng migration vào database đang dùng, không cập nhật Docker 18000/VPS.

## Truy cập

| Dịch vụ test | Địa chỉ |
| --- | --- |
| Website + FastAPI test | http://127.0.0.1:18010/register |
| Mailpit (đọc thư test) | http://127.0.0.1:18025 |
| SMTP test | 127.0.0.1:11025 |
| PostgreSQL test | 127.0.0.1:15432, database `phishdetect_auth_test` |
| Redis test | 127.0.0.1:16379 |

Compose project là `phishdetect-auth-test`, volume riêng `auth_test_pg` và
`auth_test_mail` (Docker thêm prefix project). Mailpit không chuyển tiếp thư ra
Internet; thư chỉ được nhận bằng SMTP và xem trong giao diện Mailpit. Đây chưa
phải kiểm thử email đến Gmail. Các cổng đều bind `127.0.0.1`.

## Chạy từ PowerShell

Tại thư mục PhishDetect gốc:

```powershell
docker compose -f compose.auth-test.yaml up -d
cd phishdetect-frontend
npm run build
cd ../phishdetect-backend
python -B auth_test_local.py setup
python -B auth_test_local.py serve
```

`setup` chỉ dùng DSN test cố định trong `auth_test_local.py`: tạo schema nền cho
database test trống, rồi chạy Alembic. Nó không tạo admin, không chạy scheduler,
không gọi C3. Chạy lại `setup` không reset dữ liệu. `serve` dùng router/middleware
thật của ứng dụng nhưng lifespan test chỉ kiểm tra schema, không sửa schema hoặc
chạy seed/feed scheduler. Không dùng lệnh uvicorn thông thường với `.env` hiện tại
để chạy bài thử này. Không dùng `docker compose up` thiếu `-f compose.auth-test.yaml`.

Mailpit được ghim digest từ mirror GHCR chính thức để tránh phụ thuộc tag latest.
Không cần sửa `.env` hiện có; runner cấu hình giá trị công khai chỉ dành cho test
trong process con. Không tái sử dụng thông tin đăng nhập hoặc khóa ký test cho VPS.

## Thử bằng trình duyệt

1. Mở http://127.0.0.1:18010/register. Dùng tên duy nhất và email thử nghiệm,
   ví dụ `kiet-auth-01@example.com`; không dùng mật khẩu tài khoản thật.
2. Sau đăng ký, giao diện chỉ báo thư đã được tiếp nhận nếu SMTP trả thành công.
   Nếu SMTP lỗi, tài khoản vẫn pending và trang hiện rõ chưa gửi được thư.
3. Mở Mailpit http://127.0.0.1:18025, chọn thư đúng người nhận.
4. Mở liên kết **Xác minh email**, rồi nhấn **Xác minh email** trên website.
   GET mở trang không kích hoạt tài khoản: trình quét liên kết/prefetch không được
   tiêu thụ token. Token nằm trong fragment, bị xóa khỏi thanh địa chỉ sau khi đọc.
5. Khi xác minh thành công, chọn **Đến trang đăng nhập** và đăng nhập.
6. Mở lại liên kết để thấy thông báo đã sử dụng. Gửi lại email từ
   http://127.0.0.1:18010/verification-pending nếu cần liên kết mới.

Token ngẫu nhiên 32 byte (256 bit), lưu SHA-256 trong PostgreSQL, mặc định hết hạn
sau 24 giờ. Transaction khóa user rồi token, chống hai yêu cầu dùng cùng mã.
Xác minh thành công thu hồi các token chưa dùng khác của cùng tài khoản. Gửi lại
không hủy liên kết cũ ngay: nếu SMTP lỗi, liên kết cũ còn hạn vẫn dùng được.

## Cooldown, lỗi và quyền riêng tư

- Cooldown 60 giây dùng chung đăng ký/gửi lại cho cùng email đã chuẩn hóa.
- Tối đa 5 yêu cầu gửi email mỗi giờ/địa chỉ, 20 yêu cầu/phút/IP/loại hành động.
- Redis chỉ dùng namespace `auth:verification:v1:*`; không đụng cache/quota quét.
- Redis lỗi: fail closed `503`, không gửi email bỏ qua giới hạn.
- Rate limit: `429` + `Retry-After`; frontend dùng thời gian server trả về.
- Gửi lại trả `202` và cùng thông điệp cho email không có, pending, active,
  locked hoặc gửi lỗi. SMTP/tra cứu tài khoản được thực hiện sau response để
  tránh lộ sự tồn tại của email qua độ trễ SMTP.
- Gửi lại dùng background task trong process, chưa có hàng đợi bền vững. Nếu
  process dừng trước khi xử lý, người dùng có thể gửi lại sau cooldown. `202`
  chỉ xác nhận tiếp nhận yêu cầu, không tuyên bố email đã được gửi.
- API không trả token xác minh; JWT kích hoạt cũ không được chấp nhận. GET
  `/api/auth/verify-email` không còn kích hoạt tài khoản.
- Không log mật khẩu, token, người nhận hoặc phản hồi SMTP chứa thông tin riêng.

## Migration và tương thích dữ liệu

Revision: `phishdetect-backend/alembic/versions/20261103_01_email_verification.py`.
Đây là điểm bắt đầu quản lý phiên bản cho phần mới, đặt trên schema PhishDetect
hiện có; không phải migration dựng toàn bộ ứng dụng từ database trống.

Chỉ thêm bảng `email_verification_tokens` và index. Không sửa users, roles,
timestamps xác minh cũ, auth_sessions, lịch sử quét hay feedback. Tài khoản active
cũ tiếp tục đăng nhập; tài khoản pending phải xác minh qua email mới. Không suy
diễn rằng timestamp xác minh từ bản demo là bằng chứng email thật.

`init_db()` loại trừ bảng token khỏi `create_all`: import router/restart không
được tự tạo bảng xác minh. Database cần migration được duyệt trước khi dùng auth mới.

Rollback tự động chỉ cho phép bảng token rỗng. Nếu có token, migration từ chối
drop bảng để tránh mất dữ liệu. Trước khi dùng database chính cần duyệt backup
`pg_dump` vào nơi an toàn, kiểm thử restore ở database riêng, duyệt migration và
cập nhật frontend/backend đồng bộ. Nếu rollback ứng dụng sau khi đã có token,
ưu tiên giữ bảng cộng thêm và duyệt xử lý token riêng; không reset database.

## Kiểm thử

```powershell
# Tại phishdetect-backend; chỉ PostgreSQL/Redis/Mailpit test được phép kết nối.
python -B auth_test_local.py test

# Giữ server test 18010 đang chạy, mở terminal khác tại phishdetect-frontend:
node node_modules/@playwright/test/cli.js test tests/email-verification.local.spec.ts --reporter=line --output=test-results/auth-email-run
```

Test integration kiểm tra SMTP thật vào Mailpit, pending/login, token hash, hạn
dùng, replay, race, gửi lại/cooldown/quota, lỗi kết nối SMTP, JWT cũ, khóa tài khoản,
refresh/logout/admin regression. Probe migration trong schema riêng của database
test kiểm tra upgrade/downgrade không thay bản ghi user/session/history cũ và
không cho drop bảng token đã có dữ liệu. Không flush Redis hoặc xóa tài khoản.

Playwright dùng Chrome với profile mới: một bài E2E dùng SMTP/API thật, một bài
kiểm tra layout 360/768/1366px, một bài bàn phím và ba bài dùng mock để kiểm tra lỗi/loading/cooldown.
Chỉ truy cập 18010/18025. Screenshot nằm trong `phishdetect-frontend/test-results/`.
Các script audit cũ còn phụ thuộc `demo_verification_token` không dùng để kiểm
thử phiên bản auth mới. Không chạy hàng loạt audit trên database chính.

## SMTP thật ở giai đoạn sau

Chưa cấu hình hay gửi thư ra ngoài Mailpit. Khi được duyệt, cấu hình biến môi trường
backend `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY=starttls` (hoặc `ssl`),
`SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `VERIFICATION_WEB_ORIGIN`.
Dùng địa chỉ gửi được nhà cung cấp cho phép; không có địa chỉ Gmail mặc định.
Production yêu cầu HTTPS cho liên kết và TLS cho SMTP. Không đưa credential vào
frontend, Git hay chat; `.env.example` chỉ mô tả tên biến.

## Phạm vi file

Backend sửa: `app/api/routes/auth.py`, `app/core/{config,database,email,security}.py`,
`app/main.py`, `app/schemas/auth.py`, `tests/test_auth_edges.py`, `.env.example`, `README.md`.

Backend thêm: `app/models/email_verification.py`, `app/services/auth_rate_limit.py`,
`app/services/email_verification.py`, `alembic.ini`, `alembic/env.py`,
`alembic/script.py.mako`, revision `20261103_01`, `auth_test_local.py`,
`tests/test_email_verification.py`, `tests/integration_email_verification.py`.

Frontend sửa: `src/App.tsx`, phần auth của `src/api/{client,index}.ts`,
`src/context/AuthContext.tsx`, `src/components/AuthShell.tsx`,
`src/pages/{LoginPage,RegisterPage,VerifyEmailPage}.tsx`, `README.md`.

Frontend thêm: `src/api/auth-errors.ts`, `src/auth.css`,
`src/components/AuthPasswordField.tsx`, `src/pages/VerificationPendingPage.tsx`,
`tests/email-verification.local.spec.ts`.

Root thêm: `compose.auth-test.yaml`, tài liệu này.
Thay đổi `AppLayout.tsx` bỏ nhãn “CỤC BỘ” là thay đổi có sẵn, được giữ nguyên.

Chưa triển khai Google OAuth, reset mật khẩu, HttpOnly refresh cookie hoặc migration
vào database đang dùng. Chưa commit, push hoặc deploy. C3 và Extension không thay đổi.

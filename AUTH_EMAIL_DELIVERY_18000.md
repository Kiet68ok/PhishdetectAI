# PhishDetect AI — Email xác minh và đặt lại mật khẩu tại local 18000

## Nguyên nhân đã xác định

Backend trong `phishdetect-app-1` đang dùng `SMTP_HOST=mailpit`, cổng `1025`, kết nối `plain`, không có SMTP username/password. Liên kết email trỏ đúng `http://127.0.0.1:18000`.

Mailpit hiện chỉ nhận và giữ thư trong mạng Docker; chưa cấu hình chuyển tiếp ra dịch vụ email bên ngoài. Vì vậy Gmail thật không nhận được thư dù Mailpit chấp nhận email. Đây là cấu hình môi trường hiện tại, không phải bằng chứng Gmail đã chuyển thư vào Spam.

Khi điều tra, Mailpit đã có **6 email xác minh và 1 email đặt lại mật khẩu**. Không thấy cảnh báo lỗi SMTP tương ứng. Có thể xem hộp thư local tại `http://127.0.0.1:18026`. Số thư có sẵn này chỉ là bằng chứng thư được lưu trong Mailpit; kết quả kiểm thử mới nằm ở bảng bên dưới.

Root `.env` và `phishdetect-backend/.env` chưa khai báo các khóa SMTP; Compose đang cung cấp giá trị Mailpit mặc định. Root `.env` đã có cấu hình Google OAuth, nhưng OAuth Client Secret không phải mật khẩu SMTP.

## Phần đã sửa

- Tái sử dụng SMTP service hiện có cho cả hai luồng; kiểm tra host, địa chỉ người gửi và credentials bị thiếu một nửa trước khi kết nối.
- Bắt buộc TLS khi gửi SMTP credentials. Mailpit local không credentials vẫn dùng `plain` được.
- Phân loại lỗi bằng mã an toàn: `configuration`, `authentication`, `tls`, `connection`, `recipient`, `sender`, `data`, `transport`. Không ghi phản hồi SMTP, email người nhận, mật khẩu hay token vào log.
- Giữ kết quả SMTP đã chấp nhận thư nếu bước đóng kết nối sau đó gặp lỗi; thêm `Date` và `Message-ID` vào hai mẫu email.
- Giữ token có thời hạn, lưu hash, dùng một lần; khi gửi thất bại chỉ thu hồi token mới. Gửi lại/quên mật khẩu vẫn trả phản hồi đồng nhất cho các trạng thái tài khoản.
- Thông báo đăng ký/kiểm tra email phân biệt SMTP chấp nhận với thư thực sự vào hộp thư; bổ sung CLI kiểm tra cấu hình runtime mà không gửi email.

Gửi lại và quên mật khẩu hiện dùng FastAPI `BackgroundTasks` sau phản hồi `202`, chưa có hàng đợi bền vững. Nếu process dừng trước khi xử lý, yêu cầu có thể chưa được gửi; người dùng cần gửi lại sau cooldown. Lỗi gửi được ghi bằng mã an toàn trong log; phản hồi công khai không tiết lộ trạng thái tài khoản hay hứa thư đã đến hộp thư.

`EMAIL_PROVIDER` hiện dùng cho chức năng quét C3 và phải giữ nguyên `c3`. Không thêm `EMAIL_PROVIDER=smtp`.

## Cấu hình Gmail SMTP còn thiếu

Chủ tài khoản cần chọn địa chỉ gửi và tự cấu hình App Password trên tài khoản Google đó. App Password yêu cầu bật xác minh hai bước; một số tài khoản tổ chức, Advanced Protection hoặc cách thiết lập bảo mật có thể không cung cấp tùy chọn này. Xem [hướng dẫn App Password chính thức của Google](https://support.google.com/mail/answer/185833).

Backend hiện dùng SMTP username/password. Với Gmail, điền **App Password**, không dùng mật khẩu đăng nhập Google thông thường hoặc OAuth Client Secret. Không cần bật Google Cloud Billing cho cách cấu hình này. Nếu tài khoản không có App Password, cần chọn SMTP provider khác hoặc xác nhận phương thức tích hợp khác trước khi tiếp tục.

Trong thư mục dự án, bổ sung hoặc cập nhật **chỉ các khóa sau trong root `.env`**, giữ toàn bộ biến hiện có. Các trường trống bên dưới phải được chủ tài khoản điền riêng trên máy:

```dotenv
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=
VERIFICATION_WEB_ORIGIN=http://127.0.0.1:18000
```

Điền `SMTP_USERNAME` bằng địa chỉ Gmail người gửi; `SMTP_PASSWORD` bằng App Password; `SMTP_FROM` bằng cùng địa chỉ đã được phép gửi, có thể dùng dạng `PhishDetect AI <địa_chỉ_người_gửi>`. Cổng TLS/STARTTLS `587` được nêu trong [cấu hình SMTP chính thức của Google](https://support.google.com/mail/answer/7104828). Không cần bật POP để ứng dụng gửi email qua SMTP.

Không gửi App Password qua chat, terminal output hoặc báo cáo. Chưa chỉnh `.env` thật và chưa gửi thư ra Gmail khi chưa có credentials hợp lệ.

Sau khi điền cấu hình, chạy từ thư mục dự án để chỉ tạo lại service app với biến mới:

```powershell
docker compose -p phishdetect -f compose.yaml up -d --no-deps --force-recreate app
docker exec phishdetect-app-1 python -B -m app.services.email_diagnostics
```

Lệnh diagnostic chỉ in trạng thái cấu hình và mã lỗi an toàn; không gửi thư và không in giá trị credentials. `configuration=valid` chỉ xác nhận cấu hình hợp lệ về hình thức, chưa xác nhận SMTP đăng nhập được hay Gmail đã nhận thư. Sửa `.env` rồi chỉ `restart` container sẽ không nạp lại các biến Compose mới; cần `recreate` như trên.

## Kết quả kiểm thử

Kiểm thử hoàn tất trên bản đã cập nhật tại local `18000`, ngày 05/11/2026.

| Hạng mục | Trạng thái | Bằng chứng/phạm vi |
| --- | --- | --- |
| Unit tests SMTP, diagnostics và authentication | PASS | 55 tests: SMTP, hai luồng email, Google OIDC, admin bootstrap, auth edges; mock/SQLite trong bộ nhớ, không gửi thư ra ngoài. |
| Đăng ký → Mailpit → xác minh → đăng nhập | PASS — Mailpit | API thật qua published port 18000 và trình duyệt thật: tài khoản pending, chặn đăng nhập trước xác minh, mở liên kết rồi xác minh và đăng nhập. |
| Gửi lại email xác minh | PASS — Mailpit | Thư mới vào Mailpit; kiểm tra cooldown/Retry-After và phản hồi 202 giống nhau cho email có/không tồn tại. |
| Quên mật khẩu → Mailpit → đổi mật khẩu → đăng nhập mới | PASS — Mailpit | API và trình duyệt thật; chỉ đổi mật khẩu fixture mới. Mật khẩu cũ, access token và refresh token cũ bị từ chối. ID/role được giữ nguyên. |
| Token đã dùng/hết hạn | PASS | API thật từ chối cả hai loại token hết hạn hoặc đã dùng. Chỉ chỉnh expires_at của token thuộc fixture mới để kiểm tra hết hạn; không chỉnh dữ liệu người dùng cũ. |
| Build frontend và Docker app | PASS | Build thành công; chỉ recreate service `app`, không restart C3/PostgreSQL/Redis/Mailpit. |
| Frontend xử lý lỗi/cooldown/password validation | PASS | 6 Playwright tests trên 18000; API auth được mock, không thay thế E2E SMTP thật. |
| Frontend E2E với SMTP/Mailpit thật | PASS — Mailpit | 1 Playwright test: đăng ký → mở thư → xác minh → đăng nhập → đăng xuất → quên mật khẩu → mở thư → đổi mật khẩu → đăng nhập mới. Không lưu trace/screenshot/video. |
| SMTP server Mailpit tiếp nhận | PASS — SMTP server tiếp nhận | Đăng ký trả trạng thái SMTP accepted; kiểm chứng bằng nội dung thư tương ứng trong Mailpit, không chỉ HTTP 200/202. |
| Google OAuth status/start | PASS | Runtime vẫn enabled; start trả authorization URL đúng Google, callback 18000, PKCE S256 và cookie HttpOnly. Không thực hiện callback Google thật. |
| Đăng nhập Google thật qua callback | CHƯA KIỂM THỬ | Cần người dùng tương tác với Google; status/start không thay thế kiểm thử này. |
| Quyền admin/dữ liệu PostgreSQL không đổi | PASS | Fingerprint từng bản ghi cũ của users, auth_sessions, auth_identities và scan_history giữ nguyên trước/sau integration. Không reset mật khẩu hoặc sửa tài khoản admin. |
| Đăng nhập bằng tài khoản admin thật | CHƯA KIỂM THỬ | Không sử dụng hoặc thay đổi credentials admin. |
| SMTP bên ngoài chấp nhận email | CHƯA KIỂM THỬ | Chưa có credentials SMTP thật. |
| Nhà cung cấp chuyển phát email | CHƯA KIỂM THỬ | Cần bằng chứng từ nhà cung cấp nếu có. |
| Gmail thực sự nhận email | CHƯA KIỂM THỬ | Chỉ xác nhận PASS khi người nhận thấy thư trong Gmail. |
| Chạy quét URL/email mới | CHƯA KIỂM THỬ | Không gọi C3 để tạo lượt quét mới; API quét/C3 không được sửa. OpenAPI và lịch sử quét vẫn hiện diện. |

Ngay sau recreate, đối chiếu fingerprint cho thấy toàn bộ 16 tài khoản, 68 phiên đăng nhập, 303 bản ghi lịch sử quét và 1 admin đều giữ nguyên. Toàn bộ biến môi trường runtime cũng giữ nguyên, gồm cấu hình OAuth/database. Các tài khoản test được tạo sau bước đối chiếu này; không xóa fixture hoặc thư test.

Hai tài khoản fixture mới được tạo bởi kiểm thử API và trình duyệt. Không xóa dữ liệu PostgreSQL hoặc thư Mailpit. App, Mailpit, Redis, PostgreSQL và C3 đều healthy sau kiểm thử; chỉ app được recreate.

HTTP `201`/`202` hoặc `delivery_status=sent` không chứng minh Gmail đã nhận email. Trong API hiện có, `sent` chỉ biểu thị SMTP đã chấp nhận thư. Luôn ghi riêng **PASS — Mailpit**, **PASS — SMTP server tiếp nhận**, và **PASS — Gmail thực sự nhận**, theo bằng chứng tương ứng.

## File sửa trong công việc này

- `phishdetect-backend/app/core/email.py`
- `phishdetect-backend/app/services/email_verification.py`
- `phishdetect-backend/app/services/password_reset.py`
- `phishdetect-backend/app/services/email_diagnostics.py`
- `phishdetect-backend/tests/test_email_transport.py`
- `phishdetect-backend/tests/test_password_reset.py`
- `phishdetect-backend/tests/integration_auth_email_18000.py`
- `phishdetect-frontend/src/pages/VerificationPendingPage.tsx`
- `phishdetect-frontend/src/pages/ResetPasswordPage.tsx`
- `phishdetect-frontend/tests/auth-email-18000.local.spec.ts`
- `phishdetect-frontend/tests/auth-email-real-18000.local.spec.ts`
- `phishdetect-frontend/tests/password-reset.local.spec.ts`
- `.env.local.example`
- `AUTH_EMAIL_DELIVERY_18000.md`

Danh sách này chỉ thuộc công việc email hiện tại; dự án có thể đã có thay đổi chưa commit từ trước.

Lệnh kiểm chứng đã chạy:

```powershell
docker exec phishdetect-app-1 python -B -m unittest tests.test_email_transport tests.test_email_verification tests.test_password_reset tests.test_google_oauth tests.test_admin_bootstrap tests.test_auth_edges
docker exec phishdetect-app-1 python -B tests/integration_auth_email_18000.py
# Từ phishdetect-frontend, các test giao diện chỉ trỏ local 18000:
node node_modules/@playwright/test/cli.js test tests/auth-email-18000.local.spec.ts tests/password-reset.local.spec.ts --reporter=line
# Chỉ chạy bài thật bên dưới khi đã kiểm tra runtime đang dùng Mailpit.
$env:AUTH_MAILPIT_18000_CONFIRMED = '1'
node node_modules/@playwright/test/cli.js test tests/auth-email-real-18000.local.spec.ts --reporter=line
```

Bài integration backend tự từ chối khi SMTP không còn là Mailpit. Bài browser thật yêu cầu cờ xác nhận thủ công cấu hình Mailpit; không dùng nó sau khi đã chuyển sang SMTP Internet. Hai bài tạo fixture và gửi thư test, không phải lệnh diagnostic chỉ đọc.

## Việc chủ tài khoản cần thực hiện

1. Chọn địa chỉ gửi và tạo App Password nếu tài khoản Google hỗ trợ, hoặc chọn SMTP provider khác.
2. Tự điền các biến SMTP trong root `.env`, giữ nguyên OAuth và các biến khác; chạy lại riêng service app và diagnostic.
3. Đăng ký một tài khoản thử mới bằng Gmail tại `http://127.0.0.1:18000`; xác nhận thư thật đã đến và mở liên kết xác minh.
4. Thử quên mật khẩu trên chính tài khoản thử đó, mở email thật, đặt mật khẩu mới rồi đăng nhập.
5. Xác nhận kết quả nhận thư và thực hiện đăng nhập Google/admin thủ công nếu cần kiểm thử đầy đủ.

Không commit/push, deploy production, xóa/reset PostgreSQL hoặc Docker volumes; không thay C3, Chrome Extension, Dashboard, API quét hoặc lịch sử quét trong phạm vi công việc này.

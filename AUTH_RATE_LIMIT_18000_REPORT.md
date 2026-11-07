# PhishDetect AI — điều tra và sửa đăng ký HTTP 429, local 18000

Ngày kiểm tra: 05/11/2026. Chỉ cập nhật app tại `http://127.0.0.1:18000`; không dùng môi trường 18010.

## Nguyên nhân và bằng chứng trước sửa

Thông báo frontend “Bạn đã gửi nhiều yêu cầu…” thực sự tương ứng HTTP **429**. Log FastAPI có các lần đăng ký trả **409**, sau đó nhiều lần **429**. Frontend chỉ dùng thông báo này cho Axios response có `status === 429`, không chuyển lỗi 409/422/5xx hoặc mất kết nối thành 429.

Ở lần điều tra đầu, Redis có một bộ đếm email verification đạt **6**, vượt hạn mức **5/giờ**, TTL còn **1289 giây** (21 phút 29 giây). Sau khi tiếp tục công việc, bộ đếm này đã tự hết hạn. Không xóa key hoặc reset Redis để bỏ chặn. Không dùng email/tài khoản thật để tái hiện.

Lỗi logic được tái hiện bằng fixture mới:

| Bước | HTTP trước sửa | Retry-After |
| --- | --- | --- |
| Đăng ký fixture A hợp lệ | 201 | Không có |
| Email fixture B mới nhưng tên người dùng trùng A | 409 | Không có |
| Sửa tên người dùng của B, gửi lại ngay | 429 | 60 giây |
| Quên mật khẩu cho B | 202 | Namespace riêng, không bị cooldown verification chặn |

Nguyên nhân: đăng ký đặt cooldown và tăng bộ đếm email **trước** khi kiểm tra email/tên người dùng trùng. Vì vậy phản hồi 409 vẫn tiêu tốn hạn mức dù không tạo tài khoản/gửi thư. Khi hạn mức giờ đã đầy, code cũ còn đặt cooldown mới trước khi từ chối, khiến lần tiếp theo có thể chỉ báo 60 giây thay vì thời gian còn lại của hạn mức giờ.

Frontend đăng ký còn bỏ qua `Retry-After`, bật lại nút ngay và không cho biết số giây cần chờ. Helper cũ tự giả định 60 giây nếu thiếu header; chỉ đọc dạng số, không xử lý HTTP-date hoặc giá trị không hữu hạn.

## Chính sách giữ nguyên

| Chức năng | Giới hạn theo IP | Giới hạn theo email |
| --- | --- | --- |
| Đăng ký | 20 yêu cầu/phút/IP, action `register` | Verification: cooldown 60 giây, tối đa 5 yêu cầu gửi được tiếp nhận/giờ/địa chỉ |
| Gửi lại xác minh | 20 yêu cầu/phút/IP, action `resend` | Dùng chung cooldown/hạn mức email verification với đăng ký |
| Quên mật khẩu | 20 yêu cầu/phút/IP, action `forgot_password` | Namespace password_reset riêng: cooldown 60 giây, tối đa 5 yêu cầu gửi được tiếp nhận/giờ/địa chỉ |

Các IP counter tách theo action. Đăng ký và gửi lại chỉ dùng chung hạn mức **email** có chủ đích để chống gửi thư dồn dập. Quên mật khẩu không dùng chung bộ đếm với verification. Google OAuth và cache/quota quét nằm ngoài các namespace này.

Key dùng HMAC của IP/email, không lưu email trực tiếp. Các nhóm chính: `auth:verification:v1:register:ip:*`, `auth:verification:v1:resend:ip:*`, `auth:verification:v1:cooldown:*`, `auth:verification:v1:email:*`, và các key tương ứng dưới `auth:password_reset:v1:*`. `TRUST_PROXY_HEADERS=false` được giữ nguyên; không bật tin cậy X-Forwarded-For từ client để né giới hạn. Các tab/trình duyệt dùng cùng IP local vẫn chịu giới hạn IP chung cho cùng action.

## Phần đã sửa

- Đăng ký kiểm tra trước các giới hạn nhưng chưa giữ lượt email; chỉ giữ lượt sau khi kiểm tra trùng và flush bản ghi mới thành công. Các lỗi 409, kể cả xung đột uniqueness đồng thời, không tiêu tốn lượt email. Lượt request theo IP vẫn được tính.
- Lua kiểm tra cooldown, hạn mức giờ và thời gian chờ theo IP trước khi giữ lượt email. Yêu cầu bị chặn không tăng bộ đếm email, không tạo/gia hạn cooldown. `Retry-After` trả thời gian chờ dài nhất đang áp dụng.
- Các cửa sổ hết hạn cố định từ lúc bắt đầu; retry không kéo dài cửa sổ. Trường hợp key auth bị thiếu TTL được gắn lại TTL tương ứng khi truy cập, giữ nguyên giá trị counter. Không phát hiện key auth thiếu TTL trong kiểm tra runtime; đây là lỗi phòng ngừa đã được kiểm thử bằng key probe riêng.
- Redis lỗi vẫn fail closed với HTTP 503, không bỏ qua chống spam. Không thay mức 20/phút, 5/giờ hoặc cooldown 60 giây.
- Frontend đọc Retry-After dạng số hoặc HTTP-date, dùng Date của server nếu có để tránh lệch đồng hồ. Không tạo thời gian chờ giả khi thiếu/sai header.
- Trang đăng ký hiển thị số giây chờ, khóa nút và chặn submit trong cooldown, cho phép người dùng gửi lại sau khi hết hạn. Gửi lại/quên mật khẩu cũng dùng thông báo số giây thực từ helper chung.

## Kết quả kiểm thử

| Kiểm tra | Kết quả |
| --- | --- |
| Build frontend trong Docker/app image | PASS |
| Unit tests auth/rate limit/email/OAuth/admin | **63 PASS**; Redis/DB mock và SQLite bộ nhớ, không gửi email ra ngoài |
| Playwright với API mock, chỉ 18000 | **13 PASS**; gồm 409/422/500/503 không hiển thị lỗi 429, countdown, HTTP-date, Retry-After 1200 giây |
| Network thật trong trình duyệt | **PASS**: trùng tên 409 → sửa tên đăng ký 201 ngay → gửi quá sớm 429, header Retry-After **60 giây**, nút countdown bị khóa |
| Trình duyệt thật xác minh và reset | **PASS — Mailpit**: đăng ký, mở liên kết xác minh, đăng nhập, quên mật khẩu, mở liên kết reset, lưu mật khẩu mới, đăng nhập lại |
| Lua Redis thật | **PASS**: chọn hạn chờ 120 giây khi cooldown 15 giây và IP wait 42 giây; retry không tăng counter/gia hạn cooldown |
| Đồng thời | **PASS**: 12 yêu cầu giữ lượt cùng email probe, chỉ 1 được chấp nhận, 11 bị 429, counter email bằng 1 |
| TTL bị thiếu | **PASS** trên key probe riêng: tự gắn lại TTL, giữ nguyên counter; không DELETE/FLUSH Redis |
| API đăng ký sửa tên sau 409 | **PASS**: 201 → 409 → 201, email fixture B không có key email/cooldown sau phản hồi 409 |
| Verification và recovery độc lập | **PASS**: register/resend trả 429 theo verification, forgot vẫn trả 202; gửi forgot tiếp mới bị cooldown riêng trả 429 |
| Email xác minh và reset thực tế | **PASS — SMTP Mailpit tiếp nhận**, xác nhận bằng nội dung thư trong Mailpit, không chỉ HTTP 201/202 |
| SMTP Internet / Gmail thực nhận | **CHƯA KIỂM THỬ** — chưa có SMTP credentials thật |
| Google OAuth | Unit/status PASS; audit ghi nhận một `google_login` thành công trong lúc làm việc. Không tự thực hiện đăng nhập Google của người dùng |
| Admin/dữ liệu cũ | User/admin và 303 bản ghi lịch sử quét giữ nguyên sau recreate; kiểm thử integration xác nhận từng bản ghi user/session/identity/history có trước test giữ nguyên |
| Quét URL/email mới | CHƯA KIỂM THỬ; không gọi C3 để tạo lượt quét hoặc sửa API quét |

Hai bài Playwright thật đều PASS; tổng cộng **15 kiểm thử trình duyệt PASS**. Trace, screenshot và video tắt cho các bài auth để tránh lưu token/mật khẩu. Các bài thật cần xác nhận runtime đang dùng Mailpit trước khi chạy.

Có hoạt động auth đồng thời trong lúc rebuild: audit ghi nhận logout thành công lúc **09:25:32**, rồi Google Login thành công lúc **09:25:41** ngày 05/11/2026 (giờ Việt Nam). Một session cũ bị thu hồi và một session mới được tạo tương ứng, nên fingerprint toàn bảng session ở hai thời điểm không giống nhau. Đây là hoạt động logout/login có bằng chứng audit; không reset session hàng loạt. Fingerprint bảng users và scan_history giữ nguyên; snapshot riêng ngay trước/sau integration PASS cho toàn bộ bản ghi cũ, kể cả sessions.

Các tài khoản thử và thư test được giữ lại. Key probe dùng namespace auth duy nhất cho bài thử, có TTL để tự hết hạn; không xóa key, tài khoản, PostgreSQL hoặc volume.

## Email runtime hiện tại

Vẫn dùng **Mailpit**, `SMTP_HOST=mailpit`, cổng 1025, `plain`, không SMTP username/password. Liên kết trỏ đúng `http://127.0.0.1:18000`; xem thư tại `http://127.0.0.1:18026`.

Mailpit tiếp nhận/lưu email không chứng minh Gmail nhận thư. Gửi lại/quên mật khẩu trả 202 chỉ xác nhận tiếp nhận yêu cầu; actual mail capture được kiểm chứng riêng. Hướng dẫn SMTP thật ở [AUTH_EMAIL_DELIVERY_18000.md](AUTH_EMAIL_DELIVERY_18000.md). Không đổi `.env`, credentials hoặc cấu hình production trong lần sửa này.

## File sửa trong lần xử lý 429

1. `phishdetect-backend/app/services/auth_rate_limit.py`
2. `phishdetect-backend/app/api/routes/auth.py`
3. `phishdetect-backend/tests/test_auth_rate_limit.py`
4. `phishdetect-backend/tests/integration_auth_rate_limit_18000.py`
5. `phishdetect-backend/tests/test_email_verification.py`
6. `phishdetect-backend/tests/test_password_reset.py`
7. `phishdetect-frontend/src/api/auth-errors.ts`
8. `phishdetect-frontend/src/pages/RegisterPage.tsx`
9. `phishdetect-frontend/tests/auth-rate-limit-18000.local.spec.ts`
10. `phishdetect-frontend/tests/auth-rate-limit-real-18000.local.spec.ts`
11. `AUTH_RATE_LIMIT_18000_REPORT.md`

Chỉ build/recreate service `app` bằng `--no-deps`. Không commit/push/deploy VPS, không restart C3/PostgreSQL/Redis/Mailpit, không sửa admin/Google Login/Extension/chức năng quét. Các thay đổi có sẵn trong workspace được giữ nguyên.

## Cách thử lại

Mở `http://127.0.0.1:18000/register`, dùng email/tên người dùng thử mới. Nếu bị 429, xem số giây và chờ nút được bật lại; thời gian theo server, không phải luôn 60 giây. Nếu email đã tồn tại và trả 409, dùng đăng nhập hoặc gửi lại xác minh thay vì tiếp tục đăng ký cùng email.

Kiểm thử đã chạy:

```powershell
docker exec phishdetect-app-1 python -B -m unittest tests.test_auth_rate_limit tests.test_email_transport tests.test_email_verification tests.test_password_reset tests.test_google_oauth tests.test_admin_bootstrap tests.test_auth_edges
docker exec phishdetect-app-1 python -B tests/integration_auth_rate_limit_18000.py
# Từ phishdetect-frontend:
node node_modules/@playwright/test/cli.js test tests/auth-rate-limit-18000.local.spec.ts tests/auth-email-18000.local.spec.ts tests/password-reset.local.spec.ts --reporter=line
# Chỉ khi đã xác nhận backend dùng Mailpit:
$env:AUTH_MAILPIT_18000_CONFIRMED = '1'
node node_modules/@playwright/test/cli.js test tests/auth-rate-limit-real-18000.local.spec.ts tests/auth-email-real-18000.local.spec.ts --reporter=line
```

# Google Login — môi trường test local riêng

Google OAuth đã được triển khai bằng Authlib. Chủ tài khoản đã xác nhận đăng nhập
Google thật thành công, phù hợp với audit và database test. Bảng kiểm thử ban đầu
bên dưới là mốc lịch sử; trạng thái tiếp quản và khôi phục mới nhất nằm trong
[AUTH_FINAL_AUDIT_LOCAL.md](AUTH_FINAL_AUDIT_LOCAL.md).
Không tạo hoặc lưu credentials giả vào cấu hình ứng dụng. Provider Google trong
integration test vẫn là mock và không thay thế kiểm thử Google thật.

## Môi trường

**Phân biệt tài khoản:** database test18010 độc lập với database chính18000;
admin ở18000 không tự xuất hiện trong test. Runner không tạo admin. Google-only
không có mật khẩu PhishDetect, phải dùng nút Google. Muốn thử email/password,
đăng ký tài khoản test riêng và xác minh qua Mailpit.

Audit04/11 xác nhận image18000 đã chứa code auth mới nhưng database chính chưa
có schema auth mới; OAuth/SMTP18000 cũng chưa cấu hình. Không chạy migration,
sao chép credentials hoặc resetadmin để tự xử lý ngoài phạm vi test đã duyệt.
Xem nguyên nhân và kế hoạch riêng trong `AUTH_FINAL_AUDIT_LOCAL.md`.

- Website + API test: http://127.0.0.1:18010
- Mailpit: http://127.0.0.1:18025
- PostgreSQL: `127.0.0.1:15432/phishdetect_auth_test`
- Redis: `127.0.0.1:16379/0`; OAuth chỉ dùng `auth:google:v1:*`.
- Không dùng stack 18000, database chính, C3 hoặc VPS để chạy các lệnh bên dưới.
- Không cần restart Docker/Mailpit. Runner test không seed admin, không scheduler,
  không gọi C3 và kiểm tra chính xác DSN, Redis, SMTP, callback trước khi chạy.

## Kiến trúc

1. Browser POST `/api/auth/google/start` từ origin test đã cấu hình.
2. Backend tạo state, nonce, PKCE verifier và browser cookie HttpOnly/SameSite=Lax.
   Giao dịch lưu Redis có TTL 10 phút. Verifier không gửi lên URL; chỉ gửi S256 challenge.
3. Google callback được backend đối chiếu state/browser bằng thao tác Redis nguyên tử,
   tiêu thụ một lần. Backend dùng Authlib đổi code, gửi verifier và Client Secret qua HTTPS.
4. Dùng joserfc/Authlib xác minh RS256, issuer, audience/azp, exp/iat, nonce,
   email_verified và định dạng email. Chỉ truy cập token/JWKS endpoint Google cố định.
5. Nhận diện bằng `(google, sub)`, không tự liên kết theo email. Tạo user+identity trong
   một transaction; unique constraints và retry có rollback chống account trùng/mồ côi.
6. Callback đặt cookie hoàn tất ngẫu nhiên, hạn 60 giây, gắn với browser. Redirect về
   `/auth/google/complete` không chứa token. Frontend POST `/api/auth/google/complete`
   để nhận JSON token phiên PhishDetect hiện hành. Cookie hoàn tất chỉ dùng một lần.
7. Access token ở bộ nhớ; refresh token vẫn dùng localStorage và hash trong
   `auth_sessions`, thời hạn 30 ngày như cũ. Không lưu Google access/refresh/ID token.

Cookie chỉ cho HTTP với loopback trong development; production phải HTTPS và Secure.
Mọi POST OAuth kiểm tra Origin; redirect cuối chỉ `/` hoặc `/profile`. Rate limit
20 yêu cầu/phút/IP/action, Redis lỗi thì từ chối an toàn. Access log xóa query;
provider exception không đưa code/token/secret vào log. Không bật HTTP debug logs.

Các tab trong cùng trình duyệt dùng chung cookie: lượt bắt đầu mới nhất là lượt
hiện tại. Callback cũ hoặc yêu cầu hoàn tất không hợp lệ không xóa cookie của lượt
mới. JWT hết hạn trong lúc xác nhận mật khẩu để liên kết trả 401, để API client
làm mới phiên theo cơ chế hiện hành, thay vì phát sinh lỗi 500.

## API đã triển khai

| Method | Route | Chức năng |
| --- | --- | --- |
| GET | `/api/auth/google/status` | Cho biết Google Login đã được cấu hình chưa |
| POST | `/api/auth/google/start` | Khởi tạo đăng ký/đăng nhập Google |
| GET | `/api/auth/google/callback` | Nhận code, xác minh OIDC và danh tính |
| POST | `/api/auth/google/complete` | Tiêu thụ cookie một lần để hoàn tất phiên |
| POST | `/api/auth/google/link/start` | Liên kết sau đăng nhập và nhập lại mật khẩu |
| GET | `/api/auth/google/linked` | Trạng thái liên kết của tài khoản hiện tại |

## Tài khoản và liên kết

- User Google mới: role `user`, active khi claim email_verified hợp lệ, password_hash NULL.
- Tài khoản cũ trùng email: phải đăng nhập bằng mật khẩu, mở Hồ sơ và nhập lại mật khẩu
  để liên kết. Tài khoản pending phải xác minh email theo luồng SMTP trước.
- Giao dịch liên kết gắn với user ID và session ID; callback kiểm tra lại phiên còn hiệu
  lực và tài khoản active. Google identity đã thuộc user khác sẽ bị từ chối.
- Có thể chọn Google khác email chính sau khi chứng minh quyền sở hữu cả hai;
  từ chối nếu email Google thuộc user PhishDetect khác. Không đổi email chính,
  password hash, vai trò, email_verified_at hoặc lịch sử tài khoản cũ khi liên kết.
- Mỗi user tối đa một Google identity. Chưa cung cấp hủy liên kết hay đặt mật khẩu
  mới cho Google-only để tránh làm mất phương thức đăng nhập cuối cùng.
- Profile chỉ hiện đổi mật khẩu khi có password; mọi đường đăng nhập đều chặn
  pending/locked/disabled. Tài khoản admin cũ giữ role, không tự cấp admin mới.

## Migration

`20261103_02_google_identity.py` có `down_revision = '20261103_01'`:
- Thêm `auth_identities` và unique provider+subject, user+provider.
- Cho phép `users.password_hash` NULL; không UPDATE hash cũ.
- Thêm `users.email_verified_via`: `google` hoặc `email_link`; dữ liệu cũ giữ NULL.
- Không sửa migration `20261103_01` hoặc bảng token xác minh email.
- Startup không tự tạo bảng OAuth. Migration phải được gọi chủ động.
- Downgrade khóa bảng rồi từ chối nếu có identity, password NULL hoặc nguồn xác minh.
  Không tự rollback database có dữ liệu Google. Rollback ứng dụng cũng cần đánh giá
  tương thích Google-only; không chạy bản auth cũ giả định mọi user có password.

Đã upgrade database test từ 01 lên 02 và so sánh hash toàn bộ dữ liệu cũ trước/sau:
33 user, 9 session, 42 email verification token giữ nguyên. Public scan_history lúc đó
trống. Test migration riêng có fixture history, user admin và session; kiểm tra
upgrade → rollback về 01 → upgrade, so sánh dữ liệu và từ chối rollback khi có identity.
Các schema probe/fixture được giữ trong database test, không xóa/reset volume.

## Google Cloud Console — thao tác của chủ tài khoản

1. Mở https://console.cloud.google.com/, chọn hoặc tạo project.
2. Mở Google Auth Platform / OAuth consent screen; cấu hình Branding: tên
   PhishDetect AI, email hỗ trợ và email liên hệ của bạn.
3. Audience: chọn External nếu dùng Gmail cá nhân. Giữ chế độ Testing và thêm
   tài khoản Google của bạn vào Test users khi giao diện Google yêu cầu.
4. Data Access: chỉ cần `openid`, `email`, `profile`; không xin quyền đọc Gmail/Drive.
5. Clients → Create client → **Web application**.
6. Authorized redirect URIs, nhập chính xác:
   `http://127.0.0.1:18010/api/auth/google/callback`
   Không thêm `/` cuối; không thay `127.0.0.1` bằng `localhost` trong lúc thử.
7. Luồng backend không dùng Google JS SDK nên không bắt buộc JavaScript origin.
   Nếu khai báo, dùng `http://127.0.0.1:18010` (không có path).
8. Lưu Client ID/Secret vào file local bên dưới. Không gửi Secret vào chat,
   không đặt trong biến `VITE_*`, ảnh chụp, repository hoặc database.

Tài liệu chính thức: https://developers.google.com/identity/openid-connect/openid-connect
và https://developers.google.com/identity/branding-guidelines.

## Điền cấu hình và chạy

**Khởi động lại môi trường đã có (Windows):** Docker auth-test chỉ chứa PostgreSQL,
Redis và Mailpit. Website/API 18010 là ứng dụng Python riêng, không tự chạy khi mở
Docker. Sau khi các container test đã healthy, từ thư mục project chạy:

```powershell
.\phishdetect-backend\start-auth-test.ps1
```

Lệnh kiểm tra đúng Compose project/file, chạy ứng dụng nền với cửa sổ ẩn và giữ
nguyên app nếu cổng 18010 đã được auth runner sử dụng. Log nằm trong
`.tmp/auth-test-runtime/`, bị Git bỏ qua; không chia sẻ log thô. Không restart
container, chạy migration, đọc credentials ra màn hình hay tạo lại volume.
Đây không phải dịch vụ tự khởi động cùng Windows: sau khi khởi động lại máy vẫn
cần chạy lệnh trên. Nếu môi trường đã hoạt động, không chạy thêm lệnh `serve`
trong một terminal khác.

Từ thư mục project gốc, virtualenv test riêng đã có tại `.tmp/auth-google-venv`.
Trên máy mới: tạo bằng `python -m venv .tmp/auth-google-venv`, sau đó cài
`requirements.txt` bằng Python trong virtualenv (không dùng môi trường C3).

Tạo file `phishdetect-backend/.env.google-test` bằng cách sao chép file mẫu
`.env.google-test.example` nếu file thật chưa tồn tại. File thật đã được `.gitignore`
bỏ qua. Chỉ chứa bốn khóa sau:

```dotenv
GOOGLE_OAUTH_ENABLED=true
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_REDIRECT_URI=http://127.0.0.1:18010/api/auth/google/callback
```

Điền hai giá trị từ Google Cloud. File này chỉ dành cho runner test; `.env` hiện có
không bị ghi đè. Không sửa DSN. Runner từ chối callback khác địa chỉ test được duyệt.

Database test hiện đã migration xong. Không cần chạy migration lần nữa để thêm credentials.
Dừng **riêng terminal auth_test_local.py serve cổng 18010** bằng Ctrl+C, rồi chạy:

```powershell
cd C:\Users\dotha\OneDrive\Desktop\phishdetect\phishdetect-backend
..\.tmp\auth-google-venv\Scripts\python.exe -B auth_test_local.py serve
```

Nếu dựng test từ đầu, sau khi được phép khởi tạo dịch vụ test:

```powershell
# Từ thư mục project gốc; KHÔNG dùng Compose stack chính.
docker compose -f compose.auth-test.yaml up -d
cd phishdetect-frontend
npm run build
cd ../phishdetect-backend
..\.tmp\auth-google-venv\Scripts\python.exe -B auth_test_local.py setup
..\.tmp\auth-google-venv\Scripts\python.exe -B auth_test_local.py serve
```

## Kiểm thử và phân biệt bằng chứng

```powershell
# Trong phishdetect-backend, chỉ runner test cố định mới được dùng integration:
..\.tmp\auth-google-venv\Scripts\python.exe -B -m unittest discover -s tests -p test_google_oauth.py -v
..\.tmp\auth-google-venv\Scripts\python.exe -B auth_test_local.py test-google
..\.tmp\auth-google-venv\Scripts\python.exe -B auth_test_local.py test
# Trong phishdetect-frontend:
$env:UI_BASE_URL='http://127.0.0.1:18010'
npx playwright test tests/google-auth.local.spec.ts tests/email-verification.local.spec.ts tests/session-tabs.spec.ts --output=test-results/auth-google-run
```

Các integration test chỉ tạo fixtures riêng, không xóa dữ liệu. Google provider được
mock; unit test kiểm tra chữ ký thật bằng khóa RSA sinh riêng cho test. Không có
khóa test trong cấu hình server. Chrome test Google đánh dấu mock ngay trong tên.
Test “unconfigured” áp dụng khi chưa bật credentials; bỏ riêng case này sau khi bật
Google thật. Email Chrome test gửi SMTP thật vào Mailpit, không gửi ra Internet.

Sau cấu hình thật, bạn kiểm tra:
1. `/register` → Đăng ký với Google bằng tài khoản chưa có trong PhishDetect.
2. Đăng xuất → `/login` → Tiếp tục với Google; phải về đúng user cũ.
3. Với email trùng tài khoản email/mật khẩu, phải được hướng dẫn liên kết.
4. Đăng nhập mật khẩu → `/profile` → nhập lại mật khẩu → chọn Google → Đã liên kết.
5. Hủy trên Google phải hiện thông báo hủy; không tạo user/session mới.
6. Giữ tab Network nếu cần kiểm tra nhưng không chia sẻ HAR/token/Secret.

Chỉ đánh dấu Google thật PASS sau khi hoàn tất các bước này với credentials hợp lệ.
Không đưa phần này lên VPS/database chính khi chưa được chủ dự án duyệt riêng.

## Kết quả kiểm thử ngày 03/11/2026

| Kiểm tra | Kết quả | Phạm vi |
| --- | --- | --- |
| Backend unit/regression | 101 PASS | Cấm kết nối mạng và ghi file; gồm 13 test Google, nhiều trường hợp claims bằng subtest |
| Google integration | 18 PASS | PostgreSQL/Redis test thật; provider Google mock |
| Email Verification integration | 13 PASS | SMTP/Mailpit/PostgreSQL/Redis test thật |
| Browser | 17 PASS | 6 email (có luồng Mailpit thật), 7 Google UI/mock hoặc chưa cấu hình, 4 session-tabs |
| Frontend build | PASS | TypeScript + Vite |
| Google Login với Google thật | CHƯA KIỂM THỬ | Chờ Client ID/Secret của chủ dự án |

Các test backend tạo asset nghiên cứu không nằm trong bộ read-only; không chạy
C3/model, không kiểm thử quét trong giai đoạn này. Lượt E2E đầu phát hiện `.js`
bị Windows trả MIME `text/plain`; đã sửa riêng runner test và lượt chạy cuối đạt.
Authlib 1.9.2 có cảnh báo deprecation với HTTPX 0.27.2 hiện có; kiểm thử tương thích
đạt. Chưa thay HTTPX của toàn backend trong giai đoạn xác thực này.

Khi tiếp tục phiên làm việc, ba container test từng ở trạng thái `Exited (255)`,
làm lượt integration thất bại do mất kết nối. Sau khi chủ dự án phê duyệt, đã
đối chiếu project, container ID, volume và cổng; dùng `docker compose -p phishdetect-auth-test -f compose.auth-test.yaml start postgres redis mailpit`.
Cả ba đã healthy, ID container và volume giữ nguyên, không recreate/reset.
Migration vẫn là `20261103_02`. Đã chạy lại thành công 18 Google integration và
13 Email Verification integration trên bản source cuối.

## File tạo/sửa trong giai đoạn 3

Tạo mới:
```text
AUTH_GOOGLE_LOCAL.md
phishdetect-backend/.env.google-test.example
phishdetect-backend/alembic/versions/20261103_02_google_identity.py
phishdetect-backend/app/api/routes/google_auth.py
phishdetect-backend/app/models/auth_identity.py
phishdetect-backend/app/services/auth_session.py
phishdetect-backend/app/services/google_accounts.py
phishdetect-backend/app/services/google_oauth.py
phishdetect-backend/tests/test_google_oauth.py
phishdetect-backend/tests/integration_google_auth.py
phishdetect-frontend/src/components/GoogleAuth.tsx
phishdetect-frontend/src/pages/GoogleCompletePage.tsx
phishdetect-frontend/tests/google-auth.local.spec.ts
```

Sửa, giữ nguyên phần thay đổi giai đoạn 2 đang có:
```text
AUTH_EMAIL_LOCAL.md
phishdetect-backend/.env.example
phishdetect-backend/app/api/routes/auth.py
phishdetect-backend/app/core/config.py
phishdetect-backend/app/core/database.py
phishdetect-backend/app/core/security.py
phishdetect-backend/app/main.py
phishdetect-backend/app/models/user.py
phishdetect-backend/app/schemas/auth.py
phishdetect-backend/app/services/email_verification.py
phishdetect-backend/auth_test_local.py
phishdetect-backend/requirements.txt
phishdetect-backend/tests/integration_email_verification.py
phishdetect-frontend/src/App.tsx
phishdetect-frontend/src/api/client.ts
phishdetect-frontend/src/api/index.ts
phishdetect-frontend/src/context/AuthContext.tsx
phishdetect-frontend/src/pages/LoginPage.tsx
phishdetect-frontend/src/pages/RegisterPage.tsx
phishdetect-frontend/src/pages/ProfilePage.tsx
phishdetect-frontend/src/types.ts
phishdetect-frontend/src/auth.css
```

Virtualenv `.tmp/auth-google-venv`, build `dist` và ảnh/test-results là artifact local
được Git bỏ qua. Chưa stage, commit, push hoặc deploy. Các thay đổi có sẵn khác
trong Git status (ví dụ AppLayout, README, các file email giai đoạn 2) được giữ lại.

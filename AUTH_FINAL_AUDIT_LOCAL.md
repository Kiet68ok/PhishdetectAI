# PhishDetect AI — Full Auth Audit & Local Fix

**Cập nhật 04/11/2026, lượt audit theo yêu cầu FULL AUTH AUDIT; checkpoint dữ liệu 14:52 giờ Việt Nam.** Môi trường test 18010 hoạt động: mật khẩu, Mailpit, session và admin fixture đã kiểm thử. **Google Login thật sau restart PASS:** backend có callback/complete thành công và chủ tài khoản đã xác nhận trở về Dashboard. **Chưa hoàn tất toàn bộ tiêu chí:** 18000 lệch schema chưa được phép sửa; ca liên kết Google thật đang chờ thao tác của chủ tài khoản. Không dùng mock, trang Google hay container healthy thay bằng chứng callback.

## A. Hiện trạng được kiểm tra trực tiếp

| Thành phần | Bằng chứng hiện tại |
| --- | --- |
| Git | Branch `fix/kiet-gmail-scan-consistency-20261101`, HEAD `1cdcaa1`. Giữ toàn bộ thay đổi có sẵn. Sao lưu 59 file thay đổi trước sửa vào `.tmp/full-auth-audit-20261104/source-before.zip`, kèm SHA-256; loại credentials/C3/Extension |
| 18000 | `phishdetect-app-1`, ID `bcf3809c8131`, image `phishdetect:local`, image ID `e365f998f16f…`; StartedAt `2026-11-03T22:16:14.382303777Z`; không bind source workspace |
| Phiên bản backend 18000 | SHA-256 sáu file `main.py`, `core/config.py`, `core/database.py`, `models/user.py`, `api/routes/auth.py`, `api/routes/google_auth.py` khớp workspace tại đầu audit. Code OAuth đã có trong image, không phải chỉ thiếu frontend mới |
| OAuth 18000 | GET status 200, `enabled=false`. Enabled/Client ID/Secret/Redirect URI đều chưa cấu hình; SMTP_HOST cũng chưa cấu hình. Chrome thực tế thấy nút Google bị tắt và thông báo chưa cấu hình, API gọi đúng origin 18000 |
| Database chính | PostgreSQL `phishdetect-postgres-1`, database `phishdetect`, volume `phishdetect_phishdetect_demo_data`. Không có Alembic revision, `auth_identities`, `email_verification_tokens` hoặc `users.email_verified_via` |
| Admin chính | Có 1 admin active, đã có timestamp xác minh, hash đúng cấu trúc bcrypt. Không kiểm tra hay thay mật khẩu thật. ADMIN_EMAIL/PASSWORD mặc định trong source và settings container đều trống; bỏ default không xóa hash tài khoản đã tồn tại |
| 18010 | Python Windows `auth_test_local.py serve` phục vụ FastAPI và frontend dist. **Không có container app/frontend/backend riêng trong compose.auth-test.yaml** |
| OAuth 18010 | GET status 200, enabled=true; Google button bật; POST start 200, chuyển tới accounts.google.com và hiện form “Sign in to continue to PhishDetect AI”; callback/PKCE S256/state/nonce đúng |
| Database test | `phishdetect_auth_test` trên 15432, revision `20261103_02`; đủ schema xác minh và Google; giữ index username UNIQUE trong public schema |
| Admin test | Email của admin chính không có user tương ứng trong test. 21 admin có sẵn đều là fixture @example.com: 15 active, 6 disabled. Không thêm admin. Đăng nhập một fixture active có sẵn qua HTTP 18010 thành công, GET admin/stats 200 |
| Google-only thật | Có 3 tài khoản Google thật phân biệt theo provider subject dạng số; đều active, role=user, password_hash=NULL. Audit tăng từ 10 lên 11 google_login và google_identity_verified trên cùng 3 user; sự kiện mới `2026-11-04 07:50:46 UTC` sau restart, tương ứng callback và complete trong log ứng dụng |

Frontend và backend ở mỗi cổng dùng cùng origin. Chrome mới xác nhận không có việc frontend 18010 gọi nhầm 18000. HTML 18000 trước/sau vẫn SHA-256 `cb5ccea90686e3fe248bd9d1764e9b911af2c328898ecd9c159f5ab77ddf975f`; bản build sửa lỗi local phục vụ 18010 có SHA-256 `cc6b7a2a8d6a181e3258e6a7a527fc4c3f49b09cc807b6fe50ca91966b0fd8c0`. Không triển khai build mới vào 18000.

## B. Nguyên nhân từng vấn đề

| Mức / vấn đề | Bằng chứng, nguyên nhân | Xử lý và trạng thái |
| --- | --- | --- |
| **P1 — login 18000 không tương thích database** | `app/models/user.py:24` yêu cầu `email_verified_via`; `_get_user_by_email`, `app/api/routes/auth.py:51`, SELECT toàn bộ User trước kiểm tra mật khẩu. Chính engine trong container 18000 chạy `SELECT User LIMIT 0` trong transaction READ ONLY phát sinh ProgrammingError: thiếu cột đó. DB chỉ có schema cũ | Đây là lỗi triển khai code/schema, không đủ căn cứ đổ cho mật khẩu. Cần duyệt backup/restore rehearsal và migration đồng bộ trước khi áp dụng auth mới lên 18000. **BLOCKED theo giới hạn không thay stack/database chính** |
| **P1 — health xanh dù schema auth thiếu** | `app/main.py:135` chỉ SELECT 1 và Redis ping. Không kiểm tra cột/bảng auth. Docker healthcheck chỉ gọi endpoint này | Healthy chỉ chứng minh kết nối, không chứng minh login. Đề xuất thêm kiểm tra schema/readiness trong quy trình triển khai; không thay healthcheck/container 18000 trong lượt này |
| **Google 18000 bị tắt** | `compose.yaml:60` không truyền biến Google/SMTP; `.dockerignore` loại `.env.*`; runner đọc `.env.google-test` chỉ được dùng cho 18010. Runtime/settings và UI đều khớp | Đúng với phạm vi Google chỉ được cấu hình test; không phải credentials Google bị mất ở 18010. Không sao chép secret/callback 18010 sang 18000 |
| **Admin 18010 thất bại khi dùng admin chính** | Hai database/volume độc lập; đối chiếu email bằng dấu vân tay trong bộ nhớ cho kết quả không tồn tại trong test. Admin fixture active có sẵn login 200, role admin, quyền admin 200 | Không tự đồng bộ user, đặt mật khẩu, tạo admin hoặc đổi role. Dùng tài khoản test đúng môi trường. Nếu người dùng nhập email khác admin chính thì chưa có bằng chứng xác định chính xác tài khoản đó |
| **Google-only đăng nhập mật khẩu thất bại** | `verify_password` trả false nếu hash NULL; Google-only thật đều NULL. Login trả 401 chung, tránh tiết lộ phương thức tài khoản qua endpoint công khai | Hành vi đúng; dùng Google. Profile không yêu cầu mật khẩu hiện tại cho Google-only; không tạo mật khẩu giả |
| **18010 từng ngừng hoạt động / Google từng tắt** | Báo cáo trước có tiến trình Python không chạy; compose test chỉ chạy hạ tầng. Lượt mới restart riêng Python và OAuth vẫn true, file credentials SHA giữ nguyên. Không tái hiện việc restart đúng runner làm mất cấu hình | Chạy đúng `start-auth-test.ps1`; không dùng uvicorn thông thường với .env của môi trường khác. Chưa đủ bằng chứng để quy mọi lỗi lịch sử cho cache hoặc Docker |
| **P2 — thông báo auth khó hiểu** | Browser regression trước sửa thực sự thấy `Invalid email or password`; Login dùng helper lỗi chung có hướng dẫn khởi động FastAPI khi 500 | Sửa helper auth riêng và các nơi dùng: tiếng Việt cho 401/403, lỗi mạng riêng, 5xx trung tính không lộ nội dung backend hoặc hướng dẫn localhost. 7 browser regression PASS; pending/wrong password kiểm tra thêm qua API thật PASS |

**Giới hạn bằng chứng 18000:** không gửi POST login/register/scan vào stack chính. Log container hiện tại chưa có request login để đối chiếu HTTP status của lần người dùng báo lỗi. Lỗi ORM thiếu cột đã tái hiện trực tiếp ở runtime bằng truy vấn chỉ đọc; HTTP 500 là suy luận từ lỗi ProgrammingError chưa được handler hiện tại xử lý, không phải một POST thực tế đã chạy. Không kết luận mật khẩu thật đúng/sai chỉ từ việc hash có dạng bcrypt.

## C. Các file thay đổi trong lượt audit này

| File | Thay đổi |
| --- | --- |
| `phishdetect-frontend/src/api/auth-errors.ts` | Dịch lỗi credentials/pending/locked/disabled/current-password; ưu tiên thông báo 5xx an toàn; 429 không yêu cầu nhìn một countdown không có trên Login |
| `phishdetect-frontend/src/pages/LoginPage.tsx` | Dùng thông báo auth riêng |
| `phishdetect-frontend/src/pages/ProfilePage.tsx` | Dùng thông báo auth cho đổi mật khẩu |
| `phishdetect-frontend/src/components/GoogleAuth.tsx` | Dùng thông báo auth khi khởi tạo Google/liên kết |
| `phishdetect-frontend/tests/auth-errors.local.spec.ts` — mới | 7 ca lỗi credentials/status/backend/network, không truy cập ngoài origin test |
| `phishdetect-frontend/tests/email-verification.local.spec.ts` | E2E thật thêm pending/wrong-password, refresh qua Profile, logout hai tab, refresh đã thu hồi 401, đăng nhập lần hai |
| `phishdetect-backend/tests/integration_google_auth.py` | Thêm ca liên kết thành công cho user thường với Google mock, kiểm tra giữ nguyên user/session và không nâng quyền; không cần tạo admin mới |
| `AUTH_GOOGLE_LOCAL.md` | Làm rõ tài khoản và phạm vi 18000/18010 |
| `AUTH_FINAL_AUDIT_LOCAL.md` | Báo cáo hiện tại và giữ lịch sử bên dưới |

Các script/JSON/ảnh chụp chẩn đoán nằm trong `.tmp/full-auth-audit-20261104/`, bị Git bỏ qua. Frontend dist được build lại local. **Không sửa source backend chạy ứng dụng, Compose, migration, credentials, C3 hoặc Extension trong lượt audit mới này.** Có bổ sung backend test như bảng trên. Những thay đổi backend/auth/migration chưa commit từ trước được giữ nguyên, không phải đều do lượt này tạo ra.

## D. Docker, restart và bảo toàn dữ liệu

| Project | Container/service | Cổng / lưu trữ |
| --- | --- | --- |
| phishdetect | app, postgres, redis, c3, pgweb |18000 → app 8000; pgweb 8082; postgres/redis/C3 nội bộ. PG volume `phishdetect_phishdetect_demo_data` |
| phishdetect-auth-test | postgres, redis, mailpit |Loopback 15432/16379/11025/18025; named volumes `phishdetect-auth-test_auth_test_pg`, `phishdetect-auth-test_auth_test_mail`; Redis có volume/data riêng |
| phishdetect-backend | phishdetect-postgres, phishdetect-redis, phishdetect-dbviewer |5432/6379/8081; PG volume `phishdetect-backend_phishdetect_pg_data`; không phải DB của 18000 hoặc 18010 |
| c3-service | phishdetect-c3 |Loopback 8001; độc lập với service c3 nội bộ của project phishdetect; không thao tác |

Đọc metadata 12 container, port, mount, project, Compose file, image, restart policy. Không thấy trùng port 18000/18010 hoặc dùng chung PG volume giữa các môi trường. App main/C3/pgweb main có unless-stopped; ba container auth-test có restart=no. `docker compose up -d` ở root không khởi động Python 18010. Không có bằng chứng lệnh đó tự sửa OAuth test; nếu chỉ khởi động Docker sau reboot thì ứng dụng Python vẫn cần chạy riêng.

Đã restart **chỉ ứng dụng Python test** sau xác minh PID/parent, executable và Compose ownership. Hai kiểm tra guard đầu tiên dừng trước thao tác vì không khớp biểu thức nhận dạng; sau kiểm tra lại và sửa cách đếm process PowerShell, restart đúng PID 1796/24784 thành công. Không restart/rebuild/recreate container nào. OAuth true trước và sau; credentials không đổi. Metadata container trước/sau giữ nguyên ID/StartedAt/image/mount/port/restart policy.

Đối chiếu MD5 từng hàng, chỉ lưu digest nội bộ, không xuất password hash/token/email:

| Database / bảng | Hàng có trước | Mất | Bị đổi | Hàng mới |
| --- | ---: | ---: | ---: | ---: |
| Chính/users |11|0|0|0|
| Chính/auth_sessions |58|0|0|0|
| Chính/scan_history |294|0|0|0|
| Test/users |185|0|0|25|
| Test/auth_identities |66|0|0|12|
| Test/auth_sessions |110|0|0|19|
| Test/scan_history |6|0|0|1|
| Test/email_verification_tokens |125|0|0|14|

Fixture mới được giữ lại; 19 session mới gồm 18 session kiểm thử và 1 session Google thật vừa hoàn tất. Một history mới do bài test bảo toàn liên kết chèn trực tiếp, không gọi C3/scan thật. Số admin public test giữ nguyên 21. Migration compatibility chạy trong **schema probe mới thuộc database test**, không migrate public/main, không reset hoặc xóa volume. Probe có bảng fixture riêng, không tạo tài khoản admin có thể đăng nhập vào public schema.

## E. Kiểm thử mới chạy trong lượt này

| Kiểm thử | Kết quả / phạm vi |
| --- | --- |
| Backend unit |**108 PASS**, chạy lại với cấu hình test; C3/provider mock nơi thích hợp |
| Google integration |**17 PASS**: 16 ca chạy lại và 1 regression mới; PostgreSQL/Redis thật, Google provider mock; state/nonce/CSRF/replay/concurrency/blocked account/collision/negative link/migration guard; liên kết thành công cho user thường giữ tài khoản và phiên cũ |
| Email integration |**12 PASS**, PostgreSQL/Redis/Mailpit thật; SMTP failure, cooldown, replay, token cũ, pending/locked, migration compatibility |
| Admin public creation tests |Không chạy 3 ca tự tạo admin mới theo giới hạn lần này; thay bằng đăng nhập admin fixture có sẵn qua HTTP thật |
| Frontend build |**PASS**, TypeScript + Vite |
| Auth error UI |**7 PASS**; trước sửa ca 401 đã FAIL vì tiếng Anh; các lỗi backend/network được mock để kiểm tra UI |
| Google UI |**9 PASS**, callback/session/provider mock; không gọi đây là Google thật |
| Email browser |**6 PASS**, gồm 1 E2E Mailpit/API thật mở rộng và 5 ca layout/keyboard/mock |
| Multi-tab regression |**4 PASS**, API mock. Lần đầu trỏ nhầm default 5173 và connection refused; chạy lại đúng `UI_BASE_URL=http://127.0.0.1:18010` PASS. Đây là lỗi lệnh test, không phải lỗi auth của 18010 |
| Email/password/session thật |**PASS**: register 201 → pending 403 → Mailpit → verify 200 → sai mật khẩu 401 → login 200 → refresh 200 → hai tab → logout 204 → refresh cũ 401 → login lần 2. Không mock API trong ca này |
| Admin test thật |**PASS**: login 200/me 200/admin stats 200/logout 204/refresh cũ 401; giữ nguyên admin fixture/role/hash |
| Chrome GET hai môi trường |**PASS**: 18000 Google disabled, 18010 enabled; cả hai gọi đúng origin, không POST 18000 |
| Google start sau restart |**PASS thực tế đến trang Google**, callback URI/PKCE S256/state/nonce đúng; không invalid_client/redirect_uri_mismatch ở bước quan sát |
| Google callback mới sau restart |**PASS thực tế**: callback xuất hiện trong log, complete 200 và audit google_login mới lúc 07:50:46 UTC; chủ tài khoản trả lời “Đã trở về Dashboard thành công”. Ba user Google cũ giữ nguyên, không tạo trùng hoặc cấp admin. Không tự nhập tài khoản/MFA hoặc xác nhận consent |
| Google Login thật trước đó |**Có bằng chứng lịch sử:** chủ tài khoản xác nhận và audit. Lượt mới tăng tổng Google login từ 10 lên 11 trên cùng 3 Google-only user |
| Liên kết Google thành công/thất bại bằng Google thật trong lượt này |**CHƯA KIỂM THỬ**. Provider mock đã kiểm tra liên kết user thường và từ chối identity thuộc user khác. Đã hướng dẫn chủ tài khoản thử ca từ chối từ Profile của tài khoản mật khẩu; đang chờ kết quả. Không chuyển identity hoặc gán mật khẩu để lách điều kiện |
| Log đang chạy |Không thấy traceback hoặc mẫu Client Secret/JWT/code/Bearer/bcrypt trong log app test mới; log main đã kiểm tra cũng không phát hiện các mẫu đã dò. Không khẳng định toàn bộ log lịch sử đều sạch |
| Git diff/check; Compose test config |**PASS**; giữ nguyên staged/untracked có sẵn; không commit/push |

## F. Source auth và việc còn lại

- Email token: 32 byte ngẫu nhiên, SHA-256 ở DB, TTL 24h, one-use; khóa user/token và thu hồi sibling sau xác minh; resend 60s + quota, SMTP lỗi không hồi sinh demo. Migration 01 chỉ thêm bảng token.
- Google: Authlib Code Flow + PKCE S256; state/browser binding Redis một lần; nonce/issuer/aud/azp/exp/RS256/email_verified; unique(provider,subject) và unique(user,provider). Không link theo email; role mặc định user; password NULL cho Google-only; callback kiểm tra lại trạng thái/session của liên kết.
- Google complete dùng cookie HttpOnly ngắn hạn, không đưa JWT/OAuth token vào URL. Provider token không lưu DB. Access token trong memory; refresh giữ cơ chế localStorage + hash DB, chưa đổi sang HttpOnly. Logout kiểm tra user/session; nhiều tab đồng bộ storage event.
- Main schema mismatch vẫn là **P1 chưa xử lý** vì ngoài phạm vi; cần duyệt kế hoạch cập nhật đồng bộ, không reset admin để che lỗi. SMTP/Google production cũng chưa được cấu hình.
- Rủi ro source cần hardening riêng trước production: login/password hiện chưa có limiter tương đương register/resend/OAuth; SQLAlchemy chưa bật hide_parameters nên traceback SQL lỗi chưa được xử lý có thể chứa tham số. Chưa phát hiện credentials bị lộ ở log đã quan sát; không gọi đây là sự cố rò rỉ đã xảy ra. Không mở rộng thay đổi bảo mật/backend trong lượt sửa UI này.
- Các file auth/migration còn untracked: build local có thể chứa chúng, nhưng deployment từ HEAD GitHub chưa chắc có. Không commit hoặc deploy trong audit.
- Chưa kiểm thử reboot Windows/Docker Desktop; không cài service tự khởi động, không đổi restart policy. Đã kiểm tra **restart đúng ứng dụng Python** giữ OAuth; chưa suy rộng thành mọi cách khởi động đều đúng.

## G. Cách thử và bước cần duyệt

1. Mở **http://127.0.0.1:18010/login** để kiểm thử auth. Không dùng tài khoản admin của 18000 như thể hai database được đồng bộ.
2. Google Login sau restart đã được chủ tài khoản xác nhận thành công cùng bằng chứng backend. Với Google-only tiếp tục dùng **Tiếp tục với Google**; không thử một mật khẩu PhishDetect chưa từng được đặt. Không gửi token hoặc URL callback vào chat.
3. Đăng ký email/password riêng tại **http://127.0.0.1:18010/register** với `email-duy-nhat@example.com`; mở **http://127.0.0.1:18025**, chọn đúng thư, mở liên kết rồi bấm Xác minh email. Sau đó đăng nhập bằng mật khẩu đã chọn.
4. Nếu ứng dụng Python dừng, từ root chạy `.\phishdetect-backend\start-auth-test.ps1` khi hạ tầng test đã healthy. Script không seed admin/migrate/restart Docker. Không chạy `uvicorn app.main:app` với .env khác để thay runner test.
5. Khôi phục auth 18000 cần phê duyệt riêng: backup có thể restore → thử migrations trên bản sao → chốt thay đổi auth/schema/frontend đồng bộ và cấu hình SMTP/OAuth riêng. **Chưa thực hiện bất kỳ bước ghi dữ liệu/triển khai nào trên 18000.**

Không tác động VPS, database chính, C3, Extension; không xóa volume; không tạo/reset admin hoặc đổi role; không sửa credentials; không commit/push/deploy. **Chưa kết luận hoàn tất toàn bộ dự án hoặc sẵn sàng production.**

<details>
<summary>Lịch sử audit và kiểm thử trước lượt FULL AUTH AUDIT (không phải trạng thái hiện tại)</summary>

## PhishDetect AI — tiếp quản và khôi phục auth test, báo cáo trước

Cập nhật 04/11/2026 (Asia/Saigon). **Báo cáo đang chờ xác nhận trình duyệt của chủ tài khoản**, chưa phải chứng nhận sẵn sàng production. Theo yêu cầu mới nhất, tạm dừng liên kết Google và ưu tiên ổn định test18010.

## 1. Khôi phục môi trường 18010

Đầu lượt tiếp quản, GET `18010/health` không kết nối được trong khi ba container auth-test đều healthy. `compose.auth-test.yaml` chỉ định nghĩa PostgreSQL, Redis và Mailpit; không có container frontend/backend test. FastAPI test chạy bằng Python trên Windows và phục vụ luôn `phishdetect-frontend/dist`.

Lượt đầu đã khởi động riêng `auth_test_local.py serve` bằng virtualenv `.tmp/auth-google-venv` (PID 13504). Khi tiếp tục ngày 04/11, tiến trình này không còn, 18010 lại không kết nối được. Đã bổ sung `phishdetect-backend/start-auth-test.ps1` để chạy nền với cửa sổ ẩn; PID ứng dụng tại lần kiểm tra mới nhất: **24784**, cổng **127.0.0.1:18010**. App tiếp tục chạy qua nhiều lần kiểm tra độc lập sau khi lệnh khởi động kết thúc. Không chạy setup/migration khi khởi động. Không restart/recreate container nào.

Nguyên nhân đã xác nhận của lần 18010 không truy cập được đầu phiên: **tiến trình ứng dụng test không chạy; container database healthy không có nghĩa website/API test đang chạy**. Chưa có log để kết luận vì sao tiến trình cũ dừng.

Sau đó người dùng báo nút Google bị tắt và lỗi API trên tab đang mở. Tại thời điểm chẩn đoán lại:

- `/health`: HTTP 200, `status=ok`.
- `/api/auth/google/status`: HTTP 200, `enabled=true`.
- `/login`: HTTP 200; SHA-256 HTML đang phục vụ khớp bản build workspace.
- Chrome mới, không mock API: nút Google bật, không có thông báo chưa cấu hình, không có JavaScript page error. Request Google status thực sự đi tới `127.0.0.1:18010`.
- Đăng ký mới → SMTP/Mailpit → xác minh → đăng nhập mật khẩu → token xác minh dùng lại bị từ chối: **PASS**, 1 browser E2E thật chạy lại sau báo lỗi.

**Chưa tái hiện được thông báo mà người dùng thấy trên tab cũ.** Không khẳng định browser cache là nguyên nhân; đã yêu cầu mở tab thường mới, Ctrl+Shift+R và thử Google. Không thay credentials hay cấu hình để xử lý một lỗi chưa tái hiện.

### Cấu hình được kiểm tra, không xuất giá trị bí mật

`phishdetect-backend/.env.google-test` tồn tại, được Git bỏ qua. Enabled=true; Client ID và Secret có giá trị; Client ID đúng mẫu định dạng. Callback khớp `http://127.0.0.1:18010/api/auth/google/callback`. Status runtime xác nhận cấu hình đã được nhận diện. Không kiểm tra lại tài khoản Google Cloud bằng cách đọc credentials hoặc tự tạo client.

Runner đọc đường dẫn tuyệt đối tương đối với chính file runner (`auth_test_local.py:24`), ép DSN test15432, Redis16379, SMTP11025 và frontend cùng origin18010. Đây vẫn là cách cấu hình đã dùng trong lần Google Login thành công trước. Không dùng `uvicorn app.main:app` thông thường để thay thế runner này.

Nếu ứng dụng test dừng, từ thư mục project chạy:

```powershell
.\phishdetect-backend\start-auth-test.ps1
```

Script kiểm tra Compose ownership, container healthy và thăm dò TCP trước khi chạy. Đã phát hiện kiểm tra bằng bảng TCP Windows có lúc không nhận ra listener; lượt thử lặp ban đầu tạo process phụ bị từ chối bind 10048, không làm dừng app đang chạy. Đã thay bằng thăm dò TCP trực tiếp; chạy lại trả “already running”, không tạo thêm server. Không chạy thêm bản `serve` khác nếu 18010 đang hoạt động. Mailpit: http://127.0.0.1:18025. Khởi động Docker test không tự khởi động ứng dụng Python này; script cũng không tự chạy sau reboot Windows.

## 2. Git và bảo toàn thay đổi

- Branch: `fix/kiet-gmail-scan-consistency-20261101`; HEAD `1cdcaa17f16ab779ef3f2fbe4dc57a2f09baf12d`.
- `git ls-remote` xác nhận remote branch cùng HEAD; main remote `223247694ad4350172d169abd39c754a071e258f`.
- So sánh `origin/main...HEAD`: main có 1 commit riêng, branch có 22 commit riêng. Không merge/fetch/reset/stash/commit/push.
- Đầu phiên có 23 file tracked sửa và các file auth/test/migration chưa tracked; đã sao lưu 53 file vào `.tmp/auth-takeover-20261103T234946/working-tree.zip`, kèm manifest SHA-256. Thư mục backup bị Git bỏ qua; không copy `.env.google-test`, database dump hay vendor.
- Git ghi tác giả các commit mới là `kiet124`. Không suy ra người trực tiếp sửa máy chỉ từ author. `0df63a1` chứa cả thay đổi model User phục vụ OAuth và thay đổi uniqueness; do đó không thể nói mọi thay đổi mới đều không liên quan Google Login.
- Thay đổi workflow deploy từ branch sang main đã tồn tại trước phiên; giữ nguyên.

## 3. Lỗi đã tái hiện và sửa trong lượt audit trước khi ưu tiên khôi phục

| Mức | Lỗi và bằng chứng trước sửa | Khắc phục |
| --- | --- | --- |
| High | `app/core/config.py`: có ADMIN_PASSWORD mặc định; test `test_admin_password_default_is_empty` FAIL | Xóa giá trị mặc định ADMIN_EMAIL/PASSWORD khỏi source; chỉ seed khi được cấu hình rõ. Không sửa tài khoản hay `.env` |
| High | `_ensure_admin_account`, `app/main.py:45`: ghép mật khẩu vào log lỗi; test che thông tin FAIL | Log thông báo cố định; bỏ email khỏi log tạo admin |
| High | `_ensure_admin_account`: OR theo email và username, `scalar_one_or_none` gây MultipleResultsFound khi hai user khác nhau khớp | SELECT ID với LIMIT 1, chỉ kiểm tra có tồn tại, không promote hay ghi đè user |
| Medium | `app/models/user.py:33`: index username `unique=False` trong source, trong DB test vẫn UNIQUE; schema tạo mới cho tên trùng | Khôi phục khai báo UNIQUE phù hợp API/register và DB test hiện có; không chạy DDL trên DB hiện có |
| Low | UI hiển thị `google_<uuid>` cho Google-only | Helper hiển thị phần tên email hiện có cho đúng mẫu tự sinh; giữ nguyên username/ID/sub/role trong DB. Không tuyên bố đây là tên Google profile vì source không lưu claim name |
| Test | Test Google chưa cấu hình giả định runtime luôn tắt; test đăng ký cũ còn trông chờ token demo | Mock riêng trạng thái chưa cấu hình; cập nhật test đăng ký sang chờ xác minh thật |

Trước sửa: 106 backend tests có 2 FAIL; thêm 2 regression bootstrap đã tái hiện 1 FAIL và 1 ERROR. Sau sửa: **108/108 PASS**. Không hạ yêu cầu test để che lỗi sản phẩm.

Mật khẩu admin từng có trong lịch sử Git: việc xóa default khỏi working tree không xóa lịch sử hoặc đổi mật khẩu tài khoản. Chủ dự án cần đánh giá và đổi mật khẩu nếu đã sử dụng credential đó trước khi phát hành. Chưa thực hiện thao tác này.

## 4. File sửa/tạo thêm trong lượt tiếp quản này

Source:
- `phishdetect-backend/app/main.py`
- `phishdetect-backend/app/core/config.py`
- `phishdetect-backend/app/models/user.py`
- `phishdetect-frontend/src/api/user-display.ts` (mới)
- `phishdetect-frontend/src/components/layout/AppLayout.tsx`
- `phishdetect-frontend/src/pages/ProfilePage.tsx`

Tests:
- `phishdetect-backend/tests/test_admin_bootstrap.py` (mới)
- `phishdetect-backend/tests/integration_google_auth.py` (thêm đối chiếu dữ liệu trước/sau từ chối liên kết)
- `phishdetect-frontend/tests/google-auth.local.spec.ts`
- `phishdetect-frontend/tests/frontend-audit.spec.ts`

Báo cáo này và helper/kết quả test trong `.tmp`, `test-results` là artifact local. Các file auth/migration chưa commit từ trước được giữ lại, không nhận là toàn bộ do phiên này tạo. Giai đoạn khôi phục 18010 bổ sung `phishdetect-backend/start-auth-test.ps1` và hướng dẫn trong `AUTH_GOOGLE_LOCAL.md`; không sửa credentials, cấu hình OAuth, Docker Compose hay thuật toán ứng dụng.

## 5. Email Verification và Google OAuth

Đã đọc source routes/services/models/migrations, không chỉ dựa tài liệu cũ. Email dùng token ngẫu nhiên 32 byte, chỉ lưu SHA-256, TTL mặc định 86400 giây, khóa transaction chống replay, revoke token cùng user sau xác minh. Resend có cooldown/quota, Redis lỗi fail closed; SMTP lỗi không giả báo gửi thành công. Không có endpoint kích hoạt bằng demo token trong luồng mới.

Google dùng Authorization Code + PKCE S256, state/nonce, xác minh ID token RS256/issuer/audience/expiry/email_verified; identity theo provider/sub; unique provider/sub và user/provider; ticket một lần ràng buộc browser bằng cookie HttpOnly. Không tự liên kết theo email, không cấp admin, kiểm tra status/session. JWT/refresh flow giữ cơ chế hiện có.

Database test có **3 Google identity với subject dạng Google thật**, mỗi email một user, mỗi user một identity, đều active/user/password NULL. Audit DB ghi 9 google_identity_verified, 9 google_login và 7 user_logout cho ba user này trước lượt kiểm thử mới. Đây phù hợp với các lần đăng nhập/đăng xuất thật người dùng đã xác nhận; không dùng kết quả provider mock để khẳng định Google thật.

| Luồng | Bằng chứng / trạng thái |
| --- | --- |
| Google thật lần đầu, lần sau, Gmail khác | PASS lịch sử: người dùng Chrome thường xác nhận + audit/DB; không yêu cầu làm lại toàn bộ |
| F5 và đăng xuất đồng bộ hai tab | Người dùng xác nhận trước đó; regression browser mock session PASS |
| Google-only không có form mật khẩu và không login bằng mật khẩu | Source/test + quan sát người dùng + password NULL trong DB phù hợp |
| Google thật sau báo lỗi 18010 mới nhất | **CHỜ XÁC NHẬN** chủ tài khoản; UI/status hiện PASS nhưng chưa đủ chứng minh callback mới |
| Liên kết identity mới với user email/password | Integration PASS với Google mock; Google thật BLOCKED vì chưa có Gmail chưa dùng |
| Từ chối identity thuộc user khác | Integration PASS, giữ nguyên hash user/identity/session/history; Google thật tạm dừng theo yêu cầu mới |

Không thử vượt chặn trình duyệt tự động của Google. Không tự đặt mật khẩu cho Google-only, chuyển identity hoặc xóa tài khoản để tạo điều kiện test.

## 6. Database và migration

Public testDB ở revision `20261103_02`. Hai unique constraint identity có mặt; username index testDB đang UNIQUE. `20261103_01` thêm bảng token, `02` thêm identity/provenance và cho password NULL. Không thay revision hoặc chạy migration lên public trong lượt tiếp quản.

Integration kiểm tra upgrade/rollback trong schema probe mới của chính testDB, giữ fixture lại; từ chối downgrade phá identity/token đã có. Không reset DB hoặc volume.

Đối chiếu hash toàn bộ các hàng có từ đầu phiên sau audit và thử khôi phục:

| Bảng | Hàng gốc | Bị mất | Bị thay đổi |
| --- | ---: | ---: | ---: |
| users | 156 | 0 | 0 |
| auth_identities | 54 | 0 | 0 |
| auth_sessions | 89 | 0 | 0 |
| scan_history | 4 | 0 | 0 |
| email_verification_tokens | 109 | 0 | 0 |

Test thêm fixture riêng: 29 user, 12 identity mock, 19 session, 2 history fixture, 16 verification token tại lần đối chiếu gần nhất. Không có scan C3 thật để tạo hai history này; chúng là dữ liệu kiểm tra bảo toàn liên kết. Đối chiếu lại sau khởi động nền vẫn không có hàng gốc bị mất hoặc thay đổi.

## 7. Phạm vi toàn hệ thống

- URL: input nguyên văn → namespace Redis v6 có model revision/service → xác minh fingerprint/threshold runtime → C3 URL wrapper → PostgreSQL + explanation → frontend. Không dùng cache cũ khi fingerprint khác. Adapter kiểm tra URL trả về, score hữu hạn và threshold/label nhất quán.
- Email form/RAW/EML: adapter gửi payload tương ứng, kiểm tra schema/zone/stage flags, giữ score C3. Không fallback heuristic khi upstream lỗi. Unit/fixture tests kiểm tra mapping và lỗi; không chạy lại inference thật trong lượt này.
- `ThreatTicker.tsx` là nội dung cố định giới thiệu tính năng, không phải health probe. Test runner cố ý để C3_BASE_URL trống. GET email/url engine trên 18010 trả not_configured đúng thiết kế. Trên 18000, cả hai GET engine trả ready.
- C3 chỉ kiểm tra GET trạng thái; không sửa/import trọng số/huấn luyện/restart.
- Extension chỉ chạy tests sẵn có, không sửa source hay quyền Chrome thật. Các browser tests dùng DOM synthetic và API Chrome mock, không đọc Gmail cá nhân.

## 8. Kết quả kiểm thử có phạm vi rõ

| Bộ kiểm tra | Kết quả |
| --- | --- |
| Backend unit/regression | 108 PASS |
| Google integration, PostgreSQL/Redis thật và Google mock | 18 PASS |
| Email Verification integration, SMTP/Mailpit/PG/Redis test | 13 PASS |
| Frontend build | PASS; lần sandbox đầu bị quyền đọc esbuild, chạy trong phạm vi được phê duyệt sau đó thành công |
| Browser auth + session tabs | 19 PASS; 6 email, 9 Google UI/mock, 4 session mock |
| Browser toàn hệ thống | 38 PASS ban đầu + ca còn lại PASS sau sửa fixture; không chạy lại 38 ca không bị ảnh hưởng |
| Extension Node tests | 27 PASS |
| Extension popup/Gmail/page guard browser scripts | 3 script PASS; Chrome API mock |
| Compose main + auth-test validation | PASS; chỉ validate, không up/restart |
| Recovery: Email/Mailpit E2E riêng | 1 PASS sau báo lỗi 18010 |
| Recovery: Chrome mới không mock API | Login 200, Google status=true, nút bật, không JS error |
| Recovery lần tiếp tục: chạy nền | Email/Mailpit/login thật và Profile regression: 2 PASS; Chrome Google status/nút bật PASS |

**Lỗi fixture đã sửa:** `frontend-audit.spec.ts` ca long profile dùng session JWT mock nhưng chưa mock endpoint mới `/api/auth/google/linked`; request lọt tới backend test nhận 401 và làm UI logout, nên locator form bị detached. Đã bổ sung stub status/linked, chạy lại ca Profile PASS. Không sửa logic session để làm test này vượt qua.

Các script audit/demo cũ yêu cầu demo activation không được dùng làm tiêu chí cho auth mới. Không chạy scan E2E thật trên stack chính. Không đánh dấu các luồng chưa chạy là PASS.

## 9. Logging, container và production

Log test quan sát sau khởi động được tổng hợp theo method/path/status, không xuất raw credentials. Không phát hiện mẫu Google secret, JWT, OAuth code hoặc traceback trong các đoạn đã kiểm tra. Đây không phải bằng chứng mọi log lịch sử đều sạch. Các lỗi seed mật khẩu ở source đã có regression riêng.

Tại checkpoint kết thúc lượt audit đầu, container chính app/PostgreSQL/Redis/C3 và cả ba container auth-test giữ nguyên ID, StartedAt, volume so với đầu lượt đó. Khi người dùng tiếp tục ngày 04/11, quan sát thấy app chính đã có ID khác và các dịch vụ có StartedAt mới (không do lệnh của phiên audit này). Không tự suy đoán người thực hiện. Trong lượt khôi phục mới, chỉ khởi động ứng dụng Python test, không thao tác container. Container chính không bind source workspace; không thể coi sửa local là đã sửa image chính hoặc VPS.

**Chưa sẵn sàng phê duyệt production:** cần hoàn tất xác nhận Google thật sau báo lỗi, ca liên kết thật khi có điều kiện, rà soát credentials bootstrap từng commit, kiểm tra schema/backup/restore và kế hoạch migration trên bản sao, cấu hình HTTPS/SMTP production và OAuth origin riêng. Refresh token vẫn theo cơ chế hiện hữu; không chuyển HttpOnly trong giai đoạn này. Không triển khai thay đổi chỉ vì health trả 200.

Không tác động VPS, không SSH, không commit/push/merge, không migration database chính, không restart stack18000 hoặc C3, không xóa volume.

## 10. Việc tiếp theo

1. Chủ tài khoản xác nhận tab Chrome thường mới tại 18010 và Google Login sau tải lại.
2. Nếu vẫn lỗi, lấy đúng thông báo và bước xảy ra, đối chiếu request an toàn; không đổi OAuth client theo suy đoán.
3. Fixture regression đã đạt. Sau khi xác nhận Google thật, tiếp tục ca liên kết bị từ chối. Ca liên kết thành công cần Gmail chưa thuộc user khác; không chuyển identity để lách điều kiện.
4. Cập nhật báo cáo kết quả cuối, xin phê duyệt riêng trước GitHub/VPS.

**BLOCKED — chờ xác nhận Google thật trên Chrome thường sau báo lỗi; các kiểm tra local về health, UI Google và email/password hiện PASS.**

Lần đọc audit gần nhất sau khởi động nền vẫn là 9 Google login thật trên 3 user, chưa có callback thật mới để xác nhận vòng khôi phục này. Không coi trạng thái `enabled=true` hoặc test mock là bằng chứng callback Google mới thành công.

Chủ tài khoản tiếp tục báo “vẫn lỗi”, chưa cung cấp bước/thông báo cụ thể. Phép thử trực tiếp POST `/api/auth/google/start` trước đó trả HTTP 200, đúng Google authorize host, Client ID khớp file local, callback chính xác, PKCE S256, state/nonce và browser cookie có mặt. Phép thử trực tiếp đó chỉ tạo ticket Redis tự hết hạn. Theo yêu cầu tiếp theo “bạn thử chạy và kiểm tra”, đã chuyển sang kiểm thử trình duyệt với API thật, ghi kết quả dưới đây; không yêu cầu chủ tài khoản lặp lại thao tác đọc endpoint status.

## 11. Kiểm thử thực tế tiếp theo ngày 04/11

Dùng Chrome mới qua Playwright, không mock API, chỉ tại `127.0.0.1:18010`. Tài khoản mật khẩu là fixture `browser_…@example.com` đã được xác minh qua Mailpit, không dùng tài khoản cá nhân.

| Bước | Kết quả và bằng chứng |
| --- | --- |
| Mở Login | HTTP 200; Google status 200 và nút Google bật |
| Đăng nhập email/mật khẩu | POST login 200, giao diện vào tài khoản |
| Tải lại qua trang Profile | GET me 200, POST refresh 200, hiển thị hồ sơ và mục đổi mật khẩu |
| Trạng thái liên kết của fixture | GET google/linked 200; giao diện “Chưa liên kết” |
| Đăng xuất fixture | POST logout 204; trở về Login |
| Bấm nút Google thực tế | POST google/start 200; Chrome điều hướng tới accounts.google.com |
| Request OAuth | Callback đúng 18010, PKCE S256, có state và nonce; không lưu/in giá trị |
| Trang Google | Hiển thị “Sign in to continue to PhishDetect AI” và ô nhập email; không thấy invalid_client, redirect_uri_mismatch, access_denied hoặc thông báo trình duyệt bị chặn ở bước này |
| Google callback hoàn tất sau khôi phục | **CHƯA KIỂM THỬ**: dừng trước khi nhập tài khoản Google; không tự đăng nhập, xác minh MFA hay cấp quyền |

Bằng chứng riêng tư trong thư mục bị Git bỏ qua: `.tmp/auth-real-browser-result.json`, `.tmp/auth-google-navigation-result.json`, `.tmp/auth-real-login-page.png`, `.tmp/auth-google-navigation-page.png`. Script đầu hoàn tất các bước email/password nhưng không đọc được response body sau khi chuyển trang; không dùng lỗi công cụ đó để kết luận OAuth lỗi. Phép kiểm tra điều hướng riêng đã hoàn tất và xác nhận trang Google bằng cả DOM lẫn ảnh chụp.

Kiểm tra lại tiến trình Python 24784 vẫn chạy; ba container test vẫn healthy và không thay đổi StartedAt. Không restart ứng dụng hoặc container trong lượt kiểm thử này. Log stdout/stderr của ứng dụng nền không có traceback, mẫu Google secret, JWT, OAuth code hay Bearer token theo các bộ dò đã dùng; không xuất log thô. Log chưa ghi nhận callback Google mới trong vòng kiểm tra này.

**Kết luận giới hạn:** API test, email/password, refresh/logout và chuyển tới Google đã PASS thực tế; chưa tái hiện lỗi người dùng trên Chrome thường và chưa xác nhận Google callback mới sau khôi phục. Không đổi credentials hoặc sửa logic OAuth theo suy đoán. Giữ tạm dừng ca liên kết Google thật. Lượt này chỉ thêm script chẩn đoán bị Git bỏ qua và cập nhật báo cáo; không sửa source ứng dụng, C3, Extension, database chính hoặc VPS; không commit/push/deploy.

</details>

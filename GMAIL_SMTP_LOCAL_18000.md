# PhishDetect AI — Gmail SMTP cho local 18000

> Cập nhật: cấu hình Gmail đã được nạp và hai luồng email thật đã được người dùng xác nhận. Xem [báo cáo Gmail SMTP thật](GMAIL_SMTP_LIVE_18000_REPORT.md). Các trạng thái “chưa cấu hình” bên dưới thuộc giai đoạn chuẩn bị trước đó; phần hướng dẫn vẫn dùng cho việc cấu hình lại.

## Trạng thái thực tế và nguyên nhân

Container `phishdetect-app-1` phục vụ cổng 18000 hiện dùng `SMTP_HOST=mailpit`, cổng 1025, `plain`, không có SMTP username/password. Mailpit không có cấu hình SMTP relay/forward trong environment hoặc command. Kết nối EHLO được Mailpit trả **250**; không thấy cảnh báo gửi thư thất bại trong log app lúc kiểm tra.

Trước bài integration mới, Mailpit có 23 thư: 17 xác minh và 6 reset. Đây là thư lưu trong Mailpit tại `http://127.0.0.1:18026`, không phải bằng chứng người dùng đã nhận thư ngoài Internet. Website báo SMTP chấp nhận vì Mailpit đã chấp nhận; tài khoản Gmail/Outlook/FPT thật không nhận được qua cấu hình này.

Đã xác nhận Compose dùng `compose.yaml` trong thư mục dự án. Root `.env` chưa có SMTP host, username, password hoặc sender. Root `.env` đã có Google OAuth; các biến đó được giữ nguyên. OAuth Client Secret không dùng làm mật khẩu SMTP.

## Phần đã chuẩn bị

Tái sử dụng `app/core/email.py`: SMTP STARTTLS với xác thực certificate, đăng nhập username/password, timeout 10 giây, lỗi được phân loại an toàn. Không có nhánh tự động chuyển về Mailpit nếu Gmail lỗi. Mailpit vẫn là lựa chọn cấu hình riêng cho kiểm thử.

Khi chọn `smtp.gmail.com`, adapter yêu cầu cả username/password và địa chỉ From khớp tài khoản gửi trước khi kết nối. Điều này ngăn việc chỉ đổi host rồi vô tình giữ sender mặc định `no-reply@phishdetect.local` hoặc cấu hình không xác thực từ Mailpit.

Email xác minh và reset đã có plain text + HTML, nhận diện Navy/Blue/Cyan, tên PhishDetect AI, thời hạn và cảnh báo bỏ qua khi không yêu cầu. Nút xác minh được đổi thành “Xác minh tài khoản”. URL lấy từ `VERIFICATION_WEB_ORIGIN`; token nằm trong fragment để tránh access log, chỉ lưu hash, có thời hạn và dùng một lần.

SMTP không giới hạn người nhận theo nhà cung cấp. Có thể dùng Gmail người gửi để gửi đến địa chỉ Gmail, Outlook hoặc trường học/FPT; việc thư vào hộp thư phải được kiểm chứng riêng với từng nơi nhận. Không cần đoán SMTP của FPT khi FPT chỉ là người nhận.

Không đổi schema, role/user ID, dữ liệu admin, cơ chế Google-only hoặc bảo vệ phiên. Mức chống spam giữ nguyên: 20 yêu cầu/phút/IP/action; cooldown 60 giây và tối đa 5 yêu cầu gửi được tiếp nhận/giờ/email. Verification và password reset dùng namespace riêng.

## Tạo Google App Password

1. Chọn Gmail do bạn quản lý, có thể dành riêng cho PhishDetect AI.
2. Trong bảo mật Google Account, bật **Xác minh 2 bước**.
3. Mở [Google App Passwords](https://myaccount.google.com/apppasswords) bằng trình duyệt của bạn.
4. Tạo mật khẩu ứng dụng với tên dễ nhận biết, ví dụ **PhishDetect AI Local**.
5. Điền giá trị Google cấp trực tiếp vào file local; bỏ khoảng trắng phân nhóm khi sao chép. Không gửi giá trị đó qua chat.

Google yêu cầu xác minh hai bước; tài khoản tổ chức, Advanced Protection hoặc một số cách thiết lập bảo mật có thể không cho tạo App Password. Nếu không thấy tùy chọn, dừng và kiểm tra [hướng dẫn chính thức của Google](https://support.google.com/mail/answer/185833?hl=vi); không dùng mật khẩu đăng nhập Google thay thế. Không cần đăng ký dịch vụ email trả phí hoặc bật Google Cloud Billing cho cấu hình SMTP này.

## Điền đúng file .env

Mở **`C:\Users\dotha\OneDrive\Desktop\phishdetect\.env`** trong VS Code, không phải file `phishdetect-backend/.env`.

Dùng [.env.gmail.local.example](.env.gmail.local.example) làm mẫu. **Chỉ thêm/cập nhật các khóa SMTP bên dưới trong file hiện có; không chép đè toàn bộ `.env`.** Giữ nguyên tất cả biến Google OAuth, JWT, database, admin và C3. Nếu đã có một khóa, sửa dòng hiện có thay vì tạo hai dòng cùng tên.

```dotenv
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_TIMEOUT_SECONDS=10
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=
VERIFICATION_WEB_ORIGIN=http://127.0.0.1:18000
```

Ba giá trị trống phải tự điền riêng:

- `SMTP_USERNAME`: địa chỉ Gmail dùng để gửi.
- `SMTP_PASSWORD`: App Password của đúng Gmail đó.
- `SMTP_FROM`: `PhishDetect AI <địa chỉ Gmail người gửi>`; thay phần địa chỉ bằng chính Gmail trên.

Sau đó **Ctrl+S** để lưu. Không đưa mật khẩu vào lệnh terminal hoặc ảnh chụp. Không đặt `EMAIL_PROVIDER=smtp`: biến `EMAIL_PROVIDER` của dự án dành cho bộ quét C3. Không cần thêm biến trùng nghĩa như `SMTP_USE_TLS`, `SMTP_FROM_EMAIL` hoặc `FRONTEND_URL` vì hệ thống dùng `SMTP_SECURITY`, `SMTP_FROM`, `VERIFICATION_WEB_ORIGIN`.

Google liệt kê `smtp.gmail.com:587` với STARTTLS trong [tài liệu SMTP chính thức](https://developers.google.com/workspace/gmail/imap/imap-smtp). Tài khoản Gmail có hạn mức gửi riêng; giữ cơ chế chống spam của ứng dụng.

## Cập nhật riêng app sau khi tự điền credentials

Tại thư mục dự án:

```powershell
docker compose -p phishdetect -f compose.yaml up -d --no-deps --force-recreate app
docker exec phishdetect-app-1 python -B -m app.services.email_diagnostics
```

Image đã được chuẩn bị tại local. Không cần rebuild khi chỉ đổi biến `.env`; cần recreate để nạp biến mới. Không dùng `docker compose down -v`.

Diagnostic không gửi mail và không in Gmail/password/token. Sau khi cấu hình, cần thấy `transport=smtp`, `smtp_service=gmail`, `smtp_port=587`, `smtp_security=starttls`, username/password/sender configured đều `true`, `local_18000_links=true`, `configuration=valid`.

`configuration=valid` chỉ kiểm tra cấu hình; **chưa chứng minh đăng nhập Gmail SMTP thành công hoặc đã gửi thư**. Giữ riêng các trạng thái SMTP chấp nhận, nhà cung cấp chuyển phát và hộp thư người nhận thực nhận.

## Kiểm thử thật sau khi đã cấu hình

1. Dùng một địa chỉ Gmail thử mà bạn sở hữu tại `http://127.0.0.1:18000/register`.
2. Kiểm tra trạng thái gửi: đăng ký chỉ báo SMTP tiếp nhận nếu lời gọi gửi thành công. Lỗi gửi giữ tài khoản pending và cho phép yêu cầu gửi lại theo cooldown.
3. Mở hộp thư thật, kể cả Spam, kiểm tra đúng thư và mở liên kết **trên máy chạy ứng dụng**. Link `127.0.0.1:18000` không truy cập app trên máy này từ điện thoại hoặc máy ở xa.
4. Xác minh rồi đăng nhập. Với email đã có tài khoản, dùng gửi lại xác minh thay vì cố đăng ký trùng.
5. Thử quên mật khẩu trên chính tài khoản thử, mở thư reset thật, đặt mật khẩu mới rồi đăng nhập lại.
6. Sau khi Gmail hoạt động, thử địa chỉ Outlook/FPT mà bạn được phép sử dụng và xác nhận trong từng hộp thư. Không suy ra nhận thành công chỉ từ SMTP acceptance.

Gửi lại/quên mật khẩu trả HTTP 202 chung để bảo vệ thông tin tài khoản; 202 chỉ xác nhận tiếp nhận yêu cầu. Nếu gặp 429, chờ số giây `Retry-After`/countdown; không xóa Redis để bỏ giới hạn. Thời hạn token xác minh mặc định 24 giờ; reset mặc định 15 phút.

Nếu Gmail không cho đăng nhập: kiểm tra đúng App Password, đúng tài khoản và TLS, không đổi sang plaintext. Log chỉ ghi mã lỗi an toàn `configuration`, `authentication`, `tls`, `connection`, `recipient`, `sender`, `data` hoặc `transport`. Không bật SMTP debug vì có thể lộ credentials/token. Chưa có chứng cứ chuyển phát thì không báo hộp thư đã nhận.

## Kết quả kiểm thử trong lần chuẩn bị này

| Hạng mục | Kết quả |
| --- | --- |
| Cấu hình runtime / Mailpit relay | Đã kiểm tra: Mailpit, không có SMTP thật/relay |
| Đăng ký → gửi lại → xác minh → đăng nhập | PASS — Mailpit, API thật qua cổng 18000 |
| Quên mật khẩu → reset → đăng nhập mới | PASS — Mailpit, chỉ đổi mật khẩu fixture mới |
| Token hết hạn/dùng lại và phiên cũ | PASS — API thật từ chối; token chỉ của fixture dùng cho test hết hạn |
| Privacy, cooldown và dữ liệu có trước integration | PASS; bản ghi user/admin/session/identity/history cũ giữ nguyên |
| Build image/app local | PASS; chỉ recreate app, cấu hình email vẫn Mailpit |
| Unit tests SMTP/templates/auth/OAuth/admin | **67 PASS** trên image cuối; gồm guard Gmail yêu cầu credentials/sender đúng, lỗi Gmail không fallback và template cho Gmail/Outlook/FPT. SMTP được mock, không phải PASS SMTP thật |
| Trình duyệt thật sau cập nhật template | **PASS — Mailpit**: đăng ký → mở thư → xác minh → đăng nhập → quên mật khẩu → mở thư → reset → đăng nhập mới |
| Gmail SMTP đăng nhập/chấp nhận thư | CHƯA KIỂM THỬ — chưa có App Password/địa chỉ gửi |
| Gmail/Outlook/FPT thực nhận | CHƯA KIỂM THỬ — cần xác nhận từ hộp thư thật |
| Google Login thật / đăng nhập admin thật | Không tự thực hiện; giữ nguyên credentials/quyền/cấu hình |
| C3/Extension/quét/Dashboard | Không sửa, không tạo lượt quét mới |

Bài integration Mailpit đã hoàn tất trước khi chỉnh nhãn nút email. Unit/template và browser test cũng PASS trên image mới. Không chạy bài Mailpit-only sau khi app đã chuyển sang Gmail.

Fingerprint từng bản ghi có trước cập nhật được đối chiếu lại, không chỉ so sánh số lượng. Các bản ghi user, identity, session và lịch sử quét cũ giữ nguyên; biến môi trường runtime cũng giữ nguyên. Bài browser chỉ tạo fixture mới và phiên của fixture đó. Không sửa root `.env` thật.

## File sửa/thêm trong lần chuẩn bị Gmail

- `.env.gmail.local.example`: mẫu Gmail SMTP, không có credentials thật.
- `.env.local.example`: liên kết hướng dẫn mới.
- `phishdetect-backend/app/core/email.py`: kiểm tra credentials/sender khi chọn Gmail và nhãn/nội dung nút xác minh, giữ SMTP adapter hiện có.
- `phishdetect-backend/app/services/email_diagnostics.py`: nhận diện Gmail/Mailpit/custom bằng nhãn, không in credentials.
- `phishdetect-backend/tests/test_email_transport.py`: kiểm tra không fallback khi Gmail lỗi, mẫu thư đa nhà cung cấp và diagnostic Gmail.
- `GMAIL_SMTP_LOCAL_18000.md`: hướng dẫn và báo cáo này.

**Dừng tại bước credentials:** root `.env` hiện chưa có Gmail/App Password. Chưa đổi hệ thống từ Mailpit sang Gmail và chưa tuyên bố SMTP thật PASS. Bạn tự điền/lưu `.env`, rồi báo “đã cấu hình” để tiếp tục kiểm tra; không gửi Gmail password, App Password hoặc OAuth secret vào chat.

Chưa commit, push hoặc deploy. Không sửa production hoặc xóa/reset database/Redis/volumes/admin.

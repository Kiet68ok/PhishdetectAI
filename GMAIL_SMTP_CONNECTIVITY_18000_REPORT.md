# Gmail SMTP — kiểm tra kết nối từ local 18000

> Cập nhật: đã chuyển Gmail, xác thực SMTP 235, nhận thư xác minh/reset và đăng nhập thành công. Xem [kết quả Gmail thật](GMAIL_SMTP_LIVE_18000_REPORT.md). Nội dung dưới đây ghi lại giai đoạn kiểm tra trước khi credentials được lưu.

## Kết quả thực tế

- Container `phishdetect-app-1` vẫn phục vụ cổng 18000 và đang dùng Mailpit. Chưa recreate app trong lần kiểm tra này vì root `.env` trên đĩa chưa có các khóa SMTP cần thiết.
- Lần kiểm tra đầu xác nhận root `.env` chưa có các khóa SMTP. Sau khi người dùng xác nhận địa chỉ nhận thử, đã điền sẵn host Gmail, port 587, STARTTLS, timeout, username, From và origin local vào đúng root `.env`; giữ nguyên các biến không liên quan. **`SMTP_PASSWORD` vẫn trống**, chờ người dùng điền App Password mới trực tiếp trên máy.
- Tệp `.env.gmail.local.example` trước đó có thông tin cá nhân; đã trả ba trường username/password/from về trống. Không ghi credentials vào báo cáo này hoặc chuyển credentials đã lộ vào root `.env`.
- Kết nối từ app container đến `smtp.gmail.com:587`: **PASS**.
- EHLO trước TLS: **250**. STARTTLS: **220**. Phiên mã hóa: **TLSv1.3** với context xác thực certificate mặc định. EHLO sau TLS: **250**.
- Xác thực Gmail SMTP: **CHƯA THỰC HIỆN**.
- Gửi email/SMTP chấp nhận DATA/hộp thư thật nhận: **CHƯA KIỂM THỬ**. Không gửi email nào trong lần kiểm tra kết nối này.
- Địa chỉ nhận thử: người dùng đã chỉ định; chưa gửi vì thiếu App Password trong root `.env`.

## Việc cần thực hiện

Một lần đọc nguyên tệp mẫu đã làm App Password xuất hiện trong đầu ra công cụ. Cần thu hồi App Password đó và tạo mã mới, điền trực tiếp vào root `.env` rồi Ctrl+S. Không đưa mã mới vào chat hoặc tệp example.

Các khóa cần có trong root `.env`, giữ nguyên mọi biến OAuth/admin/JWT/database/C3 hiện hữu:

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

Điền username bằng Gmail người gửi, password bằng App Password mới và From bằng `PhishDetect AI <địa chỉ Gmail người gửi>`. Không đặt `EMAIL_PROVIDER=smtp`; biến đó của bộ quét C3. Xem [hướng dẫn tạo App Password và cấu hình](GMAIL_SMTP_LOCAL_18000.md).

Sau khi người dùng xác nhận đã lưu, tiếp tục kiểm tra cấu hình không xuất secrets, đối chiếu biến ngoài SMTP, recreate riêng app, xác thực Gmail mà chưa gửi, rồi kiểm thử gửi đến địa chỉ người dùng chỉ định. Chỉ xác nhận nhận thư khi có bằng chứng từ hộp thư hoặc người nhận.

## Phạm vi thay đổi

- `.env.gmail.local.example`: xóa thông tin cá nhân khỏi ba trường cấu hình mẫu.
- `GMAIL_SMTP_CONNECTIVITY_18000_REPORT.md`: báo cáo này.
- Root `.env`: chuẩn bị các giá trị SMTP không bí mật; không thêm mật khẩu hoặc ghi đè các biến khác.
- Không sửa code ứng dụng, database, C3, Extension, Google Login, admin hoặc chức năng quét. Không restart container trong lần kiểm tra này. Không commit/push/deploy.

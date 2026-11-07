# PhishDetect AI — kết quả Gmail SMTP thật, local 18000

Ngày kiểm thử: 05/11/2026.

## Kết quả

**Gmail SMTP đã hoạt động trên app local 18000.** Người dùng đã xác nhận nhận được email xác minh, xác minh thành công, nhận email reset, đổi mật khẩu và đăng nhập bằng mật khẩu mới. Backend ghi nhận các thao tác tương ứng thành công.

| Hạng mục | Kết quả và bằng chứng |
| --- | --- |
| Runtime app | `smtp.gmail.com:587`, `SMTP_SECURITY=starttls`; credentials được nạp, không xuất giá trị bí mật |
| Kết nối Gmail | EHLO **250**; STARTTLS **220**; phiên **TLSv1.3** với xác thực certificate |
| Đăng nhập Gmail SMTP | **PASS — 235**; bước kiểm tra xác thực không gửi email |
| Gửi lại email xác minh | API **202**; token mới được commit và không bị thu hồi do lỗi gửi; transport Gmail đã chấp nhận |
| Gmail nhận thư xác minh | **PASS — người dùng xác nhận đã nhận** |
| Xác minh tài khoản | API **200**; tài khoản active, token xác minh mới được đánh dấu đã sử dụng |
| Quên mật khẩu | API **202**; Gmail chấp nhận email reset, không ghi nhận thất bại gửi |
| Gmail nhận thư reset | **PASS — người dùng xác nhận đã nhận** |
| Đặt lại mật khẩu | API **204**; token reset đã sử dụng, password hash đã thay đổi |
| Đăng nhập bằng mật khẩu mới | **PASS — HTTP 200, audit login success sau reset và người dùng xác nhận** |
| Giữ nguyên ID/role | **PASS**, đúng tài khoản người dùng thường đã chỉ định |
| Mailpit | Số thư giữ nguyên **33 → 33** khi gửi cả hai thư thật; backend hiện dùng Gmail, không fallback Mailpit |
| Lỗi SMTP trong lần thử | **0** cảnh báo lỗi gửi trong log app đã lọc |
| App sau cập nhật | Healthy trên cổng 18000 |

HTTP 202 riêng lẻ không chứng minh thư đã đến hộp thư. Kết luận thực nhận ở trên dựa trên xác nhận trực tiếp của người dùng, cộng với token được dùng thành công và audit đăng nhập.

## Phạm vi luồng đã kiểm thử

Địa chỉ nhận thử đã có một tài khoản pending trước khi chuyển SMTP. Vì vậy lần này dùng **gửi lại xác minh → nhận Gmail → xác minh → quên mật khẩu → nhận Gmail → reset → đăng nhập** trên đúng tài khoản người dùng chỉ định. Không tạo đăng ký trùng hoặc tự đặt mật khẩu cho người dùng.

Đăng ký một tài khoản hoàn toàn mới bằng Gmail SMTP sau chuyển cấu hình chưa được thực hiện trong lần thử này. Đăng ký mới và toàn bộ token/rate limit đã PASS qua Mailpit và 67 unit tests trong giai đoạn chuẩn bị; đó là bằng chứng riêng, không được ghi thành kiểm thử Gmail mới.

Outlook/FPT và hộp thư trường chưa được kiểm thử thực nhận. Adapter không giới hạn domain người nhận; vẫn cần kiểm chứng từng hộp thư nếu sử dụng. Liên kết hiện trỏ `http://127.0.0.1:18000`, mở trên máy chạy ứng dụng.

## Cấu hình đã cập nhật

- Đọc root `.env` bằng parser và chỉ xuất trạng thái có/không của credentials.
- Bỏ khoảng trắng phân nhóm trong App Password đã nhập; giữ nguyên các biến khác.
- Đối chiếu Compose/runtime trước khi chạy; chỉ có sáu biến SMTP thay đổi: host, port, security, username, password và From.
- Chỉ recreate service `app` với `--no-deps`, không rebuild code trong bước nạp credentials này.
- Cấu hình OAuth/JWT/database/C3 và các biến ngoài SMTP giữ nguyên.
- Root `.env` được Git ignore; hai tệp example hiện không chứa SMTP password.

Không in App Password, OAuth secret hoặc verification/reset token trong các bước kiểm tra kết nối, xác thực và gửi lần này. Không bật SMTP debug.

## Bảo toàn dữ liệu và bảo mật

- Fingerprint các user ngoài tài khoản người dùng yêu cầu kiểm thử, auth identities và toàn bộ lịch sử quét cũ giữ nguyên.
- Tài khoản được chỉ định chỉ thay đổi theo thao tác xác minh và reset do chính người dùng thực hiện; ID/role giữ nguyên.
- Không mất bản ghi session cũ. Có một session ngoài tài khoản nhận thử được thu hồi, đối chiếu audit xác nhận đó là thao tác logout thành công từ UI trong lúc chuyển tài khoản, không phải reset session hàng loạt.
- Trước reset không có session active của tài khoản nhận thử để quan sát thu hồi trong lần SMTP thật này. Kiểm thử thu hồi access/refresh token đã PASS trong integration Mailpit trước đó; không suy diễn một ca thực tế có session cũ ở đây.
- Rate limiting giữ nguyên: 20 yêu cầu/phút/IP/action, cooldown 60 giây, tối đa 5 yêu cầu gửi được tiếp nhận/giờ/email; verification và password reset tách namespace.
- Token vẫn lưu hash, có hạn, dùng một lần; không đổi schema hoặc thêm đường tắt kích hoạt tài khoản.
- Không sửa admin, Google Login, C3/model, Extension, Dashboard hoặc API quét. Không tạo lượt quét mới trong kiểm thử này.
- App/Mailpit/Redis/PostgreSQL/C3 đều healthy sau kiểm thử; chỉ app được recreate. Mailpit vẫn chạy để có thể cấu hình kiểm thử riêng sau này.

## File trong bước chuyển Gmail thật

- Root `.env` (được ignore): hoàn tất cấu hình SMTP và chuẩn hóa khoảng trắng App Password, không ghi credentials vào báo cáo.
- `GMAIL_SMTP_LIVE_18000_REPORT.md`: báo cáo kết quả này.
- `GMAIL_SMTP_CONNECTIVITY_18000_REPORT.md`, `GMAIL_SMTP_LOCAL_18000.md`: thêm liên kết đến kết quả mới, giữ phần hướng dẫn/lịch sử trước đó.

Không thay code ứng dụng hoặc migration trong bước này. Các file source/test được chuẩn bị ở những bước trước đã được liệt kê riêng trong báo cáo setup.

Không commit, không push GitHub, không deploy VPS, không xóa database/Redis/volumes hoặc reset admin.

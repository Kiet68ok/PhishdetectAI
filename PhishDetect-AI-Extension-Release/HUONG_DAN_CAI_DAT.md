# Hướng dẫn cài đặt PhishDetect AI Extension

## Cài đặt trên Chrome hoặc Edge

1. Tải file `PhishDetect-AI-Extension.zip` từ Google Drive do nhóm PhishDetect AI cung cấp.
2. Giải nén file ZIP vào một thư mục cố định trên máy. Không xóa thư mục này sau khi cài đặt.
3. Mở Google Chrome (hoặc Microsoft Edge).
4. Truy cập `chrome://extensions` trên Chrome, hoặc `edge://extensions` trên Edge.
5. Bật **Developer mode / Chế độ nhà phát triển** ở góc trên bên phải.
6. Chọn **Load unpacked / Tải tiện ích đã giải nén**.
7. Chọn đúng thư mục `PhishDetect-AI-Extension-Release` vừa giải nén — thư mục này phải chứa file `manifest.json`.
8. Kiểm tra PhishDetect AI xuất hiện trong danh sách Extension. Có thể ghim biểu tượng lên thanh công cụ để mở nhanh.
9. Mở một website hoặc Gmail, bấm biểu tượng PhishDetect AI và bật tính năng quét phù hợp.

## Máy chủ sử dụng

Extension phát hành này kết nối tới máy chủ chính thức:

`https://phishdetectai.duckdns.org`

Bạn **không cần** cài Python, Docker, PostgreSQL, Redis hoặc chạy backend trên máy cá nhân. Extension không lưu API key, mật khẩu, token đăng nhập hay Google Client Secret.

Nếu trước đây bạn từng dùng bản local, Extension sẽ tự thay địa chỉ `localhost`/`127.0.0.1` đã lưu bằng máy chủ chính thức khi mở lại.

## Quyền truy cập và quyền riêng tư

- **Tự động quét URL**: khi bật, Chrome sẽ hỏi quyền truy cập các website HTTP/HTTPS. Quyền này cần thiết để Extension biết URL trang đang mở và hiện cảnh báo ngay trên trang. Extension chỉ cảnh báo, không tự chặn hoặc chuyển hướng bạn.
- **Tự động quét Gmail**: khi bật, Chrome sẽ hỏi quyền truy cập Gmail. Sau khi bạn đồng ý, Extension chỉ gửi tiêu đề, người gửi và phần nội dung đọc được của email **đang mở** tới API PhishDetect để phân tích. Nó không đọc toàn bộ hộp thư, file đính kèm, cookie hay mật khẩu.
- Quét URL tự động loại bỏ query/fragment và bỏ qua đường dẫn có khả năng chứa token. Khi API lỗi, mất Internet hoặc quá thời gian chờ, Extension hiển thị lỗi/không xác định; điều đó **không có nghĩa website an toàn**.

## Kiểm tra kết nối

Trong popup Extension, mở **Kết nối máy chủ** rồi chọn **Kiểm tra kết nối API**. Nếu không kết nối được, kiểm tra Internet và thử lại sau. Không thay địa chỉ máy chủ trong bản phát hành này.

## Khắc phục sự cố

- Sau khi cập nhật thư mục Extension: mở `chrome://extensions` và bấm **Reload / Tải lại** ở PhishDetect AI.
- Nếu không thấy cảnh báo trên trang/Gmail: kiểm tra Extension đang bật, bật tính năng quét tương ứng và chấp nhận hộp thoại cấp quyền Chrome.
- Nếu Gmail đã mở trước khi bật tính năng: tải lại tab Gmail rồi mở email cần kiểm tra.
- Nếu máy chủ trả lỗi hoặc không phản hồi: không nhập thông tin nhạy cảm trên trang/email đó chỉ vì chưa thấy cảnh báo.

## Lưu ý

Đây là tiện ích hỗ trợ cảnh báo phishing, không thay thế việc kiểm tra nguồn gửi, tên miền và nội dung trước khi cung cấp mật khẩu hoặc thông tin nhạy cảm.

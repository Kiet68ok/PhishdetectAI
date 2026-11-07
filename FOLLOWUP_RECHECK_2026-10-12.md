# Kiểm tra bổ sung — 12/10/2026

Tiếp nối [lượt kiểm tra toàn hệ thống 11/10](FULL_SYSTEM_RECHECK_2026-10-11.md), lần này tập trung vào phiên đăng nhập giữa nhiều tab, phản hồi đến muộn và kích hoạt tài khoản. Đã cập nhật Docker app ở http://127.0.0.1:18000. Không thay đổi C3 vendor, model hay ngưỡng.

## Lỗi tái hiện và sửa

### Frontend: phiên cũ ảnh hưởng tab/tài khoản mới

- Trước sửa, đăng xuất ở tab A không làm tab B bỏ giao diện tài khoản cũ. Test trình duyệt tái hiện thất bại.
- Phản hồi refresh đến muộn có thể khôi phục giao diện đăng nhập sau khi token đã bị xóa từ tab khác. Test trình duyệt tái hiện thất bại.
- Thêm đồng bộ `storage` trong AuthContext. Khi token thay đổi, hủy hiệu lực trạng thái phiên cũ, bỏ dữ liệu người dùng cũ và khôi phục tài khoản tương ứng với token mới.
- Mỗi request Axios mang phiên bản phiên nội bộ. Phản hồi/request retry thuộc phiên cũ bị hủy, không ghi lại token hoặc xử lý 401 bằng refresh token của tài khoản mới.
- Promise refresh cũ không được xóa promise mới; logout hoàn tất muộn không được xóa refresh token mới do tab khác lưu.
- Bốn browser regression tests đạt: logout giữa tab; refresh đến muộn; 401 của request cũ sau đổi tài khoản; logout đến muộn sau khi tab khác lưu phiên mới. Phản hồi auth trong các test này là fixture để chủ động điều khiển thứ tự thời gian.

### Backend: xác thực và kích hoạt

- Header Authorization rỗng, thiếu Bearer credential hoặc sai scheme trước đây bị coi là không đăng nhập. Nay trả 401 thay vì âm thầm tạo guest scan; không có header vẫn được quét với tư cách khách.
- Kiểm tra UUID trong token kích hoạt trước khi truy vấn DB, trả 400 nếu claim không hợp lệ.
- Mở lại link kích hoạt không thay thời điểm `email_verified_at` ban đầu. Khóa hàng trong transaction để xử lý các lần kích hoạt đồng thời nhất quán; tài khoản bị vô hiệu hóa vẫn bị từ chối.
- Đồng nhất kiểm tra hết hạn refresh với access session: hết hạn tại đúng thời điểm biên cũng bị từ chối.

**Đây là kích hoạt có thể gọi lại mà không thay đổi trạng thái đã xác thực, chưa phải token single-use theo SRS.** Chưa triển khai SMTP/resend hoặc bảng tiêu thụ token trong lượt này.

## Kiểm chứng thực hiện lần này

| Kiểm tra | Kết quả |
|---|---|
| Backend pytest | **64 passed**, 6 cảnh báo deprecated từ python-jose |
| Audit API PostgreSQL/Redis + C3 thật | **61 checks passed**; gồm 3 lần kích hoạt lại đồng thời và 2 header auth sai mới bổ sung |
| Playwright toàn bộ frontend | **40 passed**, 0 failed, 0 skipped, 0 flaky, khoảng 2,2 phút trên Docker |
| Extension unit | **8 passed** |
| Extension nạp thật trong Chromium | **Đạt**, gọi C3 qua backend, TreeSHAP, settings, URL sai, backend không truy cập được và phản hồi biên mô phỏng |
| Header auth sai qua Docker HTTP thực | **3/3 trả 401** |
| Build frontend | **Đạt** trên Windows; Docker build TypeScript/Vite bản cuối cũng đạt |
| Health | `/health`: 200/ok; `/api/url-engine` và `/api/email-engine`: 200/ready |
| Tính toàn vẹn ATTT | **106/106 tệp khớp SHA-256** |
| Log Docker sau test | Không thấy traceback/lỗi 500 hoặc query token kích hoạt chưa che trong khoảng log kiểm tra |

Các lượt test trung gian đã thất bại như dự kiến để tái hiện lỗi, sau sửa đạt. Không cộng lượt chạy lại thành tổng test độc lập. 15 test C3 wrapper và 19 test PostgreSQL feed của báo cáo trước không được tính là đã chạy lại trong lượt này; model thật được gọi trong audit API và browser tests.

Test account của Playwright được ghi ID/email/username dưới attachment `created-test-account`, không ghi password/token. Đã dọn đúng tài khoản `demo_1791742658033`, các bản ghi liên quan và guest extension scan được theo dõi trong lượt này; không dọn hàng loạt history người dùng. Audit API tự dọn các fixture riêng. Guest preset scan của bài UI có thể vẫn tồn tại như đã nêu trong báo cáo trước.

## Chạy lại phần thay đổi

Trong backend:

```powershell
..\.venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider
..\.venv\Scripts\python.exe tests/audit_release.py
```

Trong frontend, sau khi Docker chạy bản mới:

```powershell
$env:UI_BASE_URL='http://127.0.0.1:18000'
npm.cmd run test:e2e -- tests/session-tabs.spec.ts --reporter=line
```

Các khoảng cách SRS trong báo cáo trước vẫn còn: SMTP/resend/single-use, phạm vi threat-feed, chức năng admin và extension chưa triển khai. Các kết quả trên kiểm chứng luồng phần mềm, không xác nhận mọi URL/email đều được dự đoán đúng, không thay thế kiểm thử tải hoặc kiểm chứng đầy đủ 9.618 email nghiên cứu.

# Kiểm tra lại toàn hệ thống — 11/10/2026

## Kết luận

Các luồng chính được kiểm tra đã chạy thành công với mã hiện tại. Đã build lại Docker app, giữ stack chạy tại **http://127.0.0.1:18000**. PostgreSQL, Redis, app và C3 healthy. Không sửa mã nguồn/model/kết quả gốc ATTT; 106 tệp trong vendor manifest vẫn khớp SHA-256.

Đây là kiểm chứng hoạt động và hồi quy của prototype. Không phải chứng nhận đã đáp ứng toàn bộ SRS, kiểm thử tải sản xuất hay xác minh lại toàn bộ độ chính xác nghiên cứu.

## Những lỗi đã sửa trong lượt này

1. **Access log ghi token kích hoạt:** Uvicorn ghi cả query của `/api/auth/verify-email`. Thêm `app/core/logging.py`, đăng ký trong `app/main.py`, che toàn bộ query trong access log nhưng giữ method/path/status. Không thay đổi request. Kiểm thử LogRecord và request thật qua Docker xác nhận token giả không xuất hiện trong log mới, request sai vẫn trả 400. Bộ lọc không sửa các log đã tồn tại ở những môi trường khác hoặc log của proxy độc lập.
2. **Extension chấp nhận kết quả mâu thuẫn:** chặn nhãn không hợp lệ, nhãn/boolean mâu thuẫn, details dạng array, điểm/ngưỡng C3 không khớp và phản hồi cho URL khác. Hai test mới tái hiện lỗi trước sửa, đạt sau sửa.
3. **Extension làm tròn điểm sát ngưỡng:** thêm số chữ số khi cần, tránh điểm thấp hơn 0,5 bị hiển thị thành 0,5000 như thể bằng ngưỡng. Kiểm tra cả unit và popup thật với phản hồi biên tổng hợp.
4. **Nhãn kết quả extension còn nói “rule score”:** đổi thành “Model score”, hiển thị XGBoost URL model và phạm vi URL signals only. Khóa ô URL khi đang gửi để input không thay đổi trong lúc chờ kết quả.

## Bằng chứng chạy trong lượt này

| Phần | Kết quả | Phạm vi |
|---|---:|---|
| Backend pytest | **61 passed** | Bao gồm auth/session, validation, cache, scan, hợp đồng C3, feed, kết quả nghiên cứu và access-log redaction |
| C3 wrapper pytest | **15 passed** | Hợp đồng API, adapter URL, trạng thái lỗi/timeout; đây là unit/contract tests |
| API với model thật | **56 checks passed** | PostgreSQL/Redis local, C3 thật, cả `c3`/`c3-ft`, URL/cache, email raw/EML, ownership, feedback, admin, evaluate/reproduce |
| API với phản hồi C3 mô phỏng | **31 checks passed** | DB/Redis thật; kiểm tra các hợp đồng/nhánh lỗi, không đo chất lượng model |
| PostgreSQL feed | **19 checks passed** | Matching, version, expiry, rollback, import nguyên tử; fixture rollback, không tải feed mới trong bài test này |
| Frontend production build | **Đạt** | TypeScript + Vite trên Windows; Docker build cũng thành công |
| Playwright frontend | **36 passed** | Chạy trên Docker 18000; luồng tài khoản/scan thực và các bài UI với API fixture, mobile, history, feedback/admin, recovery, in báo cáo |
| Extension logic | **8 passed** | Validation, request, phản hồi lỗi/mâu thuẫn, độ chính xác hiển thị |
| Extension browser audit | **Đạt** | Extension Manifest V3 nạp thật trong Chromium, gọi C3 qua backend thật; thêm tình huống lỗi và điểm sát ngưỡng mô phỏng |
| Toàn vẹn ATTT | **106/106 khớp** | SHA-256 source/artifacts được manifest quản lý |

Không cộng các dòng thành số test độc lập: một số luồng trùng phạm vi, và fixture không phải inference thật. Backend có 6 DeprecationWarning từ `python-jose` dùng `datetime.utcnow`; không có test thất bại. Build ban đầu bị sandbox chặn esbuild; chạy lại với quyền đọc cần thiết đã đạt, không phải lỗi TypeScript.

Các test API riêng tự dọn tài khoản/dữ liệu do chúng tạo. Đã dọn đúng tài khoản `demo_1791735759249` và hai guest scan extension được theo dõi của lượt browser này, cùng cache URL tương ứng. Bài browser guest dùng URL preset vẫn có thể để lại scan vô danh; không xóa hàng loạt history hoặc dữ liệu người dùng. Test feed dùng transaction rollback. Không reset DB/volume, không hiệu chỉnh hoặc huấn luyện lại model.

## Những phần còn thiếu hoặc cần thống nhất

- **Email xác thực:** sender vẫn là stub; demo có nút kích hoạt, chưa có SMTP thật/resend và token single-use theo SRS. Không coi đăng ký production là hoàn thiện.
- **Threat feed và SRS:** mã hiện tại quét URL bằng cache/XGBoost, không tra feed; scheduler đồng bộ feed vẫn hoạt động. SRS UC34–36/BR-04 mô tả feed được dùng trong scan nên chưa khớp. Lượt này không tự thêm feed trở lại hoặc sửa SRS gốc.
- **Extension:** hiện quét thủ công, guest, local API; chưa tự chặn, chưa badge/background monitoring hoặc gắn scan vào tài khoản web. Đã kiểm tra unpacked Chromium; chưa xác nhận mọi bản Chrome/Edge hay quy trình store distribution.
- **Các khoảng cách SRS khác:** report thống kê tổng hợp cho admin, redaction nội dung admin, lọc IP/score, xung đột cập nhật feedback, chính sách xóa scan/feedback và giữ phiên sau đổi mật khẩu vẫn cần xử lý theo [bản đối chiếu SRS](SRS_REVIEW_2026-10-11.md).
- **Kết quả mô hình:** URL standalone là kênh XGBoost học từ email. Trong bài test, URL `example.com` với path synthetic vẫn có thể nhận điểm cao; tích hợp đúng không đồng nghĩa dự đoán luôn đúng. Không thay ngưỡng hay sửa model để làm mẫu demo trông đúng. Các bảo đảm FPR của cascade email không áp dụng tự động cho URL standalone.
- Chưa chạy lại full training, `webapp.verify_deployment` trên 9.618 email, kiểm thử tải 300 người dùng, hay toàn bộ tình huống vận hành Internet. Tái lập bảng từ saved predictions không tương đương chạy lại inference trên toàn tập test.

## Chạy lại

Từ thư mục gốc:

```powershell
docker compose up -d --build
node --test phishdetect-extension/tests/lib.test.mjs
node phishdetect-extension/tests/browser.audit.mjs
```

Trong `phishdetect-backend` (venv gốc đã cài dependency):

```powershell
..\.venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider
..\.venv\Scripts\python.exe tests/audit_release.py
..\.venv\Scripts\python.exe tests/audit_c3_integration.py
..\.venv\Scripts\python.exe tests/audit_threat_feeds.py
```

Các audit Python yêu cầu DB/Redis local và `.env` backend trỏ đúng C3; không dùng chúng với DB production. Trong `c3-service`: `..\.venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider`.

Trong `phishdetect-frontend`:

```powershell
npm.cmd run build
$env:UI_BASE_URL='http://127.0.0.1:18000'
npm.cmd run test:e2e -- --reporter=line
```

Ảnh frontend: `phishdetect-frontend/test-results/`. Ảnh extension thật: `test-results/extension-audit/real-model-result.png`. Các ảnh có model revision `fixture` là dữ liệu tổng hợp để kiểm tra hiển thị, không dùng làm bằng chứng chất lượng mô hình.

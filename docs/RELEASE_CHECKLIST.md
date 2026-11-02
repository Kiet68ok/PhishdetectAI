# Kiểm tra trước khi phát hành

Đây là hướng dẫn cho lần phát hành tiếp theo, không phải chứng nhận đã deploy.

## Phạm vi Git

- Fetch và so sánh branch với remote trước khi commit/push; dừng khi lịch sử phân kỳ hoặc có nguy cơ mất thay đổi đồng đội.
- Chỉ stage danh sách file được duyệt. Kiểm tra cả `git diff` và `git diff --cached`; không dùng `git add .` một cách mù quáng.
- Include source frontend, backend, Extension, wrapper KTPM, dependency lockfile, Dockerfile/config mẫu và tài liệu dùng được trên máy mới.
- Exclude `.env` thật, `runtime.env`, private key, credentials, database dumps, `vendor`, model weights, dataset, build output, môi trường Python/Node và test artifacts.
- Báo cáo audit/tài liệu cá nhân nằm local không mặc nhiên là tài liệu cần publish. Không đưa mã nguồn hoặc trọng số ATTT lên GitHub nếu chưa có quyền công bố.
- Kiểm tra attribution của tác giả và nội dung commit hiện có; không sửa lịch sử hay force push.
- Xác nhận của chủ repository là bước cuối trước stage/commit/push. Chuẩn bị source không có nghĩa đã push hoặc deploy.

## Kiểm thử không dùng dịch vụ thật

Tại frontend, `npm ci` chuẩn bị dependency khi cần trên máy mới; `npm run build` kiểm tra TypeScript và bundle. Có thể đổi thư mục output Vite sang `test-results/release/dist` để không thay bản build local đang được sử dụng.

Backend: `python -B -m unittest discover -s tests -p "test_*.py" -q` chạy các test mock. Không chạy những script tên `audit_*.py` trong lượt kiểm tra an toàn: chúng có thể dùng PostgreSQL, Redis và model thật. Khi chạy suite, nên đặt URL DB/Redis/C3 vào endpoint thử nghiệm không sử dụng và chặn kết nối ngoài process.

Extension: từ root chạy `node --test phishdetect-extension/tests/lib.test.mjs phishdetect-extension/tests/service-worker.test.mjs`. `node phishdetect-extension/tests/popup.browser.mjs` dùng browser riêng và Chrome API mock; không chứng minh quyền thật hoặc Gmail DOM thật hoạt động.

Wrapper C3: unit test với dependency mock, `python -B -m unittest discover -s tests -q` tại `c3-service`. Không nạp vendor/model hoặc chạy `validate_runtime.py` trong lượt chuẩn bị này.

Production Compose: cung cấp biến fixture trong process, dùng `docker compose --env-file .env.production.example -f compose.production.yaml config --quiet`; không in config chứa secret thật. Kiểm tra stack local cũng bằng `config --quiet`, không `up`, `down`, restart hoặc build image khi chưa được duyệt.

## Các điều kiện còn phải hoàn tất

- Gửi email kích hoạt production; registration phải được test trọn luồng.
- Migration có version, backup, thử restore và rollback schema.
- Hỗ trợ HTTPS API cho Extension theo một thay đổi được duyệt riêng, bao gồm quyền truy cập và consent.
- Thống nhất diễn giải giới hạn URL channel; không thay đổi score/model/ngưỡng để làm kết quả đẹp hơn.
- Kiểm tra guard của trạng thái URL popup, nhãn Header và metadata cache theo audit tích hợp.
- Kiểm thử Chrome/Gmail thật, timeout, tải đồng thời và replay fixture C3 được bàn giao.
- Cấu hình DNS/TLS, hạn chế cổng public, secrets, monitoring, lưu trữ/retention và quyền truy cập dữ liệu email.
- Pin release images và lưu manifest artifacts riêng để đối chiếu được môi trường đang chạy.

Xem [hướng dẫn Ubuntu và rollback](DEPLOYMENT.md). Không chuyển `ENV=production` thành demo để che việc thiếu SMTP và không vô hiệu hóa xác thực để xử lý lỗi kết nối.

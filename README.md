# PhishDetect AI

Đồ án SE: web và extension quét phishing, tích hợp bộ C3-Phish của nhóm ATTT. React/TypeScript → FastAPI → PostgreSQL/Redis; model chạy trong service Python riêng.

## Chạy demo đầy đủ trên máy local

Clone repository, dùng Docker Engine/Compose v2 hoặc Docker Desktop và chuẩn bị bộ C3 được bàn giao **riêng**. GitHub không chứa `vendor`, trọng số hoặc database. Xem [chuẩn bị artifacts](docs/DEPLOYMENT.md#3-c3-nguyên-bản-và-cách-cung-cấp-riêng).

Trên clone mới, sao chép `.env.local.example` thành `.env` **chỉ khi `.env` chưa tồn tại**, rồi thay các placeholder DB/JWT bằng giá trị riêng; admin/C3 key là tùy chọn cho demo local. Không ghi đè `.env` hoặc đổi mật khẩu của database đang có dữ liệu. Môi trường dev có mẫu riêng tại `phishdetect-backend/.env.example`.

Mở Docker Desktop, tại thư mục này chạy: 

```powershell
docker compose up --build -d
docker compose ps
```

Mở **http://127.0.0.1:18000**. Model được lấy từ `c3-service/vendor`, mount chỉ đọc. Khi chuyển máy, chuẩn bị vendor theo hướng dẫn artifacts; không tải model thay thế.

Khi stack đang chạy, xem PostgreSQL của bản Compose chính tại **http://127.0.0.1:8082**. Trang này kết nối cùng volume `phishdetect_demo_data` và chỉ mở trên máy local. Môi trường dev riêng dùng database khác và viewer ở cổng 8081.

Đăng ký → nhận thư tại **Mailpit** → mở liên kết → **Xác minh email** → đăng nhập. Mailpit của stack chính mở tại **http://127.0.0.1:18026** và chỉ dùng cho local; SMTP acceptance ở đây không phải email đã gửi tới Gmail thật. Root Docker và môi trường dev 5173/8000 dùng hai database riêng.

Tài khoản admin đã có luôn được giữ nguyên khi nâng cấp schema. Không đặt `ADMIN_EMAIL`/`ADMIN_PASSWORD` để tạo lại hay thay mật khẩu một admin đã tồn tại. Google Login chỉ bật sau khi thêm callback `http://127.0.0.1:18000/api/auth/google/callback` trên Google Cloud và điền credentials vào root `.env` bị Git bỏ qua. Xem [báo cáo auth local](AUTH_MAIN_LOCAL_18000_REPORT.md).

## Tài liệu

- [Chuẩn bị Ubuntu, cấu hình môi trường, backup và rollback](docs/DEPLOYMENT.md)
- [Kiểm tra trước khi phát hành và các giới hạn còn lại](docs/RELEASE_CHECKLIST.md)
- [Runtime C3, luồng dự đoán và kiểm chứng model](c3-service/README.md)
- [Chạy backend](phishdetect-backend/README.md) · [Chạy frontend](phishdetect-frontend/README.md)
- [Cài extension Chrome/Edge thủ công](phishdetect-extension/README.md)

Quét URL dùng learner XGBoost kênh URL: mọi URL cache miss được suy luận và giải thích bằng TreeSHAP; URL cache hit tái sử dụng kết quả model/TreeSHAP đã lưu. Threat-feed sync vẫn có trong backend nhưng không nằm trong đường quét URL. Email dùng C3-Casc/C3-FT-Casc với ngưỡng gốc. Không huấn luyện lại, đổi trọng số hoặc chỉnh kết quả nghiên cứu ATTT. Điểm URL chưa được hiệu chuẩn cho bài toán URL độc lập.

## Chuẩn bị server — chưa triển khai

`compose.production.yaml`, `.env.production.example` và `deploy/Caddyfile` là cấu hình **riêng** cho lần triển khai Ubuntu sau này. Không ghép chúng vào `compose.yaml` local. Các biến secret bắt buộc được để trống trong mẫu để cấu hình dừng khi chưa điền.

Frontend được build trong Dockerfile và gọi `/api` cùng origin với backend. C3 chạy riêng, nạp artifacts chỉ đọc; PostgreSQL/Redis/C3 không có cổng public trong cấu hình server. Chưa chạy stack production, chưa cấp chứng chỉ HTTPS và chưa kiểm thử trên VPS.

Trước khi mở cho người dùng thật cần hoàn thiện gửi email kích hoạt, migration/restore database và hỗ trợ HTTPS endpoint cho Extension. Hiện Extension vẫn chỉ kết nối localhost; điểm URL là tín hiệu từ learner huấn luyện trên nhãn email. Không xem demo hoặc test mock là chứng nhận production.

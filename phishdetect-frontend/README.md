# PhishDetect frontend

React 18 + TypeScript + Vite + Tailwind. Giao diện có dashboard, quét URL/email compose/raw/EML, kết quả C3 và giải thích, lịch sử, feedback, hồ sơ, admin và Model Lab.

## Chạy nhanh toàn hệ thống

Tại thư mục gốc `phishdetect`:

```powershell
docker compose up --build -d
```

Mở **http://127.0.0.1:18000**. Không cần chạy thêm npm/uvicorn ở chế độ này.

## Chạy frontend khi phát triển

Cần Node.js `20.19+` hoặc `22.12+`, backend ở cổng 8000 và C3 ở cổng 8001; xem [README backend](../phishdetect-backend/README.md). Mức tối thiểu này tương thích với Vite 7.

Tại `phishdetect-frontend`:

```powershell
npm ci
npm run dev
```

Mở **http://localhost:5173**. Để `VITE_API_BASE_URL=` trống để Vite proxy `/api` sang backend. Nếu backend đổi cổng, đặt `VITE_API_PROXY_TARGET=http://127.0.0.1:18080` trong frontend `.env` và khởi động lại Vite. C3 key không nằm ở frontend.

## Luồng demo

1. Đăng ký → nhận email qua SMTP/Mailpit → mở liên kết → xác minh → đăng nhập. Với Docker local chính, xem thư tại **http://127.0.0.1:18026**. Email chỉ nằm trong Mailpit trừ khi cấu hình SMTP khác.
2. Quét URL hoặc email; tab **Overview** hiển thị verdict, điểm, phương pháp, phiên bản và ngưỡng/hai tầng C3.
3. Tab **Evidence** hiển thị URL TreeSHAP ngay cả cho guest ở kết quả vừa quét; lịch sử và endpoint giải thích bản ghi đã lưu vẫn cần quyền owner/admin. Email evidence chỉ dành cho người đã đăng nhập. Tab **Submitted content** giữ nội dung đã quét.
4. Gửi feedback kèm comment; theo dõi trạng thái trong My Feedback.
5. History lọc từ khóa, loại, verdict, ngày; xem chi tiết và xóa từng/nhiều scan.
6. **Print / Save PDF** xuất cả tổng quan, bằng chứng và nội dung đã quét trên nền trắng, dù đang mở tab nào.
7. Admin xem thống kê toàn bộ 24 giờ, global history, feedback, audit và Model Lab.
8. Extension được cài thủ công từ `phishdetect-extension`; hướng dẫn ở trang Extension.

Điểm model không được trình bày như xác suất đã hiệu chuẩn. C3 lỗi không tự chuyển sang kết quả safe hoặc heuristic. Kết quả nghiên cứu lưu sẵn trong Model Lab có nhãn nguồn rõ ràng; không dùng chúng làm độ chính xác của một URL vừa quét.

## Kiểm thử

```powershell
npm run build
npm run test:e2e
```

Playwright dùng Microsoft Edge đã cài trên Windows. Vite/backend/C3 cần chạy cho luồng tài khoản và model thật trong `demo.spec.ts`. Những bài còn lại dùng fixture để kiểm tra giao diện, lỗi, mobile và PDF; không phải phép đo accuracy. Luồng browser thật tạo tài khoản `demo.<timestamp>@example.com` trong DB local.

Trang admin được tải riêng khi truy cập để giảm JavaScript của trang chính. Xem [checklist phát hành](../docs/RELEASE_CHECKLIST.md) và [hướng dẫn server](../docs/DEPLOYMENT.md).

## Build cho server sau này

Dockerfile gốc chạy `npm ci` và `npm run build`, rồi backend phục vụ `frontend_dist`. `VITE_API_BASE_URL` được thay lúc build; cấu hình cùng origin hiện tại dùng chuỗi trống, không đưa C3 key/JWT secret vào biến `VITE_*`. Khi chỉ kiểm tra build, có thể chạy `npm run build -- --outDir test-results/release/dist` để không thay `dist` đang dùng. Chưa deploy production từ cấu hình mới.

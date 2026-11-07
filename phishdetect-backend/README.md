# PhishDetect backend

FastAPI quản lý tài khoản/JWT, phân quyền user/admin, quét URL/email, lịch sử, giải thích và feedback. PostgreSQL lưu nghiệp vụ; Redis lưu cache URL và rate limit; model chạy riêng trong `c3-service`.

URL mặc định: **C3 XGBoost URL channel** cho cache miss; cache hit tái sử dụng score/TreeSHAP đã lưu. Đường quét URL không truy vấn threat feed. Email mặc định: **C3-FT-Casc**, có thể chọn C3-Casc. Điểm URL dùng ngưỡng ứng dụng 0,5, không phải xác suất đã hiệu chuẩn hoặc ngưỡng conformal của email.

## Chạy cả hệ thống

Tại thư mục gốc `phishdetect`:

```powershell
docker compose up --build -d
docker compose ps
```

Mở **http://127.0.0.1:18000**, Swagger **http://127.0.0.1:18000/docs**. Dữ liệu của stack này nằm trong volume riêng, khác dữ liệu môi trường dev ở cổng 8000.

## Chạy backend khi phát triển trên Windows

Terminal tại `phishdetect-backend`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
# Chỉ tạo .env nếu chưa có; giữ nguyên cấu hình cá nhân hiện có.
if (!(Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d
python -m uvicorn app.main:app --reload --port 8000
```

Terminal khác tại thư mục gốc:

```powershell
docker compose -f c3-service\compose.yml up --build -d
```

`.env` backend cần:

```dotenv
EMAIL_PROVIDER=c3
URL_PROVIDER=c3_url
C3_BASE_URL=http://127.0.0.1:8001
C3_MODEL=c3-ft
C3_MODEL_REVISION=seed0-v2
```

Mật khẩu DB/Redis/JWT giữ trong `.env`. C3 API key chỉ nằm ở backend, không đặt vào React. Thiếu hoặc mất kết nối model được báo rõ ràng; không có heuristic fallback.

Nếu cổng 8000 gặp WinError 10013, chọn cổng trống, ví dụ `--port 18080`, rồi đặt `VITE_API_PROXY_TARGET=http://127.0.0.1:18080` trong frontend `.env` và khởi động lại Vite. Không cần dừng tiến trình khác hoặc tắt firewall.

## Tài khoản

Đăng ký → nhận email xác minh → mở liên kết → **Xác minh email** → đăng nhập. Stack Docker local chính dùng Mailpit tại **http://127.0.0.1:18026**; đây là hộp thư kiểm thử, không phải gửi Gmail thật. Source không trả token kích hoạt qua API và không có cơ chế kích hoạt demo.

Schema auth của stack local chính đã được migration bằng Alembic revision `20261103_02` sau backup/restore kiểm chứng. Không chạy migration hoặc copy dữ liệu giữa 18000 và 18010 tùy tiện. Xem [báo cáo 18000](../AUTH_MAIN_LOCAL_18000_REPORT.md) trước khi vận hành lại hoặc triển khai nơi khác.

Tạo admin local bằng `python init_db.py --seed-admin <email> <password>` với thông tin bạn chọn. Tài khoản đã có không bị đổi mật khẩu bởi script. Với root Compose, dùng các biến `ADMIN_EMAIL`, `ADMIN_PASSWORD` trong root `.env` trước khi khởi động app.

JWT access ở RAM frontend; refresh token có session trong DB. Logout thu hồi session. Đổi mật khẩu hiện giữ phiên đang dùng nếu cung cấp refresh token đó, thu hồi các phiên khác. Mật khẩu mới tối đa 72 byte UTF-8 vì bcrypt.

## API chính

| Nhóm | Endpoint |
|---|---|
| Auth | `/api/auth/register`, `POST verify-email`, `resend-verification`, `login`, `refresh`, `logout`, `me`, `change-password` |
| Trạng thái | `/health`, `/api/url-engine`, `/api/email-engine` |
| Scan | `POST /api/check-url`, `/api/check-email`, `/api/check-email-eml`, `/api/v1/scan` |
| Kết quả | `GET /api/scan/{id}`, `/api/explain/{id}`: owner hoặc admin |
| History | `/api/history`: phân trang, type, verdict, keyword, date; xóa từng/nhiều bản ghi |
| Feedback | `/api/feedback`, `/api/feedback/mine`; admin duyệt trạng thái/note |
| Admin | `/api/admin/stats`, `scan-history`, `audit-logs` |
| Model Lab | `/api/admin/c3/info`, `evaluate`, `reproduce`, `published-results`, `published-files/{id}` |

Snapshot quyết định/giải thích được lưu trong DB; xem lại không chạy model mới. Kết quả quét URL hiện tại trả score và các TreeSHAP factor để guest cũng xem được; đọc lịch sử và endpoint giải thích scan đã lưu vẫn cần quyền owner/admin. Redis lỗi cho phép quét tiếp theo UC32; DB lỗi kết nối trả 503. Model timeout trả 504, model bận/mất kết nối trả 503.

PhishTank gửi yêu cầu với User-Agent nhận diện PhishDetect. Không có `PHISHTANK_API_KEY`, hệ thống dùng public JSON feed bị giới hạn lượt tải; khi cấu hình key, hệ thống dùng endpoint tải `.json.bz2` chính thức của PhishTank. Không ghi API key vào log.

## Kiểm tra

Threat-feed sync là subsystem còn lại trong backend, không tham gia endpoint quét URL. Sync dùng chuẩn hóa v2: host không phân biệt hoa/thường, HTTP/HTTPS theo chính sách chung của feed; path/query/fragment và slash cuối giữ nguyên. Hash cũ không được dùng vì không khôi phục được chữ hoa/thường đã mất. Lần khởi động sau nâng cấp sẽ tải lại từng nguồn, giữ các hàng cũ để kiểm tra, chỉ thay snapshot hoạt động khi tải/ghi thành công. Nếu nguồn lỗi, xem log `phishdetect.threat_feed`. Đồng bộ mỗi 12 giờ, lỗi thử lại sau 1 giờ; scheduler kiểm tra lịch mỗi phút.

```powershell
python -m unittest discover -s tests -q
python tests/audit_c3_integration.py
python tests/audit_release.py
python tests/audit_threat_feeds.py
```

`audit_c3_integration.py`: DB/Redis thật, phản hồi C3 fixture. `audit_release.py`: cả DB/Redis và **model thật**, kiểm tra hai model email, URL, cache, raw/EML, ghi đồng thời, quyền truy cập, feedback và Model Lab; tự dọn đúng dữ liệu nó tạo. Các audit này chỉ chấp nhận DB localhost.

`audit_threat_feeds.py`: PostgreSQL thật với dữ liệu feed tổng hợp; kiểm tra nhập lỗi giữa transaction, giữ snapshot trước, case/slash, version và expiry. Chỉ schema additive được giữ; toàn bộ dữ liệu fixture rollback. Script không tải feed thực tế và không truy cập các website độc hại.

Xem [chuẩn bị server, artifacts và rollback](../docs/DEPLOYMENT.md) và [checklist phát hành](../docs/RELEASE_CHECKLIST.md). Không dùng `docker compose down -v` nếu muốn giữ dữ liệu.

## Phạm vi production hiện tại

Schema cũ vẫn bootstrap trong `app/core/database.py`. Bảng `email_verification_tokens` được quản lý riêng bằng Alembic revision `20261103_01`, không tự tạo khi startup. Chỉ chạy migration sau khi được duyệt cho đúng database. Email dùng SMTP, token ngẫu nhiên lưu hash và dùng một lần; chưa cấu hình nhà cung cấp production. Xem [hướng dẫn test/rollback](../AUTH_EMAIL_LOCAL.md). Các script audit cũ còn dùng token demo không phù hợp với hợp đồng auth mới; dùng bộ test email riêng trong hướng dẫn.

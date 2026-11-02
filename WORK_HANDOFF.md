# Ghi chú bàn giao công việc PhishDetect

Cập nhật mới nhất: 12/10/2026

Lượt 12/10: xem `FOLLOWUP_RECHECK_2026-10-12.md`. Sửa đồng bộ phiên giữa tab, ngăn refresh/401/logout cũ ảnh hưởng phiên mới; thêm 4 Playwright tests nhiều tab. Backend từ chối Authorization sai thay vì guest, validate UUID kích hoạt, bảo toàn email_verified_at khi kích hoạt lại với row lock. Đây vẫn là activation idempotent, chưa single-use/SMTP. Đạt 64 backend unit, 61 API model thật, 40 Playwright toàn frontend, 8 extension unit và unpacked Chromium audit. Docker app đã build/chạy bản mới ở 18000; health/model ready; 106 vendor hashes khớp. Đã dọn đúng account demo và guest extension scan được theo dõi. C3 wrapper/feed unit không chạy lại do không đổi; các số 15/19 bên dưới là lượt trước.

Lượt chạy lại toàn hệ thống mới nhất: xem `FULL_SYSTEM_RECHECK_2026-10-11.md`. Đạt 61 backend unit, 15 C3 unit, 56 API model thật, 31 API fixture, 19 PostgreSQL feed, 36 Playwright và 8 extension unit; đã nạp extension thật trong Chromium và quét qua Docker/C3. Sửa extension kiểm tra kết quả mâu thuẫn/sai URL, hiển thị điểm sát ngưỡng, nhãn Model score; thêm browser audit. Sửa Uvicorn access log che query/token kích hoạt, kiểm chứng bằng request thật sau rebuild Docker app. 106 hash vendor khớp. Root stack chạy healthy tại 18000. Mã URL scanner hiện không tra threat feed (scheduler vẫn sync), đừng khôi phục luồng feed chỉ vì ghi chú lịch sử bên dưới. Các khoảng cách SRS/SMTP/extension scope vẫn còn; không khẳng định đồ án hoàn tất toàn bộ yêu cầu. Đã dọn tài khoản demo và hai scan extension được theo dõi của lượt browser này.

Ngày 11/10: hoàn tất blacklist normalization v2 (giữ case/path/query/slash), migration additive hai bảng feed, import theo savepoint và batch 500, loại expired/unverified/offline, retirement chỉ sau refresh thành công. Lịch riêng từng nguồn 12h/retry 1h, kiểm tra mỗi phút. Đã đạt 57 backend unit, 19 PostgreSQL feed checks (rollback fixtures), chạy lại 56 API model thật và 9 Playwright trên Docker 18000; 106 hash ATTT vẫn khớp. Root Docker đã nhập 300 OpenPhish + 66.800 PhishTank v2 trước thay đổi mới nhất. Điều tra PhishTank Windows: request thẳng với User-Agent nhận HTTP 200 ở một lần thử, nhưng sync thật qua httpx vẫn nhận HTTP 404 từ CDN; chưa xác nhận được sync mới sau sửa. Code hiện gửi User-Agent theo hướng dẫn PhishTank, dùng URL `.json.bz2` theo đường dẫn khi có API key, đọc cả JSON thường và bzip2; lỗi tải vẫn giữ snapshot cũ và retry sau 1h. Đạt 11 unit test feed và 19 PostgreSQL checks. Rebuild root Docker sau thay đổi gần nhất: app healthy tại 18000, `/health` và hai model engine đều trả 200/ready. Lần sync v2 thành công gần nhất trong Docker là 19:14; chưa tới lượt đồng bộ tiếp theo. Không cần lặp toàn bộ các kiểm tra UI cũ. Nội dung bên dưới là lịch sử, mục normalization còn thiếu bên dưới đã được xử lý.

Lượt hoàn thiện web mới nhất: kết quả full width với 3 tab, biểu đồ ngưỡng/điểm, hai tầng email và evidence có dấu; responsive 360–1440 px, keyboard tabs, in đầy đủ các tab. Đã sửa điểm snapshot history/admin, consistency cache, username control chars, history URL filters/race/pagination, admin save/clear note không đổi status, profile/feedback mobile. 49 unit backend + 56 API thật + 35 Playwright + 5 extension tests đạt; 106 hash ATTT còn nguyên. Docker app đã build/cập nhật ở 18000, model ready và luồng browser thật đạt. Có thêm kiểm tra PDF sau sửa nền in/giải thích đóng mở. Source và artifacts ATTT không đổi. Xem báo cáo dự án cho giới hạn còn lại, gồm normalization blacklist cần migration/refresh riêng. Các số liệu 41/48/23 trong đoạn cũ bên dưới là lượt trước.

Đã đọc toàn bộ 37 trang `srs/c3phish_vi.pdf` và lưu `C3_PAPER_REVIEW_2026-10-10.md`. Số liệu nghiên cứu trong PDF không phải số đo của URL scanner. Không chạy lại full training. Bộ test inference 64 record là lượt trước, chưa thay bằng kiểm chứng 9.618 record.

Lần rà soát mới đã sửa cache URL v5 (giữ nguyên chuỗi input), xung đột đăng ký/feedback đồng thời, validation URL/mật khẩu, 503/504, comment feedback, báo cáo scan, aggregate admin 24h, bộ lọc global history và lazy-load admin. Xem [PROJECT_REVIEW_2026-10-10.md](./PROJECT_REVIEW_2026-10-10.md) cho trạng thái hiện hành. 41 backend unit, 15 C3 unit, 31 API fixture, 48 API model thật, 23 Playwright đã đạt. Đối chiếu riêng 64 test rows: p_stage1 sai khác 0, main/strict cùng khớp 64/64; 106 hash ATTT giữ nguyên. Root Docker đã được build lại, đang chạy healthy ở 18000. Các ghi chú 09/10 bên dưới là lịch sử; không chạy lại toàn bộ công việc đã hoàn thành hoặc reset worktree.

## Mục tiêu tiếp tục

Tiếp tục tích hợp và kiểm chứng bộ C3-Phish của thầy với PhishDetect sau khi phiên Codex trước bị ngắt do hết token. Người dùng muốn đưa file lớn từ máy cá nhân vào dự án bằng đường dẫn local, không cần tải file lên chat.

## Trạng thái hiện tại

- Dự án đã có phần tích hợp C3 riêng: `c3-service/` và adapter của backend `phishdetect-backend/app/services/c3_service.py`.
- PhishDetect gọi C3 qua API; không nạp model/pickle trực tiếp trong backend ứng dụng.
- Hướng dẫn chi tiết luồng tích hợp, cấu hình, giới hạn và các kiểm thử đã ghi trong [C3_INTEGRATION.md](./C3_INTEGRATION.md).
- C3 chạy độc lập qua Docker Compose ở cổng `8001`; cấu hình nằm trong `c3-service/compose.yml`.
- `c3-service/prepare_vendor.py` nhận ZIP local và chỉ nhập các source/artifact cần thiết. Script không ghi đè file đích nếu khác nội dung; manifest ghi SHA-256.
- Đã tìm thấy archive tại `C:\Users\dotha\OneDrive\Desktop\srs\C3Phish_experiment_v2.zip` (12,077,096,538 bytes).
- So sánh 106 tệp được manifest quản lý giữa archive và `c3-service/vendor/`: SHA-256 khớp toàn bộ, không thiếu hoặc sai kích thước. Hash bốn trọng số chính cũng khớp với manifest. Không cần giải nén lại hoặc tạo thêm bản sao.
- Đã chạy `c3-service` trong Docker; `/api/health` báo `ok`, nạp engine thật trong khoảng 23.6 giây. `/api/info` xác nhận cả `c3-ft` và `c3`; dự đoán email tổng hợp thành công với cả hai (khoảng 986 ms và 30 ms trong lần smoke test) và URL endpoint trả kết quả cùng TreeSHAP.
- `c3-service/tests`: 15/15 unit/API contract tests đạt.
- `.env` backend đã tồn tại; giữ nguyên cấu hình hiện có và chỉ thêm `EMAIL_PROVIDER=c3`, `URL_PROVIDER=c3_url`, `C3_BASE_URL=http://127.0.0.1:8001`, `C3_MODEL_REVISION=seed0-v2`. Không cần C3 API key với cấu hình local hiện tại.
- PostgreSQL/Redis và backend đang chạy local. `/health`, `/api/email-engine` và `/api/url-engine` trả trạng thái khỏe/ready.
- Đã kiểm tra trực tiếp trên giao diện với model thật: URL, email compose, raw email và EML đều quét thành công; giao diện hiển thị Connected và kết quả cascade của C3.
- Đã kiểm tra API với tài khoản tạm: đăng ký/kích hoạt/đăng nhập, quét email C3, lịch sử/giải thích theo quyền sở hữu, gửi/list feedback, chặn feedback trùng (409) và xóa scan (204) đều hoạt động.
- Đã kiểm tra Model Lab qua backend thật với tài khoản admin tạm: `/info` trả hai model; `/evaluate` xử lý CSV synthetic 1 dòng; `/reproduce?task=main` trả 5 seeds, 12 hàng và 5 tệp nguồn có hash.
- Các tài khoản thử, scan được gắn marker, CSV/EML tạm đều đã được dọn. Những kiểm tra này xác nhận luồng tích hợp, không phải đánh giá chính thức độ chính xác hoặc bảo đảm FPR.
- Đã thêm `compose.yaml` ở thư mục gốc để chạy web/API, PostgreSQL, Redis và C3 cùng nhau tại `127.0.0.1:18000`; kiểm tra config, build cả hai image, khởi chạy toàn stack và chạy đăng ký → quét C3 → history/explanation → feedback → xóa scan thành công. C3 Docker build context không gửi artifacts model lớn; artifacts vẫn mount read-only. Image web/API chạy non-root.
- Đã chạy 5/5 contract tests của browser extension. `DEMO_GUIDE.md` có hướng dẫn riêng cho full Docker demo và chế độ phát triển từng service.
- Worktree hiện có nhiều thay đổi và file chưa commit. Không reset, dọn, hoặc ghi đè các thay đổi đó khi tiếp tục. Đọc `git status` trước khi sửa.
- Archive chứa `.venv`, `c3phish`, `data`, `logs`, `models`, `results`, `webapp` và các file chạy/huấn luyện. Chỉ các runtime/artifact cần thiết được lưu trong `c3-service/vendor`; không nhập `.venv/` hay `logs/`.

## Việc tiếp theo

1. Chạy full-stack demo tại thư mục gốc bằng `docker compose up --build -d`; xem log bằng `docker compose logs -f app c3`. Trang web/API ở `http://127.0.0.1:18000`. `docker compose down` giữ dữ liệu trong volume; không thêm `-v` trừ khi muốn xóa DB demo.
2. Stack full Compose được kiểm thử và sau đó cần dừng để tránh chạy trùng với các dịch vụ dev hiện có. Các dịch vụ dev `5173`/`8000`/`8001` vẫn tách riêng.
3. `webapp.verify_deployment` chưa chạy. Chỉ chạy riêng nếu cần xác minh các tuyên bố nghiên cứu; các smoke/integration tests hiện tại không chứng minh độ chính xác tổng quát.
3. Đối chiếu các mục SRS chưa thuộc tích hợp C3 trước khi coi toàn dự án là hoàn tất; xem [DEMO_READINESS_2026-10-06.md](./DEMO_READINESS_2026-10-06.md).

## Cấu hình chạy local đã ghi nhận

- Khởi động PhishDetect backend và frontend theo [DEMO_GUIDE.md](./DEMO_GUIDE.md).
- Khởi động C3 độc lập từ thư mục gốc dự án:

  ```powershell
  docker compose -f c3-service\compose.yml up --build -d
  ```

- Backend PhishDetect cần trỏ `C3_BASE_URL` đến dịch vụ C3 có thể truy cập và có `C3_API_KEY` khớp nếu dịch vụ bật xác thực. Không đưa API key vào frontend.
- Email và URL chỉ dùng C3; khi model chưa kết nối, ứng dụng báo trạng thái chưa sẵn sàng thay vì trả kết quả heuristic.

## Bằng chứng và giới hạn

`C3_INTEGRATION.md` ghi kết quả tests, UI smoke và luồng admin thật qua API PhishDetect. Không diễn giải một vài đầu vào tổng hợp thành độ chính xác, bảo đảm FPR tổng quát hoặc production readiness. Quy trình `webapp.verify_deployment` và toàn bộ SRS chưa được xác minh trong phiên này.

Không cần người dùng gửi lại archive. Không yêu cầu hoặc ghi vào ghi chú mật khẩu, API key hay token.

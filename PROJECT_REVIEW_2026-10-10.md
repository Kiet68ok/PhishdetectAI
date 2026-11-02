# Kiểm tra toàn dự án PhishDetect — 10/10/2026

Cập nhật tiếp ngày 11/10/2026: hoàn tất sửa đối chiếu và migration threat feed; kiểm thử lại API thật và bản web Docker.

## Kết luận và phạm vi

Đã rà source frontend/backend, wrapper C3, extension, cấu hình Docker và tài liệu hiện hành; sửa các lỗi dưới đây và kiểm thử luồng nghiệp vụ chính. Bộ ATTT giữ nguyên: 106 tệp trong manifest đều khớp SHA-256. Model thật đã được nạp, chạy URL/email và đối chiếu mẫu test có sẵn.

Đây là bản demo tích hợp phục vụ đồ án SE. Chưa được phép suy ra rằng toàn bộ 41 use case của SRS, độ chính xác trên dữ liệu mới, load test hoặc production deployment đều hoàn tất.

## Những điểm đã sửa trong lần kiểm tra này

Lượt hoàn thiện giao diện sau khi đọc `c3phish_vi.pdf`: kết quả chiếm đủ chiều rộng, chia **Overview / Evidence / Submitted content**, có biểu đồ điểm và ngưỡng, hai tầng email, thanh đóng góp âm/dương, tên feature dễ đọc, feedback và Print / Save PDF. Đã xem ảnh ở 360, 390, 768 và 1440 px. Tab hỗ trợ phím mũi tên/Home/End; nội dung email/URL dài vẫn nằm trong khung. PDF gồm cả các tab đang ẩn và phần giải thích cần thiết.

| Vấn đề | Thay đổi |
|---|---|
| Threat feed viết thường path/query, bỏ slash cuối và gộp URL khác nhau | Chuẩn hóa v2 giữ nguyên các phần phân biệt URL; namespace hash riêng, nâng schema có thể chạy lại; nhập lại từ nguồn thay vì sửa dữ liệu đã mất chữ hoa/thường |
| Feed tải lỗi có thể để lại dữ liệu ghi dở hoặc tiếp tục chặn URL đã rút khỏi nguồn | Import theo transaction/savepoint; chỉ thay snapshot sau khi kiểm tra thành công; bỏ qua bản ghi hết hạn; loại URL không hợp lệ/trùng lặp |
| Hai nguồn dùng chung mốc lịch và chưa theo chu kỳ SRS | Theo dõi riêng từng nguồn: đồng bộ sau 12 giờ, thử lại sau 1 giờ; kiểm tra lịch mỗi phút, khởi động lại không tải lại nguồn vừa thành công |
| Điểm model trong lịch sử bị cột Numeric làm tròn | Dùng độ chính xác gốc trong decision snapshot cho detail/history/admin, không chạy lại model hoặc đổi schema |
| Điểm URL sát ngưỡng làm tròn trông như bằng ngưỡng | Đánh dấu điểm tổng quan là xấp xỉ; phần so sánh hiện thêm chữ số để không đảo ý nghĩa verdict |
| Summary cache có thể lệch snapshot | Kiểm tra score/verdict/risk/revision; dựng response từ snapshot hợp lệ |
| Admin không lưu/xóa ghi chú nếu giữ nguyên trạng thái feedback | Thêm Save note; phân biệt trường bị bỏ qua với trường rỗng/null; kiểm thử lưu, giữ và xóa ghi chú |
| History mất bộ lọc khi vào detail/quay lại hoặc reload | Giữ bộ lọc và trang trong URL; không áp dụng nội dung đang gõ khi phân trang; bỏ phản hồi tải cũ |
| Xóa hàng cuối trang làm history trống dù vẫn còn dữ liệu | Tự quay về trang còn tồn tại sau khi xóa |
| Feedback/profile có nội dung dài tràn màn hình | Ngắt dòng nội dung dài, nhãn form rõ, refresh phục hồi lỗi |
| Username chứa null/control character có thể lỗi DB | Chặn từ validation trước khi ghi database |
| Cache bỏ fragment/canonicalize URL dù model dùng chuỗi gốc | Cache v5 theo đúng input, provider, model revision và endpoint; không dùng lại snapshot của URL khác |
| Cache hỏng hoặc Redis ngừng hoạt động | Bỏ cache không hợp lệ, quét trực tiếp; fallback rate limit theo UC32 và ghi log sự cố |
| Model bận/timeout bị gộp thành lỗi 502 | Giữ 503/504 với thông báo có thể thử lại, không sinh kết quả thay thế |
| URL credentials, port 0, host/control characters không hợp lệ | Chặn trước DB và model bằng validation thống nhất |
| Đăng ký đồng thời có thể lỗi 500 | Bắt xung đột unique, rollback và trả 409 |
| Gửi feedback đồng thời có thể tạo bản trùng | Khóa hàng scan trong transaction; chỉ một submission thành công |
| Mật khẩu mới dài bị bcrypt cắt ngầm | Giới hạn 72 byte UTF-8; vẫn giữ khả năng đăng nhập hash cũ |
| Lỗi kết nối DB thiếu thông báo có ích | Các lỗi kết nối được xử lý thành 503, không lộ chi tiết nội bộ |
| Token kích hoạt xuất hiện trong log | Không ghi activation credential vào log; demo dùng link trên giao diện |
| UI feedback chỉ gửi một nút | Thêm comment, giới hạn 2.000 ký tự, reset trạng thái khi đổi scan |
| Báo cáo kết quả thiếu nội dung email vừa quét / nội dung bị lặp | Trả snapshot input, dùng một vùng nội dung trên màn hình và bản in |
| Thống kê admin chỉ chart 100 scan và bỏ nhãn malicious trong tỷ lệ nguy hại | Aggregate toàn bộ 24 giờ; phân biệt phishing URL và malicious email |
| Global history thiếu bộ lọc | Thêm keyword, nguồn web/extension, user UUID, ngày; kiểm tra khoảng ngày |
| Extension còn nhãn SOON và bỏ mất ghi chú model | Cập nhật LOCAL, dùng đúng note từ API; giữ quét thủ công |
| Bundle trang chính lớn | Lazy-load admin; build tách trang chính và biểu đồ quản trị |
| Hướng dẫn và test còn nói heuristic/chưa có extension | Cập nhật README, cấu hình mẫu và luồng browser theo provider thực tế |

## Bằng chứng kiểm chứng

| Kiểm tra | Kết quả | Ý nghĩa |
|---|---|---|
| Backend unit/regression | 57/57 đạt | Validation, lỗi upstream/DB/Redis, auth, snapshot, feed matching và lịch sync |
| `audit_threat_feeds.py` | 19 PostgreSQL checks đạt | Chữ hoa/thường, slash, phiên bản cũ, hết hạn, import lỗi/rollback và phục hồi; toàn bộ fixture được rollback |
| Wrapper C3 | 15/15 đạt | Lifespan nạp một lần, CORS/auth, URL validation, queue/timeout |
| C3 fixture integration | 31 API checks đạt | PostgreSQL/Redis thật, response model tổng hợp |
| `audit_release.py` | 56 API checks đạt | Model thật: URL/cache, hai model email, raw/EML, concurrency, quyền, feedback/admin note, điểm lịch sử |
| Đối chiếu model với saved test rows | 64/64 khớp cả mức main/strict; sai khác p_stage1 = 0 | 64 hàng được chọn cách đều; không phải nghiên cứu accuracy mới |
| Hash ATTT | 106/106 khớp | Source/model/results nguyên nội dung |
| Tái lập bảng main và verified | 5 seeds mỗi tác vụ, mọi hàng khớp | Tính lại metrics từ prediction artifacts, không retrain |
| Extension | 5 Node tests + popup DOM smoke đạt | Chrome API được stub trong DOM smoke; chưa chứng minh mọi permission flow của trình duyệt |
| Frontend production build | Đạt, không còn chunk vượt 500 kB | Trang chính khoảng 337 kB, admin khoảng 436 kB trước gzip |
| Playwright | 35/35 đạt | Có luồng tài khoản/model thật; thêm tab/keyboard/PDF, điểm sát ngưỡng, filter/history, ghi chú admin và mobile |
| Docker local | Build lại thành công; app/PostgreSQL/Redis/C3 healthy | `/health` trả ok, cả URL/email engine ready tại 18000 |
| Luồng browser trên image Docker mới | 1/1 đạt | Đăng ký/kích hoạt, URL/email thật, cache, feedback, history, đổi mật khẩu và logout tại 18000 |
| Kiểm tra Docker tiếp ngày 11/10 | 9/9 Playwright đạt | Luồng tài khoản/model thật và các kiểm tra tab, PDF, responsive, điểm sát ngưỡng, feedback; đây là tập con chạy lại, không cộng thành 44 bài độc lập |

Screenshots/PDF nằm trong `phishdetect-frontend/test-results/`; báo cáo model riêng ở `c3-service/runtime-reports/validation-2026-10-10.json`. Playwright có thể dọn thư mục test-results khi bắt đầu lượt chạy mới.

`audit_release.py` dùng database localhost, tạo tài khoản riêng rồi dọn đúng các hàng của nó. Browser test thật tạo tài khoản `demo.<timestamp>@example.com`; không dùng suite này trên DB production. Các API tests khác sử dụng fixture được ghi rõ, không được gộp thành bằng chứng accuracy.

## Đối chiếu phần SE hiện có

| Nhóm yêu cầu | Trạng thái |
|---|---|
| Đăng ký/kích hoạt/login/logout/refresh, role user/admin | Demo hoạt động; SMTP production còn thiếu |
| URL/email scan, input validation, lỗi phụ thuộc | Đã tích hợp thật; URL-only chưa có calibration riêng |
| Hiển thị kết quả, giải thích và version | Có; giải thích đúng phạm vi tầng/kênh, không gọi toàn bộ là SHAP DistilBERT |
| History/detail, lọc ngày, xóa từng/nhiều | Có; ownership được kiểm tra phía server |
| Feedback/comment, admin review/status/note | Có; chặn trùng khi gửi đồng thời |
| PDF | Có Print / Save PDF cho kết quả/chi tiết; không phải dịch vụ PDF server độc lập |
| Extension | Có popup quét URL thủ công; chưa tự quét navigation, badge, tự chặn trang, session/feedback tích hợp |
| Admin stats/history/audit/Model Lab | Có dữ liệu thật và bảng/figure gốc; chưa monitoring CPU/RAM/connections và cảnh báo realtime |
| Threat-feed sync | Đã sửa lịch 12 giờ/retry 1 giờ, migration v2 và thay snapshot nguyên tử; availability vẫn phụ thuộc mạng/key |
| Deployment | Docker local hoàn chỉnh; chưa load test, SMTP production, backup/restore rehearsal hoặc public deployment |

Các khác biệt SRS còn cần chốt: đổi mật khẩu hiện giữ phiên đang dùng; feedback list chưa phân trang; retention policy/migrations production chưa đầy đủ. History filters đã lưu trong URL ở lượt sửa mới này. Không tự bỏ các yêu cầu còn thiếu khỏi báo cáo bảo vệ. Các audit ngày 01/10 và 06/10 là lịch sử, đã có nhiều mục được hoàn thiện sau đó.

Đã xử lý dữ liệu feed ngày 11/10: giữ bản ghi cũ dưới phiên bản v1 để kiểm tra, không dùng các hash đã mất thông tin để kết luận URL. Khi tải lại thành công, dữ liệu v2 thay snapshot hoạt động của từng nguồn và bản ghi v1 được đánh dấu không hoạt động. Chính sách sẵn có coi HTTP/HTTPS cùng authority/path là cùng mục feed được giữ nguyên; path/query/fragment và slash cuối không còn bị gộp. Cache model vẫn theo chuỗi đầu vào nguyên bản.

Docker tại 18000 đã nhập thành công **300 OpenPhish + 66.800 PhishTank v2** trong lần kiểm tra. Đây là số URL hợp lệ sau lọc/trùng, không phải số scan hoặc thước đo accuracy. Môi trường development Windows 8000 dùng DB riêng. Request HTTP trực tiếp tới public feed với User-Agent PhishTank được một lần HTTP 200, nhưng lần gọi thật qua httpx tiếp tục nhận HTTP 404 từ CDN; chưa xác nhận refresh v2 thành công trên DB dev. Backend hiện gửi User-Agent, dùng endpoint nén theo tài liệu khi có API key, hỗ trợ JSON thường và bzip2; khi nguồn trả lỗi, snapshot cũ được giữ và retry sau 1 giờ. Unit tests feed 11/11, audit PostgreSQL 19/19. Docker app được build lại, `/health` trả 200 và hai engine C3 báo ready; lần import feed thành công gần nhất vẫn là 300 OpenPhish + 66.800 PhishTank v2. Không sao chép DB giữa hai môi trường để che lỗi nguồn tải.

## Chạy lại

```powershell
# Từ thư mục gốc
docker compose up --build -d
docker compose ps
```

Web/API: **http://127.0.0.1:18000**. Xem [README](README.md) và [DEMO_GUIDE](DEMO_GUIDE.md) để chạy development ở 5173/8000/8001. Model được mount chỉ đọc. Không reset dữ liệu hoặc xóa Docker volume trong lần rà soát này.

# Đối chiếu SRS hiện tại với PhishDetect — 11/10/2026

**Kết luận:** bản SRS v2.0 đã mô tả đúng kiến trúc và phần lớn luồng chính của prototype, nhưng **chưa khớp hoàn toàn với implementation**. Một số use case được đánh dấu “Implemented” vẫn chứa hành vi chưa có; có mâu thuẫn giữa các mục trong chính SRS. Chưa nên dùng nguyên bản để khẳng định toàn bộ yêu cầu đã hoàn thành.

Tài liệu được đọc: `C:\Users\dotha\OneDrive\Desktop\srs\SRS.docx`, 4.532.941 byte, bản đề ngày 10/10/2026. SHA-256: `83a7870f1b201320cc91c508ec6896b57b7c2b7f25ed67174ef0a60db3f89340`.

Đã đọc nội dung 64 bảng, UC01–UC42, các phần FR/NFR/phụ lục, xem 17 hình nội dung gồm kiến trúc, use case, luồng, ERD và giao diện. Tệp trích xuất nằm tại [full-text.txt](test-results/srs-review-2026-10-11/full-text.txt); `[Bxxxx]` là chỉ mục khối XML để tra cứu, **không phải số trang Word**. Lượt này đối chiếu source và bằng chứng đã ghi nhận; không chạy lại toàn bộ E2E/load test, không sửa SRS gốc, không sửa code hay bộ ATTT.

Một yêu cầu chưa có trong code **không tự động là yêu cầu sai**. Nếu thầy đã duyệt yêu cầu đó, cần giữ yêu cầu và ghi “chưa đáp ứng” để triển khai tiếp. Chỉ chỉnh phạm vi nghiệm thu khi nhóm/thầy thống nhất. Những câu tự mâu thuẫn hoặc mô tả sai hiện trạng cần sửa dù chọn hướng nào.

## 1. Những phần đang đúng hướng

- React/TypeScript → FastAPI → PostgreSQL/Redis, gọi C3 qua service riêng; phân chia phần SE và nghiên cứu ATTT rõ.
- URL scanner hiện dùng cache và learner XGBoost: cache miss chạy model, cache hit tái sử dụng model output/TreeSHAP; không truy vấn threat feed. Backend vẫn đồng bộ feed nhưng subsystem đó tách khỏi scan URL. Email dùng `c3`/`c3-ft`, Compose/Raw/.eml, cascade và ba vùng safe/suspicious/malicious.
- Phân biệt điểm URL chưa hiệu chuẩn với chính sách conformal của email; không coi giải thích tầng 1 là SHAP toàn DistilBERT/cascade.
- Có JWT gắn session có thể thu hồi, ownership/admin authorization, history, feedback, thông báo lỗi upstream và snapshot kết quả.
- Có Print / Save PDF cho **từng scan**; Model Lab có info/evaluate/reproduce, không huấn luyện lại hoặc đổi ngưỡng ATTT.
- Phạm vi local/staging, SMTP chưa hoàn thiện, extension thủ công và chưa tự chặn trang đã được nói rõ ở phần tổng quan.
- NFR không lấy kết quả nghiên cứu làm bằng chứng đã đạt production uptime/300 người dùng đồng thời. Cần giữ cách phân biệt này.

## 2. Các điểm cần chốt trước khi báo cáo hoàn thành

| Mã | Vị trí SRS | Nội dung lệch hoặc mâu thuẫn | Implementation và cách xử lý |
|---|---|---|---|
| S01 | UC01, UC42 | Mô tả token kích hoạt **single-use/one-time**, được tiêu thụ; UC01 còn hứa resend có chống lạm dụng. | Token là JWT hết hạn sau 24 giờ, không có bản ghi/token nonce đánh dấu đã dùng. `verify_email` chấp nhận cả tài khoản pending và active; chưa có resend endpoint; sender chỉ là stub. Ghi đúng demo activation hiện có hoặc triển khai single-use/resend trước khi đánh dấu đạt. |
| S02 | UC05 | Postconditions, bước 9–10 và Other Information đều bắt xóa phiên/đăng nhập lại sau đổi mật khẩu. | Frontend gửi `keep_refresh_token`; backend giữ phiên tương ứng, thu hồi các phiên khác. Đây là quyết định hành vi cần thống nhất, không thể đồng thời mô tả cả hai. |
| S03 | UC14 và §4.5 | UC14 dặn không cascade xóa feedback chưa xử lý, nhưng §4.5 nói demo xóa cả explanations và feedback. | DB hiện `ON DELETE CASCADE`, không kiểm tra trạng thái feedback trước khi xóa scan. Chọn chính sách nhất quán và cập nhật cả UC, data design, test. Xóa scan của người khác trả **404**, không phải 403 như UC14. |
| S04 | UC17; hình 5 | Description nói kết quả popup, nhưng Trigger/Preconditions/Postconditions vẫn nói service worker và badge trên icon. | Manifest chỉ có popup; chưa khai báo service worker, chưa gọi API đặt badge. Popup result đã có, badge toolbar chưa có. Cần tách/đổi tên phạm vi UC17, hoặc ghi badge là yêu cầu chưa đáp ứng. |
| S05 | UC21; hình 3 và 5 | Mô tả người dùng bấm deep-link trong extension để mở `/scan/:id`, trạng thái “Limited demo / conditional”. | Popup chưa có nút/link này. Extension gửi request không kèm account token (`credentials: omit`, không Authorization), tạo guest scan; đăng nhập web sau đó không biến scan đó thành của mình. UC21 từ extension **chưa triển khai**, không chỉ là có điều kiện. |
| S06 | UC29; hình 4; FR-REPORT | Ghi đã có Export System Report tại dashboard, in aggregates/admin report. | `AdminPage` không có nút export/print thống kê tổng hợp. `window.print()` nằm trong `ScanResultPanel`, admin có thể mở và in từng scan được phép xem. Cần định nghĩa UC29 là in từng scan, hoặc giữ yêu cầu report tổng hợp ở trạng thái chưa có. |
| S07 | UC23, UC30 | UC23 Description phủ nhận CPU/RAM monitoring, nhưng Postconditions lại hứa CPU/RAM realtime. UC30 mô tả Audit Log có thật nhưng đánh dấu toàn bộ “Planned”. | Admin có aggregate scan/latency/cache/feedback và Audit Log; chưa có giám sát phần cứng, uptime/alert realtime. Tách “xem audit events đã có” khỏi “giám sát hiệu năng chưa có”. |
| S08 | UC25 | Mô tả lọc theo client IP và prediction score, ví dụ `client_ip=...`. | API/UI hiện lọc theo type, verdict, user UUID, source, keyword, thời gian và phân trang; chưa có bộ lọc IP/score. Cập nhật danh sách hoặc bổ sung tính năng theo phạm vi đã duyệt. |
| S09 | UC26 | Hứa redaction nội dung email mặc định, linked feedback và cả “token configurations”. | Endpoint admin trả `input_data` đầy đủ; UI có “Full input data”, không có bước che/mở dữ liệu nhạy cảm. Detail không trả danh sách feedback đi kèm. Không nên hứa xem token trong chi tiết scan. Đây là điểm privacy cần mô tả chính xác. |
| S10 | UC28 | Hứa kiểm tra allowed next status và từ chối stale record/conflict thay vì ghi đè. | Code kiểm tra enum rồi ghi status/note; chưa có version/If-Match hoặc so sánh updated_at, chưa có bảng transition bắt buộc. Hai admin có thể ghi đè thay đổi nhau. Mark phần xử lý xung đột chưa có nếu giữ yêu cầu. |
| S11 | UC32; NFR-REL-01 | Redis lỗi vẫn giữ safety controls/temporary restriction; tăng counter và expiry “atomically”. | Redis lỗi hiện ghi cảnh báo rồi cho scan tiếp, không có quota IP dự phòng. `INCR` và `EXPIRE` là hai lệnh riêng. Cần mô tả fail-open local một cách rõ ràng hoặc triển khai fallback/atomic operation đã yêu cầu. Queue của C3 không thay thế quota API theo IP. |
| S12 | UC34–35 | Normal Flow yêu cầu xóa/invalidate safe cache sau import feed. | Feed import/scheduler vẫn tồn tại, nhưng URL scan không truy vấn indicators; đây là khoảng cách với các use case UC34–35 cần được xác nhận với thầy. Không xóa Redis cache khi sync. |
| S13 | UC41 | Mỗi sự kiện có request ID; audit vừa ở DB vừa ở file; retention và append-only được trình bày như đã có đầy đủ. | Có bảng và helper audit, nhưng call sites chưa truyền request ID; chưa thấy cơ chế correlation ID, retention job, file audit chuyên dụng hoặc DB enforcement append-only. Có lời gọi audit cho các event auth/feedback/history; không suy ra mọi request/exception hoặc thao tác Model Lab đều được audit đầy đủ. |

Bằng chứng source cho các mục trên:

- S01–S02: [auth.py](phishdetect-backend/app/api/routes/auth.py), các hàm `register`, `verify_email`, `change_password`; [security.py](phishdetect-backend/app/core/security.py); [email.py](phishdetect-backend/app/core/email.py); [ProfilePage.tsx](phishdetect-frontend/src/pages/ProfilePage.tsx).
- S03: [history.py](phishdetect-backend/app/api/routes/history.py), `delete_scan`/`bulk_delete_scans`; [models/feedback.py](phishdetect-backend/app/models/feedback.py), FK `scan_id`.
- S04–S05: [manifest.json](phishdetect-extension/manifest.json), [popup.html](phishdetect-extension/popup.html), [popup.js](phishdetect-extension/popup.js), [lib.mjs](phishdetect-extension/lib.mjs), `requestScan`.
- S06–S09: [AdminPage.tsx](phishdetect-frontend/src/pages/AdminPage.tsx); [admin.py](phishdetect-backend/app/api/routes/admin.py), `list_global_scan_history`/`get_global_scan_detail`; [ScanResultPanel.tsx](phishdetect-frontend/src/components/ScanResultPanel.tsx).
- S10: [routes/feedback.py](phishdetect-backend/app/api/routes/feedback.py), `update_feedback_status` và [schemas/feedback.py](phishdetect-backend/app/schemas/feedback.py).
- S11: [rate_limit.py](phishdetect-backend/app/api/rate_limit.py), [cache_service.py](phishdetect-backend/app/services/cache_service.py), `check_rate_limit`.
- S12: [threat_feed_service.py](phishdetect-backend/app/services/threat_feed_service.py), [scan.py](phishdetect-backend/app/api/routes/scan.py), `check_url`.
- S13: [audit_service.py](phishdetect-backend/app/services/audit_service.py), [models/audit.py](phishdetect-backend/app/models/audit.py), các call sites `write_audit_log`.

## 3. Các chỉnh sửa chi tiết, hình và traceability

| Vị trí | Nhận xét / đề xuất |
|---|---|
| §1.4, UC06/08, §5.3 | UI/enum hỗ trợ suspicious, nhưng **URL C3 thật hiện trả safe hoặc phishing** theo ngưỡng 0,5; suspicious có thể từ demo/history. Email C3 thật mới có cả ba vùng. Nên ghi rõ theo provider. |
| UC02 và NFR-SEC-02 | “Short-lived” chưa có định lượng; config access JWT mặc định **24 giờ**, refresh session 30 ngày. Trường hợp trình duyệt chặn localStorage chưa có thông báo riêng như UC02 hứa. |
| UC03 | Lỗi gọi logout đang bị catch và xóa local session; UI chưa báo rằng chưa xác nhận được thu hồi server như alternative flow quy định. |
| UC04 | Access JWT hết hạn có luồng tự refresh trước; không phải cứ gặp 401 là lập tức hiện “Session expired” rồi logout. |
| UC10 | UI là nút feedback theo verdict với comment tùy chọn; chưa có modal/dropdown lựa chọn loại như flow. Comment trống là null/không gửi, không tự chèn “No comment provided”. Feedback được lưu để admin xem; không tự đưa vào training dataset. |
| UC11 | Endpoint thật: `GET /api/feedback/mine`, không phải `/api/feedback/my-reports`. |
| UC13 | Query thật: `scan_type`, `result_label`, `keyword`, `start_date`, `end_date`; ví dụ `type/result/q` sai hợp đồng API. |
| UC15 | In bằng CSS/browser, không có canvas render/export timeout như exception mô tả. Print dialog không bảo đảm tự tải PDF nếu người dùng hủy hoặc chọn máy in. |
| UC18 | Không cần đã có kết quả trước khi mở popup. Extension hiện không yêu cầu user đăng nhập, nên actor nên là người dùng trình duyệt/guest, không mặc định registered account. |
| UC22 | Route web `/admin`; stats `GET /api/admin/stats`, không phải `/admin/dashboard` và `/api/stats`. §4.3 nói endpoint ví dụ không thay được tính nhất quán của các flow cụ thể. |
| UC31/FR-URL-01 | Nên yêu cầu validate trước inference/lưu scan thay vì trước **mọi** DB operation: authentication dependency có thể đọc session trong DB. Không tự chuẩn hóa chuỗi model khác pipeline gốc. |
| UC37–38 | URL learner dùng input gốc, không canonicalize thay chuỗi trước model. Email early-exit hợp lệ có thể không tạo transformer token; Postconditions UC38 không nên luôn đòi token ID arrays. |
| UC39 | Câu exception “explicit fallback source” dễ mâu thuẫn BR-06. Chỉ demo provider được chọn trước mới chạy luật; lỗi C3 không tự đổi provider. |
| UC40 | Tên “Asynchronous XAI Generation” quá rộng: đường C3 thật nhận và lưu explanation trong request; background task chủ yếu ở đường demo. Đổi thành lưu/truy xuất explanation snapshot, ghi nhánh async riêng nếu giữ tên cũ. |
| §2.3, §7 | `FR-ADM-05` được dẫn chiếu nhưng không có định nghĩa mang đúng mã; Model Lab lại xuất hiện dưới `FR-C3-LAB`. `EXT1` trong hình cũng chưa có requirement riêng trong inventory. Dùng mã nhất quán và thêm tiêu chí nghiệm thu tương ứng. |
| §6 NFR | PER-01/02 yêu cầu báo cáo p50/p95/throughput nhưng chưa chốt workload, hardware và mức pass/fail. Giữ trạng thái chưa nghiệm thu; không tự điền con số hoặc dùng test chức năng thay load test. |
| §7.1 | Số 41 unit / 48 API / 23 Playwright là mốc cũ. Project review đã ghi mốc 57 / 56 / 35; có test feed chạy riêng sau đó. Chốt một nhật ký kiểm thử có ngày/phạm vi cho bản nộp, không cộng số các lần rerun hoặc subset. |

### Sơ đồ và ERD

- **Hình 1:** hai ô C3 email và XGBoost URL là hai chức năng của cùng service C3 hiện tại; nên đặt trong một boundary hoặc ghi rõ để không hiểu là hai deployment độc lập.
- **Hình 3, 5:** UC21 được vẽ như một chức năng sử dụng được nhưng popup hiện chưa hỗ trợ. Nếu giữ phần tương lai, dùng chú thích/phân biệt trạng thái.
- **Hình 4:** UC29 chưa có report tổng hợp; UC30 trong hình là Audit Log đã có nhưng bảng UC30 lại nói Planned/System Performance Audit. Cần thống nhất tên và trạng thái.
- **Hình 6:** caption gọi “sequence”, nhưng hình là flowchart và thiếu nhánh nối `feed hit → persist`, `cache hit → persist`. Cần vẽ rõ hit/miss, tránh thể hiện mọi lượt đều đi qua model.
- **Hình 7:** thiếu nhánh early-exit đi thẳng tới quyết định; thêm điều kiện chạy tầng 2, gồm trường hợp cờ main bật và cần kiểm tra strict. Hiện chỉ ghi chữ “if required” nhưng mũi tên duy nhất vẫn đi qua DistilBERT.
- **Hình 8:** thêm guard `role=admin` ở nhánh từ authenticated portal sang Admin Center; không phải mọi user đăng nhập đều vào admin.
- **Hình 9:** đã chú thích logical baseline nên không phải khẳng định sai physical schema; tuy nhiên để bảo vệ DB hiện tại nên xuất lại từ ORM/schema thật. Ví dụ: `users.email` hình là varchar(320), code 255; `scan_history.model_version` hình 100, code 50; `threat_indicators.external_id` hình 255, code 100; `audit_logs.resource_id` hình UUID, code varchar(100). Hai bảng feed hiện còn có `normalization_version`; enum names và một số độ dài khác cũng chưa đồng bộ. Kiểm tra lại cardinality và nullability khi xuất ERD.

### Ảnh minh họa

- **Hình 12 / §5.3:** caption “URL model result and explanations”, nhưng ảnh hiện rõ `Demo rule engine`, `mock-heuristic-v0.1-url`, điểm demo 0,4500 và trạng thái guest. Nên thay bằng ảnh URL C3 thật đã đăng nhập và tab Evidence, hoặc ghi rõ đây chỉ là chế độ luật demo.
- **Hình 13 / §5.4:** dùng `c3:c3:fixture`; dùng được để minh họa UI nhưng cần nhãn dữ liệu test ngay dưới hình, không làm bằng chứng chạy model thật.
- **Hình 15 / §5.6:** banner “Research fixture is unavailable”, bảng synthetic hai email nhưng FP/FN 1/2 và các metric không thể dùng như kết quả đánh giá thật. §5 có cảnh báo chung về dữ liệu mô phỏng là đúng; vẫn nên thay ảnh này bằng lần chạy Model Lab thật hoặc chú thích riêng nổi bật.
- **Hình 16 / §5.7:** ảnh trang email nhưng kết quả là URL demo (`mock-heuristic-v0.1-url`); hợp để stress-test bố cục, chưa hợp để minh họa đúng nghiệp vụ email. Nên chụp lại cùng loại input/result.
- Một số ảnh toàn trang có header cố định nằm cắt giữa nội dung. Nên chụp trạng thái ổn định, chọn vùng vừa trang hoặc chia ảnh để chữ/biểu đồ dễ đọc.

## 4. Ma trận ngắn toàn bộ use case

“Khớp luồng chính” không có nghĩa mọi câu ngoại lệ trong SRS đã được kiểm thử. Các khác biệt ở mục 2–3 vẫn phải được xử lý.

| UC | Đánh giá theo code hiện tại |
|---|---|
| 01 | Đăng ký demo có; single-use/resend/provider thực chưa đạt mô tả. |
| 02 | Login/refresh/role có; storage-error flow và tuổi token cần chỉnh. |
| 03 | Logout/revoke có khi API hoạt động; thiếu cảnh báo khi revoke không xác nhận. |
| 04 | Profile có; ngoại lệ hết hạn token cần mô tả theo refresh. |
| 05 | Có đổi mật khẩu, nhưng chính sách giữ phiên khác SRS. |
| 06 | Khớp luồng URL chính; phân biệt output theo provider. |
| 07 | Khớp luồng C3 email Compose/Raw/EML chính. |
| 08 | Có kết quả/phương thức/score/provenance; lỗi không sinh verdict giả. |
| 09 | Có explanation theo quyền; phạm vi giải thích cần giữ đúng. |
| 10 | Có feedback/comment/chặn trùng; UI/giá trị comment trống khác flow. |
| 11 | Có xem trạng thái; sửa tên endpoint. |
| 12 | Có lịch sử riêng, phân trang và chi tiết. |
| 13 | Có filter/search; sửa tên query API. |
| 14 | Có xóa từng/nhiều; policy feedback và 404 lệch SRS. |
| 15 | Có Print / Save PDF từng scan; sửa exception canvas/tự download. |
| 16 | Chưa có; SRS đã đánh dấu tương lai phù hợp. |
| 17 | Có nhãn popup; chưa có badge icon/service worker. |
| 18 | Có popup scan thủ công, không cần account; sửa precondition đã có kết quả. |
| 19 | Chưa có; SRS đã đánh dấu tương lai phù hợp. |
| 20 | Chưa có; SRS đã đánh dấu tương lai phù hợp. |
| 21 | Chưa có luồng deep-link từ extension có quyền sở hữu. |
| 22 | Có admin overview/charts; sửa route/API. |
| 23 | Có thống kê scan; không có CPU/RAM realtime. |
| 24 | Có global history và detail; IP nằm trong detail. |
| 25 | Có nhiều filter; chưa có IP/score filter như mô tả. |
| 26 | Có detail/admin authorization; chưa có redaction/linked feedback như flow. |
| 27 | Có feedback list và status filter. |
| 28 | Có status/note/audit; chưa có optimistic concurrency/transition policy như mô tả. |
| 29 | Admin in được từng scan; report tổng hợp chưa có. |
| 30 | Audit Log có; performance monitoring chưa có. Cần tách rõ. |
| 31 | Có validation; tránh mô tả normalization làm đổi input pipeline. |
| 32 | Có quota khi Redis khỏe; fallback/atomic expiry khác mô tả. |
| 33 | Có cache input/version/snapshot và fallback live inference. |
| 34 | Có scheduler/import PhishTank; cache precedence khác bước xóa cache. |
| 35 | Có scheduler/import OpenPhish; cache precedence khác bước xóa cache. |
| 36 | Feed matching/hash v2 đã có trong subsystem nhưng không được gọi trong URL scanner theo kiến trúc mới; UC36 cần được đánh dấu chưa tích hợp vào URL scan hoặc xác nhận phạm vi với thầy. |
| 37 | Có trích xuất kênh URL từ artifacts gốc; không thay input bằng canonical string. |
| 38 | Có preprocessing đa kênh; transformer token không bắt buộc khi early-exit. |
| 39 | Có C3 thật và demo provider rõ; không tự fallback khi model lỗi. |
| 40 | Có lưu/truy xuất snapshot; không phải toàn bộ XAI chạy async. |
| 41 | Có audit DB cho các sự kiện đã gọi helper; request ID/retention/file audit chưa đủ. |
| 42 | Có kích hoạt demo có hạn; token chưa single-use, chưa resend/SMTP thật. |

## 5. Cách chốt bản SRS dùng cho báo cáo

1. Chốt các quyết định nghiệp vụ: giữ hay thu hồi phiên hiện tại sau đổi mật khẩu; xóa/giữ feedback khi xóa scan; admin có xem nguyên văn email hay cần redaction; phạm vi badge/deep-link/PDF admin.
2. Sửa các mâu thuẫn nội bộ, tên API, trạng thái UC và liên kết mã FR. Đánh dấu riêng phần đã có, chưa có, hoặc ngoài nghiệm thu **đã được duyệt**.
3. Đồng bộ ERD và thay các ảnh demo/fixture dễ gây hiểu sai bằng bằng chứng tương ứng; ghi provider/model/kiểu dữ liệu của từng ảnh.
4. Lập acceptance test cho từng yêu cầu còn giữ. Đưa kết quả test chức năng, NFR chưa đo và kết quả nghiên cứu vào các nhóm bằng chứng riêng.

Bản SRS này có thể dùng làm nền để hoàn thiện báo cáo SE. Những chỗ lệch chủ yếu cần được chốt và chỉnh chính xác; không cần viết lại toàn bộ tài liệu hoặc thay đổi model ATTT để chạy theo mô tả cũ.

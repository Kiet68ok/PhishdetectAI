# Kiểm chứng và sửa tích hợp C3 — 29/10/2026

Đợt sửa giai đoạn C đã hoàn tất trong phạm vi được duyệt. Đầu ra sau sửa khớp mã/model gốc trên các bộ đối chiếu dưới đây. Kết luận này xác nhận tính nhất quán tích hợp; không phải kết luận về độ chính xác của mô hình trên mọi website/email thực tế.

Không sửa `vendor/`, ZIP ATTT, trọng số, ngưỡng, `.env` hay secret. Không chạy Compose build/down, không flush Redis, không ghi lượt quét vào hai DB đang sử dụng. Các thay đổi có sẵn của người dùng được giữ nguyên.

**Các vấn đề đã xử lý**

| Mã | Phân loại / mức độ | Bằng chứng và thay đổi | Kiểm chứng sau sửa |
|---|---|---|---|
| C3-001 | Lỗi tích hợp / High | Cache trước đây chỉ biết revision, chưa biết artifact/ngưỡng thực tế. C3 trả `inference_fingerprint` từ booster đang nạp, mã tiền xử lý, phiên bản thư viện, wrapper, revision và ngưỡng. Backend kiểm metadata hiện tại trước mỗi cache hit. Extension kiểm định danh trước khi tái sử dụng kết quả URL. | Unit test thay artifact/threshold/revision; Redis tạm thật bỏ qua cache khi mỗi giá trị thay đổi. Metadata thiếu hoặc không truy cập được không làm hiển thị kết quả cache cũ. |
| C3-002 | Biến đổi đầu vào / Medium | `URL.href` từng tự chuẩn hóa chuỗi. `sanitizeAutoUrl` nay bỏ riêng query/fragment nhưng giữ nguyên hoa/thường, escaping và dấu `/` gốc. Popup/overlay giải thích điểm áp dụng cho URL đã xử lý. | Unit test giữ nguyên dạng URL; so sánh model thật xác nhận query/fragment có thể làm đổi nhãn. Thông báo redaction vẫn đúng khi dùng cache. |
| C3-003 | Thiếu đầu vào Gmail / High | Đọc `innerText` làm mất đích của liên kết. Nội dung gửi đi nay giữ văn bản, bố cục cơ bản và `href` HTTP(S), bỏ quote, thành phần ẩn, hình theo dõi và event handler. Theo dõi cả thay đổi thuộc tính `href`/`email`. | Browser test thay riêng `href` tạo lượt phân tích mới; parser gốc nhận đủ URL/anchor. Không tự tạo header/MIME. |
| C3-004 | Giao diện gây hiểu nhầm / Low | Đổi tên preset “Email bình thường” thành “Ví dụ email hóa đơn”, giữ nguyên dữ liệu. | Nhãn zone 2 / score `0.9883720907378158` của mẫu invoice được giữ đúng theo Engine gốc. |
| C3-005 | Thiếu mock kiểm thử / Low | Bổ sung mock `chrome.permissions.onAdded` để kiểm thử service worker chạy được với API sự kiện đang dùng. | Toàn bộ 25 bài Node đạt. |
| C3-006 | Giới hạn mô hình / Medium | Kênh URL học bằng nhãn email, không phải xác suất phishing của website đã hiệu chuẩn; ngưỡng URL không phải ngưỡng conformal email. Ghi rõ ngay trong phần kết luận URL. | Kiểm thử web bằng DTO thật thấy cảnh báo, điểm và nhãn vẫn giữ nguyên. Không sửa threshold 0.5. |
| C3-007 | Giới hạn đầu vào / Medium | Form/Gmail không có header/MIME gốc; thêm thông báo tại form, kết quả email, popup và overlay; khuyên dùng `.eml`. | RAW và FIELDS được đối chiếu riêng với Engine gốc, không ép hai đầu vào khác nhau cho cùng kết quả. |

Trong khi chạy hồi quy, phát hiện câu thông báo redaction mới bị đặt nhầm vào `showScanning`, tham chiếu biến chưa có và làm overlay dừng trước khi gửi request. Đã chuyển về `showResult`, bổ sung kiểm tra lỗi JavaScript; cả Gmail và URL guard đã đạt lại.

Phần làm tròn đã có cách đọc điểm nguyên gốc từ snapshot JSONB trong `result_service.stored_score`. Không thay schema hay điểm mô hình. Đã kiểm chứng lại bằng PostgreSQL thật trong môi trường tạm: cột Numeric lưu `0.500000`, nhưng response/detail vẫn trả `0.4999999994`, nhãn `safe` và ngưỡng `0.5` nhất quán. Đây là fixture hợp đồng tổng hợp, không phải điểm do ATTT công bố.

**Bảng đối chiếu sau sửa**

| Nhóm đầu vào | Chuẩn tham chiếu | C3 wrapper/API | Backend, Redis, DB và lịch sử | Web/extension |
|---|---|---|---|---|
| 20 URL gồm hoa/thường, dấu `/`, query, fragment, IP | Gọi trực tiếp `build_record → records_to_data → X_U → fU.m.predict_proba` | 20/20 cùng điểm, sai lệch 0; ngưỡng 0.5 giữ nguyên | 20/20 cùng điểm và nhãn; hit/miss cùng schema; snapshot và detail không mất độ chính xác | Kiểm tra thật URL `verify-account`: `0.9472`, tooltip `0.9472217559814453`, cùng điểm trong popup |
| 100 email test ATTT, 50 mỗi nhãn | Bản ghi đầy đủ từ `data/processed/emails.parquet`, chọn đều theo từng lớp trong test seed 0; so với parquet kết quả gốc | Engine gốc chạy độc lập, cả `c3` và `c3-ft`: p1 lệch tối đa 0; cờ chính 100/100, cờ nghiêm ngặt 100/100 | Bộ này kiểm chứng model gốc, không nhập các email nghiên cứu vào DB ứng dụng | Không dùng nhãn URL tự gán để tính accuracy |
| 6 thư tổng hợp × 2 model × RAW/EML/FIELDS | Engine gốc nạp độc lập; RAW và FIELDS có tham chiếu riêng | 36 đường gọi đều khớp score, p1, p2, zone, cờ, header, URL count trong sai số yêu cầu 1e-9 | 36/36 đường qua backend khớp chính xác score; JSONB/detail khớp; cột Numeric có làm tròn theo schema | Invoice FIELDS hiển thị `0.9884`, tooltip đầy đủ, zone 2 và cảnh báo thiếu header |
| Thiếu scheme | Chuỗi mong đợi sau validation là `https://example.com` | Không tự thêm `/` | Backend chỉ thêm scheme; khớp điểm URL tham chiếu | Các unit test URL kiểm tra trường hợp tương ứng |
| Điểm tổng hợp sát ngưỡng | Fixture `0.4999999994 < 0.5` | Không thay model để tạo fixture | Numeric = 0.5; JSONB/response/detail = 0.4999999994; nhãn safe | Playwright kiểm tra phân biệt điểm/ngưỡng ở báo cáo và link chia sẻ |
| C3 không truy cập được / timeout | Fault injection chỉ trong process kiểm thử | 503 / 504 | Mỗi lỗi tạo 0 bản ghi mới; cache cũ không che giấu lỗi | UI có trạng thái lỗi và cho thử lại |

Manifest 100 mẫu có chỉ số dòng, nhãn và SHA-256 bản ghi trong [reference-results.json](test-results/phase-c/reference-results.json). Chuẩn tham chiếu luôn là code/model hoặc điểm lưu sẵn của ATTT. Không dùng giá trị do wrapper tự tạo làm chuẩn cho chính wrapper.

Ví dụ cho thấy vì sao phải ghi rõ đầu vào:

| Đầu vào | Điểm model đo lại | Kết luận |
|---|---:|---|
| `https://wikipedia.org/#top` | 0.49696439504623413 | Dưới ngưỡng URL |
| `https://wikipedia.org/` | 0.6274988651275635 | Trên ngưỡng URL |
| `https://fpt.edu.vn/?x=1` | 0.5302212238311768 | Trên ngưỡng URL |
| `https://fpt.edu.vn/` | 0.38383400440216064 | Dưới ngưỡng URL |
| Invoice của fixture đợt này, RAW có header | 0.9545454701433662 | Zone 1, `has_header=true` |
| Cùng subject/body/sender invoice, FIELDS | 0.9883720907378158 | Zone 2, `has_header=false` |

RAW invoice ở bảng này được tạo bằng `EmailMessage`, có From, To, Subject, Date, Message-ID và MIME. Nội dung chính xác cùng hash nằm trong JSON tham chiếu. Khác biệt RAW/FIELDS đã xuất hiện ngay trong Engine gốc; không được sửa thành “safe” ở phía SE. Tương tự, loại bỏ query/fragment vì riêng tư vẫn có thể đổi kết quả model; giao diện nay nêu rõ điều đó.

Gmail HTML fixture giữ được cả `https://microsoft.com` trong nhãn liên kết và đích `https://example.test/verify?x=1&y=2`, kèm cặp anchor; `has_header` vẫn false. DOM Gmail đã dựng lại không tương đương toàn bộ MIME gốc, nên không hứa kết quả giống upload `.eml`.

**Kiểm thử đã thực hiện**

| Bộ kiểm thử | Kết quả cuối |
|---|---:|
| Backend pytest | 84 passed |
| C3 pytest / unittest | 16 passed; cùng bộ 16 bài, không cộng hai lần |
| Extension `node --test` | 25 passed |
| Gmail content browser | Đạt: link, href-only changes, quote/hidden content, dedup, lỗi đọc, không có pageerror |
| Popup browser | Đạt; Chrome APIs được giả lập |
| URL guard browser | Đạt; overlay không chặn trang, redaction, điều hướng SPA, lỗi offline |
| Frontend production build | Đạt |
| Playwright, từng file riêng, timeout 30 giây/test | 45 passed / 9 spec |
| Web + popup với dự đoán model thật từ backend tạm | Điểm/nhãn/tooltip đúng; không tràn viewport 390 px; không có pageerror |
| SHA-256 vendor so với manifest | 106/106 khớp |

Số bài Playwright theo file: `c3` 5, `url-model` 6, `ui` 9, `shared-scan` 4, `frontend-audit` 6, `result-report` 6, `session-tabs` 4, `review` 2, `demo` 3. `demo.spec.ts` chạy luồng thật trên backend/DB tạm, gồm tài khoản, kích hoạt, phiên đăng nhập, quét, cache, history/detail, feedback, đổi mật khẩu và logout. Các spec còn lại chủ yếu kiểm tra hợp đồng/UI bằng API mock.

Lượt đầu `ui.spec.ts` và `url-model.spec.ts` có timeout lúc screenshot/goto khi môi trường đang khởi động. Không tăng timeout hay bỏ assertion. Chạy lại riêng từng file đạt 9/9 và 6/6; kết quả cuối đã ghi ở trên. Cảnh báo deprecation `python-jose` và Node module type vẫn còn; không thay dependency ngoài phạm vi để che cảnh báo.

Các lệnh chính, chạy từ root trừ khi ghi khác:

```powershell
# Trong phishdetect-backend
..\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider

# Trong root
.\.venv\Scripts\python.exe -B -m pytest c3-service/tests -q -p no:cacheprovider
node --test phishdetect-extension/tests/*.test.mjs
node phishdetect-extension/tests/gmail-content.browser.mjs
node phishdetect-extension/tests/popup.browser.mjs
node phishdetect-extension/tests/page-guard.browser.mjs

# Trong phishdetect-frontend
npm run build
# Chạy riêng từng file, thay <spec> bằng từng tên trong bảng trên:
$env:UI_BASE_URL='http://127.0.0.1:18517'
npx playwright test tests/<spec>.spec.ts --timeout=30000 --reporter=line
```

API ghi dữ liệu trong đợt này chỉ trỏ tới môi trường tạm: backend `18999`, Vite `18517`, PG/Redis/C3 có tên `phishdetect-fix-2091bfc9-*`. Vite proxy trỏ `18999`. DB và Redis dùng tmpfs. Mã nguồn/backend/model bind read-only; startup test bỏ scheduler tải feed và chỉ khởi tạo schema tạm. C3 direct inference không ghi DB ứng dụng. Thay đổi metadata/503/504 chỉ bằng mock trong process test; không đổi cấu hình model đang phục vụ.

Script và kết quả đối chiếu:

- [Chuẩn gốc và wrapper](test-results/phase-c/reference_check.py), [kết quả](test-results/phase-c/reference-results.json).
- [Backend với DB/Redis tạm](test-results/phase-c/backend_check.py), [kết quả](test-results/phase-c/backend-results.json).
- [Trình duyệt với model thật](test-results/phase-c/browser_model_check.mjs), [kết quả](test-results/phase-c/browser-results.json).
- [URL desktop](test-results/phase-c/real-url-desktop.png), [URL mobile](test-results/phase-c/real-url-mobile.png), [email mobile](test-results/phase-c/real-email-mobile.png), [popup](test-results/phase-c/real-popup.png).
- [Trạng thái runtime](test-results/phase-c/runtime-check.json), [dọn môi trường tạm](test-results/phase-c/cleanup-results.json).

Các artifact nằm trong `test-results/`, có thể bị Git bỏ qua. `stack.json` đã đánh dấu cleaned; không chạy lại script đối chiếu với tên container cũ. Cần dựng stack tạm mới trước khi tái hiện test có DB. Không đổi URL test sang backend thật 18000/8000.

**Các tệp ứng dụng thay đổi trong đợt C**

- `c3-service/predictor_service.py`: định danh inference từ artifact/preprocessing/threshold.
- `phishdetect-backend/app/services/url_model_service.py`: kiểm metadata và fingerprint; tương thích dịch vụ cũ nhưng không cache khi thiếu định danh.
- `phishdetect-backend/app/services/cache_service.py`: namespace v6 và kiểm tính hiện hành trước cache hit. Không xóa cache cũ; để TTL tự hết.
- `phishdetect-extension/lib.mjs`: giữ dạng URL và đọc định danh model.
- `phishdetect-extension/service-worker.js`: cách ly cache URL theo API/model, tránh tái sử dụng sau đổi tab/cấu hình, giữ redaction hiện tại.
- `phishdetect-extension/gmail-content.js`: bảo toàn href và theo dõi thay đổi đích liên kết.
- `phishdetect-extension/overlay-ui.js`, `popup.js`: thông báo phạm vi đầu vào và hạn chế kết quả.
- `phishdetect-frontend/src/components/C3AnalysisPanel.tsx`, `URLAnalysisPanel.tsx`: thông báo thiếu header và phạm vi kênh URL.
- `phishdetect-frontend/src/pages/EmailScanPage.tsx`: sửa tên preset và hướng dẫn nhập thư.

Tệp kiểm thử cập nhật: `c3-service/tests/test_predictor_service.py`; `phishdetect-backend/tests/test_result_consistency.py`; extension `tests/lib.test.mjs`, `tests/service-worker.test.mjs`, `tests/gmail-content.browser.mjs`, `tests/page-guard.browser.mjs`; frontend `tests/c3.spec.ts`, `tests/demo.spec.ts`, `tests/ui.spec.ts`.

Những thay đổi có sẵn trong README/Compose/Docker ignore/env example và các tệp khác không được nhận là công việc của đợt này. Không khôi phục tệp `.env.example` root đang bị xóa từ trước.

**Trạng thái cuối và phần còn giới hạn**

- Đã dọn bốn container test, hai network test và Vite test. Không xóa volume. DB Compose vẫn 263 lượt quét, DB dev vẫn 73, bằng trước kiểm thử.
- Stack `http://127.0.0.1:18000`: hash wrapper C3 và hai service backend đang chạy khớp workspace; bundle frontend có preset/cảnh báo mới. Đây là stack phù hợp để demo thống nhất.
- C3 độc lập ở cổng 8001 còn wrapper khác workspace. Chưa rebuild/recreate vì yêu cầu không build và giữ nguyên stack. Backend mới vẫn dùng được dự đoán của wrapper cũ, nhưng bỏ cache nếu thiếu fingerprint. Không chọn lẫn DB/Redis giữa hai stack.
- Extension trên máy cần bấm **Reload** ở trang quản lý tiện ích rồi tải lại tab Gmail/website để nạp script mới. Chưa điều khiển phiên Chrome cá nhân của người dùng để thực hiện bước này.
- Browser test dùng Edge/Chromium với Chrome APIs giả lập. Chưa xác minh hộp thoại cấp quyền thật, Gmail đăng nhập thật hoặc hành vi trên mọi biến thể DOM Gmail.
- Đợt C chạy lại 100 email cân bằng nhãn, không chạy lại toàn bộ 9.618 bản ghi như đợt A/B trước đó. Không đánh đồng phạm vi hai lần kiểm chứng.
- Cần ATTT cung cấp/chốt tập URL có nhãn phù hợp, đánh giá cho bản ghi chỉ có URL và chính sách ngưỡng riêng nếu muốn đưa ra cam kết về chất lượng phát hiện website. Cũng cần đánh giá riêng dữ liệu thiếu header/Gmail DOM nếu muốn công bố metric cho chế độ này. SE giữ nguyên điểm và nhãn của mô hình trong thời gian đó.

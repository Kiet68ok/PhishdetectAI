# Triển khai web app kiểm chứng C3-Phish

Web app này phục vụ **kiểm chứng kết quả** của bài báo:
- người đọc và reviewer xem mô hình hoạt động trên từng email, kèm giải thích;
- tái lập các bảng số liệu từ dự đoán đã công bố;
- đo lại hiệu năng trên dữ liệu của chính họ;
- thử quy trình hiệu chỉnh lại ngưỡng mà bài khuyến nghị.

Đây **không** phải bộ lọc thư sản xuất. Xem mục 8 về giới hạn.

## 1. Kiến trúc

```
Trình duyệt ──HTTPS──► nginx (TLS, giới hạn kích thước, rate limit, xác thực)
                          │
                          ▼
                 uvicorn + FastAPI (webapp/app.py), 1 tiến trình / container, chỉ CPU
                          │
             ┌────────────┴─────────────┐
       Engine (webapp/engine.py)   reproduce.py
       ├─ C3-FT-Casc (mặc định)    └─ results/raw/*_test_predictions.parquet
       └─ C3-Casc (DistilBERT đóng băng)
```

Chính sách quyết định giống hệt bài báo:

| Vùng | Điều kiện | Ai quyết định |
|---|---|---|
| **Hợp lệ** | không bị gắn cờ ở α = 1% | cascade (τ đã chứng nhận bằng Learn-then-Test cho α = 1%) |
| **Nghi ngờ** | gắn cờ ở α = 1%, không ở α = 0,1% | cascade ở mức 1%, mô hình đầy đủ ở mức 0,1% |
| **Độc hại** | gắn cờ ở α = 0,1% | **luôn là mô hình đầy đủ**: LTT không chứng nhận cấu hình cascade nào ở 0,1%, nên tầng 2 chạy cho mọi email đã bị gắn cờ ở mức 1% |

## 2. Thành phần cần triển khai

| Tệp | Kích thước | SHA-256 | Vai trò |
|---|---|---|---|
| `models/seed0_models.joblib` | 87 MB | `50d38e9b…70c7` | C3-Casc seed 0 (kênh U, H, Hbody, T1, meta, hiệu chỉnh, ngưỡng, τ) |
| `models/seed0_c3ft.joblib` | 69 MB | `f635455d…8632` | C3-FT-Casc seed 0 |
| `models/ft_distilbert_seed0/` | 257 MB | `45b0fc80…a9` (safetensors) | DistilBERT fine-tune (tầng 2 của C3-FT) |
| `models/distilbert-base-uncased/` | 254 MB | `90295ed5…31` (safetensors) | DistilBERT đóng băng (tầng 2 của C3-Casc) |
| `results/raw/*_test_predictions.parquet` | 11 MB | xem tab "Tái lập" | dự đoán từng email, 5 seed × 2 tác vụ |
| `c3phish/`, `webapp/` | – | – | mã nguồn |

Mô hình được lưu bằng pickle (joblib), nên **phiên bản scikit-learn (1.9.1), XGBoost (3.2.0), numpy (2.4.6) và mã `c3phish/` phải trùng với lúc huấn luyện** (`webapp/requirements-web.txt`). Pickle chỉ được nạp từ nguồn tin cậy.

## 3. Chạy thử trên máy cá nhân

Từ thư mục `C3Phish_experiment_v2`, dùng venv đã tạo cho thực nghiệm:

```bash
.venv/bin/pip install fastapi==0.142.4 uvicorn==0.54.0 python-multipart
HF_HUB_OFFLINE=1 .venv/bin/uvicorn webapp.app:app --host 127.0.0.1 --port 8000
```

Mở <http://127.0.0.1:8000>. Mô hình nạp xong trong khoảng 5 giây (`GET /api/health` trả `"ok"`).

Yêu cầu tối thiểu: 4 nhân CPU, 4 GB RAM (container đo được khoảng 1,4 GB lúc chờ, cao hơn khi đánh giá lô lớn), không cần GPU. Image Docker nặng 3,8 GB.

## 4. Triển khai bằng Docker (khuyến nghị)

```bash
cd C3Phish_experiment_v2
docker build -t c3phish-web:2.0 .
docker run -d --name c3phish -p 127.0.0.1:8000:8000 \
  -e C3_API_KEY='đổi-chuỗi-bí-mật-này' --memory 4g --cpus 8 --restart unless-stopped \
  c3phish-web:2.0
docker logs -f c3phish          # chờ "Application startup complete"
```

- Image dùng PyTorch bản CPU, chạy offline (`HF_HUB_OFFLINE=1`), user không phải root, có `HEALTHCHECK`.
- Biến môi trường:

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `C3_API_KEY` | trống | nếu đặt, mọi `/api/*` (trừ `/api/health`) yêu cầu header `X-API-Key`; giao diện có ô nhập key ở tab "Thông tin mô hình" |
| `C3_THREADS` | 8 | số luồng PyTorch; độ trễ trong bài đo với 8 luồng |
| `C3_MAX_EML_BYTES` | 5 MB | kích thước tối đa một email |
| `C3_MAX_CSV_BYTES` / `C3_MAX_ROWS` | 30 MB / 20.000 | giới hạn đánh giá theo lô |
| `C3_MODEL_DIR`, `C3_RESULTS_RAW` | trong image | đổi khi gắn mô hình từ volume ngoài |

- Mở rộng: mỗi container chạy 1 worker. Muốn phục vụ nhiều người dùng đồng thời thì chạy nhiều container sau load balancer, không tăng `--workers`, vì mỗi worker nạp lại toàn bộ mô hình (khoảng 1,4 GB).

## 5. Đưa lên máy chủ công khai (HTTPS)

Không mở cổng 8000 ra Internet; đặt nginx phía trước:

```nginx
limit_req_zone $binary_remote_addr zone=c3:10m rate=30r/m;
server {
    listen 443 ssl http2;
    server_name c3phish.example.org;
    ssl_certificate     /etc/letsencrypt/live/c3phish.example.org/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/c3phish.example.org/privkey.pem;
    client_max_body_size 30m;
    location /api/ {
        limit_req zone=c3 burst=20 nodelay;
        proxy_read_timeout 600s;              # đánh giá theo lô có thể mất vài phút
        proxy_pass http://127.0.0.1:8000;
    }
    location / { proxy_pass http://127.0.0.1:8000; }
    access_log /var/log/nginx/c3phish.log;    # chỉ ghi URL/IP, không ghi nội dung email
}
```

Cấp chứng chỉ bằng `certbot --nginx -d c3phish.example.org`. Nếu chỉ chia sẻ cho reviewer, đặt `C3_API_KEY` và gửi key kèm thư phản hồi. Cũng có thể dùng Basic Auth của nginx.

Không dùng Docker thì chạy bằng systemd:

```ini
[Service]
WorkingDirectory=/opt/C3Phish_experiment_v2
Environment=HF_HUB_OFFLINE=1 C3_API_KEY=...
ExecStart=/opt/C3Phish_experiment_v2/.venv/bin/uvicorn webapp.app:app --host 127.0.0.1 --port 8000
Restart=always
User=c3
```

## 6. Quy trình kiểm chứng kết quả

### A. Tái lập bảng của bài (không cần huấn luyện lại)
Tab **"Tái lập kết quả bài báo"** hoặc:
```bash
curl -H "X-API-Key: $KEY" "https://c3phish.example.org/api/reproduce?task=main"
```
Ứng dụng tính lại MCC, recall và FPR ở α = 1% và recall ở α = 0,1% cho 12 hệ thống (Bảng IV) và 9 hệ thống (Bảng VI) từ quyết định từng email trên 5 seed. Kết quả được so với số in trong bài, kèm SHA-256 của từng tệp dự đoán. Kết quả hiện tại: **21/21 dòng khớp**.

### B. Kiểm tra toàn vẹn bản deploy
```bash
python -m webapp.verify_deployment          # khoảng 6 phút trên CPU, ghi results/deployment_check.json
```
Lệnh này chạy đúng đường suy luận của web app trên 9.618 email test (seed 0). Kết quả đã kiểm tra:

| Đầu vào | Độ lệch điểm tầng 1 so với điểm đã lưu | Recall / FPR @ α=1% | Recall / FPR @ α=0,1% | Trùng quyết định với bài |
|---|---|---|---|---|
| Bản ghi đầy đủ (header, HTML, URL) | 9·10⁻¹⁵ | 0,992 / 1,05% | 0,949 / 0,19% | **100%** |
| Chỉ subject + body | – | 0,988 / **1,54%** | 0,886 / 0,13% | – |

### C. Đánh giá trên dữ liệu riêng
Tab **"Đánh giá theo lô"**: tải CSV gồm các cột `subject`, `body`, `label` (1 = độc hại, 0 = hợp lệ). Ứng dụng trả recall, FPR, MCC và số FP/FN ở hai mức α, kèm tệp dự đoán từng email để tải về. Tốc độ khoảng 17 ms/email, cao hơn con số 13,4 ms trong bài vì email đã bị gắn cờ phải chạy thêm tầng 2 để quyết định ở mức 0,1%.

```bash
curl -H "X-API-Key: $KEY" -F file=@my_emails.csv -F model=c3-ft https://c3phish.example.org/api/evaluate
```

### D. Thử quy trình hiệu chỉnh lại ngưỡng (mục VI-G của bài)
Tab **"Hiệu chỉnh ngưỡng"**: tải CSV gồm **email hợp lệ gần đây** của tổ chức (≥ 99 email cho α = 1%, ≥ 999 cho α = 0,1%). Ứng dụng tính lại ngưỡng conformal mà không huấn luyện lại. Sau đó chạy lại bước C trên một tập email khác của cùng tổ chức để đo FPR mới. Ngưỡng mới chỉ nằm trong bộ nhớ: khởi động lại hoặc bấm "Khôi phục" sẽ quay về ngưỡng gốc.

### E. API cho từng email
```bash
curl -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
  -d '{"subject":"Your account has been limited","body":"Please verify at http://...","model":"c3-ft","explain":true}' \
  https://c3phish.example.org/api/predict
curl -H "X-API-Key: $KEY" -F file=@mail.eml https://c3phish.example.org/api/predict-eml
```
Kết quả gồm vùng, điểm từng tầng, tầng nào quyết định, cờ ở hai mức α, đóng góp theo kênh, cụm từ ảnh hưởng nhất và yếu tố URL (TreeSHAP).

## 7. Bảo mật và quyền riêng tư

- Email chỉ được xử lý trong bộ nhớ; ứng dụng **không lưu** nội dung và không ghi nội dung vào log. Đừng bật log request body ở proxy.
- Tệp đính kèm không bao giờ được mở hay thực thi: parser chỉ đọc tên tệp. Ứng dụng cũng không truy cập URL trong email.
- Mẫu phishing thật có thể chứa mã độc. Máy chủ và máy của người kiểm thử nên có antivirus, nhưng không để antivirus xóa thư mục mô hình.
- Không đưa email chứa dữ liệu cá nhân của bên thứ ba lên bản deploy công khai khi chưa có sự đồng ý.
- Đặt `C3_API_KEY` hoặc xác thực ở proxy, giới hạn tốc độ, và chỉ cho HTTPS.

## 8. Giới hạn khoa học cần nêu khi cho người khác dùng

1. **Định dạng đầu vào ảnh hưởng kết quả.** Mô hình học từ bản ghi đầy đủ. Khi chỉ có subject và body (form, CSV), FPR ở α = 1% tăng từ 1,05% lên 1,54% trên cùng tập test. Hãy ưu tiên tải `.eml` thô.
2. **Đảm bảo FPR ≤ α chỉ đúng khi thư đến hoán đổi được với tập hiệu chỉnh.** Trên nguồn mới, FPR lên tới 2,8–11,6% (Bảng XI). Hãy dùng tab D trước khi diễn giải FPR trên dữ liệu riêng.
3. **Lớp "độc hại" của tác vụ main gồm cả spam.** Spam thương mại sẽ bị gắn cờ: 78% spam SpamAssassin bị gắn nhãn độc hại.
4. **Không bền với tấn công thích nghi.** Kẻ tấn công cố tình né tránh không thỏa giả định hoán đổi.
5. **Mô hình seed 0** là một trong 5 lần chạy; độ biến thiên giữa các seed được báo cáo trong bài.

## 9. Xử lý sự cố

| Triệu chứng | Nguyên nhân / cách xử lý |
|---|---|
| `ModuleNotFoundError: c3phish` khi nạp joblib | chạy từ thư mục `C3Phish_experiment_v2` hoặc đặt `PYTHONPATH` |
| Cảnh báo `InconsistentVersionWarning` của scikit-learn | sai phiên bản; cài đúng `requirements-web.txt` |
| Lỗi tải `distilbert-base-uncased` khi offline | thiếu `models/distilbert-base-uncased/`; tạo bằng `AutoModel.from_pretrained(...).save_pretrained(...)` |
| 401 | thiếu header `X-API-Key` |
| 413 | vượt giới hạn kích thước; tăng `C3_MAX_*` và `client_max_body_size` |
| Đánh giá theo lô bị timeout | tăng `proxy_read_timeout` hoặc chia CSV nhỏ hơn |

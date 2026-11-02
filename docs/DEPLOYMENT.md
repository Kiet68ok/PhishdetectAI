# Chuẩn bị triển khai PhishDetect AI

Tài liệu dành cho một lần triển khai Ubuntu **trong tương lai**. Việc thêm các file cấu hình không đồng nghĩa đã có server production. Không chạy các lệnh build/up/backup/restore dưới đây trên hệ thống hiện tại nếu chưa duyệt thao tác đó.

## 1. Kiến trúc và phạm vi

```text
Trình duyệt → HTTPS Caddy → app (React build + FastAPI)
                              ├─ PostgreSQL: tài khoản, scan, explanation, feedback
                              ├─ Redis: URL cache và rate limit
                              └─ C3: wrapper KTPM → mã/model ATTT mount read-only
```

Compose server chỉ publish 80/443 của proxy. `app`, C3, PostgreSQL và Redis không publish port; mạng `private` là internal. Caddy và app dùng thêm mạng `edge` để phục vụ web và các kết nối ra ngoài cần thiết. Không thêm pgweb hoặc Docker socket vào stack public.

Tên project server là `phishdetect-production`, volumes riêng, không tham chiếu volume demo local. Luôn dùng `-f compose.production.yaml --env-file .env.production`; không dùng nó như override của `compose.yaml` và không đổi tên project tùy ý sau khi có dữ liệu.

Frontend gọi `/api` cùng origin; `VITE_API_BASE_URL` là cấu hình lúc **build**, không phải biến được tự cập nhật trong browser khi đổi env container. C3 key, JWT key và database URL chỉ ở phía server. Dockerfile hiện tại build cùng origin với `VITE_API_BASE_URL=""`.

## 2. Những việc còn thiếu trước khi public

- `app/core/email.py` hiện là stub. Với `ENV=production`, API không trả token kích hoạt demo, nên tài khoản mới chưa thể tự kích hoạt qua email cho đến khi tích hợp và test SMTP/provider. Không chuyển thành `ENV=demo` để né giới hạn này trên server public.
- Database đang dùng `Base.metadata.create_all` và vài bước nâng cấp additive trong `app/core/database.py`. Có dependency Alembic nhưng **chưa có** `alembic.ini`, migration history hoặc quy trình downgrade. Không chạy `alembic upgrade head` như thể đã được thiết lập. Cần migration được review và thử restore trước khi nâng cấp database có dữ liệu thật.
- Extension `lib.mjs::apiBase` chỉ nhận HTTP localhost/127.0.0.1. Không thể chỉ dán domain HTTPS production vào popup hiện tại. Cần thay đổi riêng được duyệt cho endpoint HTTPS, quyền origin, CORS và consent; giữ nguyên luồng inference, không đưa C3 key vào Extension.
- Chưa xác minh tải đồng thời, HTTPS/DNS, backup restore, Chrome/Gmail thật và end-to-end trên VPS. `health=ok` chỉ kiểm tra DB/Redis ở app; cần xem riêng trạng thái C3.
- Kênh URL học từ nhãn email, không có xác nhận riêng rằng score là xác suất phishing của website. Giữ nguyên model/ngưỡng; diễn giải đúng phạm vi khi demo và phát hành.

## 3. C3 nguyên bản và cách cung cấp riêng

| Nhóm | Thành phần | Cách quản lý |
|---|---|---|
| A: KTPM | Wrapper `api_server.py`, `predictor_service.py`, Dockerfile, requirements runtime, test và công cụ tích hợp | Review và commit source; không chỉnh inference trong đợt chuẩn bị này |
| B: ATTT cho inference | Mã `c3phish/`, `webapp/`; hai joblib seed 0; hai thư mục DistilBERT bên dưới | Chuyển riêng theo quyền sử dụng của nhóm; không commit lên GitHub |
| C: Nghiên cứu | Dataset, cache/virtualenv, training logs, model khác, checkpoint và dự đoán test | Không đưa lên GitHub hoặc bundle inference; giữ bản gốc local |

Tối thiểu cho runtime hiện tại, giữ đúng cấu trúc bên trong `vendor/`:

```text
c3phish/                     # toàn bộ mã gốc
webapp/                      # mã gốc, static và tài nguyên đi kèm
models/seed0_models.joblib
models/seed0_c3ft.joblib
models/distilbert-base-uncased/  # config, tokenizer, model.safetensors
models/ft_distilbert_seed0/      # config, tokenizer, model.safetensors
data/processed/              # thư mục có sẵn, không cần emails.parquet để scan
data/cache/
results/figures/
results/tables/
```

Các thư mục rỗng trên cần tồn tại vì config gốc gọi `mkdir` khi import, trong khi vendor được mount read-only. Không thay mã ATTT để né điều này. Nếu bật chức năng tái tạo bảng trong Model Lab, cần bổ sung **riêng** `results/raw/main_seed*_test_predictions.parquet`, `results/raw/verified_seed*_test_predictions.parquet` và các bảng/figures liên quan; đây không phải dữ liệu cần để quét một URL/email. Không tuyên bố tab tái tạo hoạt động khi chưa cung cấp các tệp đó.

Nguồn phải là bộ bàn giao đã được xác minh, không download model thay thế. Chuyển bản sao bằng kênh riêng có kiểm soát truy cập; so sánh SHA-256 với manifest bàn giao trước và sau chuyển. Giữ manifest cùng gói riêng, không xuất nội dung email vào báo cáo.

Trên **máy mới** đã được phép nhận ZIP bàn giao, có thể dùng công cụ có sẵn:

```bash
python3 c3-service/prepare_vendor.py --archive /secure-transfer/C3Phish_experiment_v2.zip
```

Công cụ từ chối thay thế file khác nội dung, tạo vendor/manifest và còn chọn một số kết quả nghiên cứu cho Model Lab. Không thêm `--include-validation` cho inference thông thường: cờ đó sao chép cả corpus email. Nếu muốn bundle inference tối thiểu, chuẩn bị một **bản sao riêng** theo danh sách trên, không xóa bớt vendor hiện tại. Không chạy công cụ trong đợt chuẩn bị source này.

Server dùng `C3_VENDOR_PATH` tuyệt đối, ví dụ `/srv/phishdetect-artifacts/seed0-v2/vendor`; cấp quyền đọc cho UID runtime, không dùng quyền `777`. Bind mount có `create_host_path: false` để đường dẫn sai làm startup thất bại thay vì tạo thư mục vendor rỗng. C3 không public port, dùng cùng `C3_API_KEY` với app, một worker và cấu hình inference hiện có.

## 4. Môi trường Ubuntu và secrets

Cài Git, Docker Engine và Compose v2 theo [hướng dẫn Ubuntu của Docker](https://docs.docker.com/engine/install/ubuntu/). Dùng VPS có đủ RAM/CPU cho model; cấu hình C3 hiện giới hạn 4 GiB/4 CPU, vẫn cần RAM cho app, DB, Redis và hệ điều hành. Đo tải thực tế trước khi chốt tài nguyên.

Clone đúng repository/commit được duyệt. Chỉ sau khi server được duyệt triển khai:

```bash
umask 077
if [ ! -e .env.production ]; then
  cp .env.production.example .env.production
fi
chmod 600 .env.production
```

Điền domain thật và email vận hành; tạo secret ngẫu nhiên **riêng** cho PostgreSQL, Redis, JWT và C3. Có thể sinh từng giá trị bằng `python3 -c 'import secrets; print(secrets.token_hex(32))'` trên server. Không dán secrets vào chat, commit, ảnh chụp hoặc CI log. Dùng giá trị hex cho DB/Redis để không cần percent-encode mật khẩu trong URL.

`CORS_ORIGINS` phải khớp origin HTTPS được phép; không dùng `*`. Bootstrap admin là tùy chọn: app chỉ tạo nếu email chưa tồn tại, không tự đổi mật khẩu tài khoản cũ. Sau khi khởi tạo, có thể bỏ thông tin bootstrap trong một lượt vận hành được duyệt; giữ mật khẩu trong password manager.

Proxy hiện giả định client nối trực tiếp tới VPS. Caddy ghi lại `X-Forwarded-For` từ IP kết nối; `TRUST_PROXY_HEADERS=true` chỉ phù hợp khi backend không được truy cập trực tiếp. Nếu thêm CDN/load balancer, phải review trusted proxy và rate limit trước, không tin tùy ý header do client gửi.

## 5. Build và triển khai sau khi được duyệt

Các lệnh sau **chưa được chạy để triển khai**. Chọn release tag bất biến cho `APP_IMAGE`, `C3_IMAGE`; lưu commit SHA, hash wrapper, manifest artifacts và digest của image. Pin digest các image nền trước khi phát hành chính thức, không ghi đè tag release cũ.

```bash
# Hàm dùng đúng file/project; không tác động Compose local.
dc() { docker compose --env-file .env.production -f compose.production.yaml "$@"; }

# Chỉ kiểm tra cấu hình; không dùng `config` trần vì có thể in secret.
dc config --quiet

# Chỉ ở VPS mới, sau khi được phép build/chạy đầy đủ stack:
dc build app c3
dc up -d
dc ps
```

Domain phải trỏ đúng VPS và cổng 80/443 được phép trước khi Caddy cấp chứng chỉ. Firewall chỉ mở SSH theo chính sách quản trị và 80/443; không mở 5432, 6379, 8000, 8001 hoặc database viewer. Không triển khai nguyên `phishdetect-backend/docker-compose.yml` dev lên Internet.

Lần `up` đầu tiên chạy bootstrap schema và có thể tạo admin/đồng bộ feed. Đây là thao tác ghi dữ liệu, không phải kiểm tra read-only. Những lần đổi schema phải có migration/backup đã duyệt trước, không trông chờ `create_all` tự nâng cấp mọi cấu trúc.

Không rebuild/restart C3 đang hoạt động chỉ để cập nhật tài liệu hoặc frontend. Với thay đổi chỉ thuộc app và không cần migration, sau khi có backup và được duyệt: build/tag app mới, cập nhật `APP_IMAGE`, rồi `dc up -d --no-deps --no-build app`. Giữ nguyên C3 image/artifacts.

## 6. Kiểm tra sau triển khai

Đọc trạng thái trước:

```bash
curl --fail --silent --show-error https://YOUR_DOMAIN/health
curl --fail --silent --show-error https://YOUR_DOMAIN/api/url-engine
curl --fail --silent --show-error https://YOUR_DOMAIN/api/email-engine
dc ps
```

Đối chiếu provider, model revision, threshold và URL fingerprint với release đã duyệt. `health` app không thay thế kiểm tra metadata C3. Xác minh không có public port DB/Redis/C3 và không in env container vào log.

Sau đó xin duyệt lượt test có ghi history/cache: đăng ký/kích hoạt/đăng nhập, URL, email form, RAW, `.eml`, history, feedback, admin, logout. So sánh với fixture C3 gốc cùng payload/model, không tự đặt expected score. Kiểm tra cache HIT/MISS và lỗi C3 rõ ràng. Gmail DOM khác email RAW nên không mặc định hai đầu vào cho cùng điểm.

Extension local: cài `phishdetect-extension` bằng Load unpacked, cấu hình localhost theo README riêng. **Extension HTTPS chưa được hỗ trợ trong phiên bản này**; phải hoàn tất thay đổi riêng và test Chrome thật trước khi hướng dẫn người dùng kết nối VPS.

## 7. Backup và rollback

Trước mỗi nâng cấp có dữ liệu, tạo backup trong thư mục riêng, ngoài repository và được bảo vệ. Ví dụ dưới đây chạy bằng Bash trên VPS, không dùng PowerShell để redirect dump nhị phân:

```bash
umask 077
backup_dir=/srv/phishdetect-backups
mkdir -p "$backup_dir"
backup_file="$backup_dir/phishdetect-$(date -u +%Y%m%dT%H%M%SZ).dump"
if ! dc exec -T postgres pg_dump -U phishdetect -d phishdetect -Fc > "$backup_file"; then
  echo "Backup failed; do not use this dump or continue the release." >&2
  exit 1
fi
if ! dc exec -T postgres pg_restore --list < "$backup_file" > /dev/null; then
  echo "Backup validation failed; stop the release." >&2
  exit 1
fi
sha256sum "$backup_file"
```

Lưu thêm cấu hình `.env.production` trong kho secret riêng, release/image digest, hash artifacts và dữ liệu chứng chỉ Caddy theo chính sách backup. Không commit dump hoặc nội dung scan/email. Kiểm tra `pg_restore --list` chỉ chứng minh dump đọc được, **không thay thế thử restore** vào một database thử nghiệm độc lập.

Giữ nguyên `JWT_SECRET_KEY` trong rollback thông thường để tránh vô hiệu hóa toàn bộ phiên ngoài ý muốn. Redis có volume AOF để giữ rate-limit/cache qua restart; không xóa volume trong rollout. Khi dữ liệu Redis không còn dùng được, cần quy trình được duyệt riêng, không tự `FLUSHALL`.

Rollback app: chọn lại `APP_IMAGE` của release trước, kiểm tra schema vẫn tương thích, rồi mới chạy `dc up -d --no-deps --no-build app`. Nếu schema đã thay đổi không tương thích, dừng và lập kế hoạch migration/restore vào database mới; không tự chèn dump cũ vào database live. Không đổi C3 image hoặc vendor trong rollback app.

Không dùng `down -v`, `docker system prune`, xóa volume hoặc sửa model để giải quyết lỗi deploy. Giữ backup ở một nơi khác VPS và thử phục hồi trước khi public.

## 8. Tham chiếu cấu hình

- [Docker Compose: biến bắt buộc và env-file](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/)
- [Docker Compose: services, networks và bind mounts](https://docs.docker.com/reference/compose-file/services/)
- [Caddy: reverse proxy và forwarding headers](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy)

Các cấu hình cần được kiểm tra lại trên Ubuntu/VPS thực tế. Không suy ra đã sẵn sàng production chỉ từ việc parse Compose thành công.

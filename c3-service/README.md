# Runtime C3 riêng cho PhishDetect

Python 3.12/FastAPI, giữ nguyên `vendor/c3phish/`, `vendor/webapp/`, model và bảng kết quả ATTT. Dịch vụ có một worker, tải model đúng một lần trong lifespan rồi dùng chung Engine và lock.

## Chuẩn bị và chạy

Nếu chưa có vendor, từ thư mục gốc:

```powershell
python c3-service/prepare_vendor.py --archive "C:\Users\dotha\OneDrive\Desktop\srs\C3Phish_experiment_v2.zip" --include-validation
docker compose -f c3-service/compose.yml up --build -d
Invoke-RestMethod http://127.0.0.1:8001/api/health
```

Script chỉ lấy các tệp cần thiết, kiểm tra SHA-256/CRC và từ chối ghi đè bản khác nội dung. Không cần chép toàn bộ ZIP 11,2 GB hay virtualenv Linux vào Windows. `vendor/` được mount chỉ đọc, không đưa vào image/Git.

Bộ thư viện được ghim theo bản ATTT; PyTorch CPU cài riêng trong Dockerfile. Không cài thư viện ML vào Python của backend PhishDetect.

## Luồng suy luận

- `example_predict.py` là ví dụ **email/.eml**, không phải bộ phân loại URL độc lập.
- Email: `webapp.engine.Engine` nạp hai joblib seed0 và hai bộ DistilBERT. Parser tạo record, `records_to_data` tạo đặc trưng text/header/URL, tầng 1 kết hợp kênh, cascade quyết định khi cần tầng 2. Trả score, zone, p_stage1/p_stage2, cờ 1%/0,1% và giải thích theo code gốc.
- URL: `PredictorService(engine).predict_url(url)` tạo record chỉ có `extra_urls`, dùng đúng `records_to_data` → `X_U` → `engine.models["c3"]["m"].fU.m.predict_proba`. Đây là learner XGBoost của kênh URL, có 56 đặc trưng số cùng vector ký tự băm.
- Giải thích URL lấy `pred_contribs=True` từ booster thật; đơn vị log-odds. Các character n-gram được gộp; UI trình bày 8 yếu tố lớn nhất cùng bảng feature.
- URL learner huấn luyện trên nhãn email. Ngưỡng ứng dụng mặc định **0,5**, chưa có calibration hoặc evaluation riêng cho URL độc lập; không suy ra FPR email áp dụng cho URL.

## API

`POST /api/v1/scan` nhận `{"url":"https://example.com"}`, trả `url`, `is_phishing`, `risk_score`, `details`. URL phải là HTTP(S), không chứa credentials. Service không truy cập URL đích/DNS nên không có kết luận “domain không truy cập được”.

`api_server.py` giữ API email `/api/predict`, upload `/api/predict-eml`, info/evaluate/reproduce từ webapp gốc. Truy cập **http://127.0.0.1:8001/** để xem giao diện thầy gửi; giao diện chính hoàn thiện của SE nằm ở 18000 hoặc 5173. Hai route thay đổi ngưỡng `/api/recalibrate`, `/api/reset` bị wrapper chặn, source gốc không sửa.

CORS dùng danh sách origin cụ thể; có thể đặt `C3_ALLOWED_ORIGINS` trong `runtime.env`, kể cả `chrome-extension://<id>`. Extension của PhishDetect gọi backend SE, không cần được cấp C3 key. Đặt `C3_API_KEY` cùng giá trị ở runtime và backend nếu bật xác thực.

Timeout URL trả 504; hàng đợi đầy trả 503; URL không hợp lệ trả 422. Hết timeout không dồn thêm vô hạn công việc lên model đang bận.

Lệnh server tương đương trong môi trường Python 3.12 **đã cài đúng bộ thư viện**:

```text
python -m uvicorn api_server:app --host 0.0.0.0 --port 8001 --workers 1
```

Không dùng nhiều workers với model này trên máy demo.

## Kiểm chứng riêng, giữ nguyên ATTT

```powershell
cd c3-service
python -m unittest discover -s tests -q
```

Các unit test này không cần nạp model lớn.

`validate_runtime.py` kiểm tra hash và suy luận trên các hàng test đã lưu. Ví dụ chạy từ thư mục gốc với Docker:

```powershell
docker run --rm --network none --memory 3g --cpus 2 -v "${PWD}/c3-service:/checks:ro" -v "${PWD}/c3-service/runtime-reports:/reports" -e C3_VENDOR_DIR=/checks/vendor -e C3_THREADS=2 -e OMP_NUM_THREADS=2 phishdetect-c3:local python /checks/validate_runtime.py --n 64 --output /reports/validation.json
```

`--n 0` chọn toàn bộ test set và sẽ tốn thêm thời gian. Báo cáo ghi riêng trong `runtime-reports/`; không chạy `webapp.verify_deployment.main()` trực tiếp vì hàm đó ghi đè một file kết quả của thầy. Bản kiểm tra 10/10/2026: 106 hash khớp, 64/64 quyết định ở cả hai mức khớp, sai khác p_stage1 bằng 0. Đây là consistency check, không phải đánh giá độc lập.

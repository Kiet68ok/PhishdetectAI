# C3-Phish verification web app (CPU). Build từ thư mục C3Phish_experiment_v2:
#   docker build -t c3phish-web:2.0 .
#   docker run -d -p 8000:8000 --name c3phish c3phish-web:2.0
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONWARNINGS=ignore \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false \
    C3_THREADS=8 OMP_NUM_THREADS=8 HF_HOME=/tmp/hf
WORKDIR /app

COPY webapp/requirements-web.txt /tmp/req.txt
RUN pip install --no-cache-dir torch==2.14.1 --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r /tmp/req.txt

# mã nguồn
COPY c3phish/ c3phish/
COPY webapp/ webapp/
# artefact mô hình (khoảng 670 MB)
COPY models/seed0_models.joblib models/seed0_c3ft.joblib models/
COPY models/ft_distilbert_seed0/ models/ft_distilbert_seed0/
COPY models/distilbert-base-uncased/ models/distilbert-base-uncased/
# dự đoán từng email đã công bố (để tái lập Bảng IV/VI)
COPY results/raw/*_test_predictions.parquet results/raw/

RUN useradd -m c3 && chown -R c3 /app
USER c3
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
# 1 worker: mỗi worker nạp ~2,5 GB mô hình; mở rộng bằng cách chạy thêm container sau load balancer
CMD ["uvicorn", "webapp.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--timeout-keep-alive", "30"]

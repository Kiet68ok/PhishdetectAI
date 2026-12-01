# Image deploy PhishDetect: 1 container chạy cả API (FastAPI) lẫn giao diện (React đã build).
# Render đọc file này để build. Chạy thử local:
#   docker build -t phishdetect .

# ---- Bước 1: build giao diện React (giống chạy "npm run build" trên máy) ----
FROM node:20-slim AS frontend
WORKDIR /web
COPY phishdetect-frontend/package.json phishdetect-frontend/package-lock.json ./
RUN npm ci
COPY phishdetect-frontend/ ./
# Để trống → frontend gọi /api cùng địa chỉ với trang web (backend phục vụ cả hai)
ENV VITE_API_BASE_URL=""
RUN npm run build

# ---- Bước 2: môi trường chạy Python cho backend ----
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY phishdetect-backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --system --uid 10001 --create-home app
COPY --chown=app:app phishdetect-backend/ ./
# Lấy thư mục dist từ bước 1; backend thấy FRONTEND_DIST thì phục vụ luôn giao diện
COPY --from=frontend --chown=app:app /web/dist ./frontend_dist
ENV FRONTEND_DIST=/app/frontend_dist

# Render tự đặt biến PORT; chạy local thì mặc định 8000
EXPOSE 8000
USER app
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]

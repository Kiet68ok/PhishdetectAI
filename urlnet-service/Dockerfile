FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

COPY requirements.txt ./
# Install an explicit CPU wheel from the official PyTorch CPU index.  The
# default Linux ``torch`` package can pull CUDA libraries even though URLNet is
# intentionally CPU-only.
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch==2.5.1+cpu \
    && pip install -r requirements.txt \
    && useradd --system --uid 10002 --create-home urlnet

COPY app.py worker.py ./
USER urlnet
EXPOSE 8002
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8002} --no-access-log"]

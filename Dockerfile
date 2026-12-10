FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_PATH=/opt/fastembed \
    KEY_PEPPER=ska-demo-pepper \
    PIP_DISABLE_PIP_VERSION_CHECK=1

COPY pyproject.toml ./
COPY app ./app
RUN pip install --no-cache-dir .

COPY config ./config
COPY data ./data
COPY scripts ./scripts
COPY docs ./docs
COPY eval ./eval
RUN python -m scripts.warm_models && mkdir -p /app/data/qdrant /app/logs
EXPOSE 8000
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]

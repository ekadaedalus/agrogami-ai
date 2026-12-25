# API, worker, setup, Prism and the Telegram bot share this image. The web app has its own: deploy/web.Dockerfile.
FROM python:3.14.8-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# LightGBM needs the OpenMP library, which the slim image leaves out.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml README.md constraints-tested.txt ./
COPY src ./src
RUN pip install --no-cache-dir --only-binary=:all: -c constraints-tested.txt ".[postgres,trees,mcp,product]" \
    && useradd --create-home agrogami
COPY docs ./docs
COPY data/evaluation ./data/evaluation
COPY deploy/*.py ./deploy/
COPY scripts/run_telegram.py ./scripts/
RUN mkdir -p private_data model_cache deploy/results && chown -R agrogami:agrogami private_data model_cache
USER agrogami
EXPOSE 8000
CMD ["python", "deploy/start_api.py"]

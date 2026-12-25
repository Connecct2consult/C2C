# C2C API image. Built by GitHub Actions (.github/workflows/images.yml) and run by Render, so Render
# spends no build minutes. Holds no secrets: every setting (database, Redis, AI key) comes from the
# host's environment at start-up.
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Dependencies first, so a code-only change reuses this layer.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev

FROM python:3.12-slim
# From Debian's own repository: a font that can show any language in downloaded PDFs (E6-6), and
# Tesseract with its English model, which reads the text in pictures and scanned PDF pages (E7-7).
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core tesseract-ocr \
        tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --system --uid 10001 --no-create-home c2c
WORKDIR /app
COPY --from=build --chown=c2c:c2c /app /app
# Python's own library and our code ship uncompiled; compiling them here instead of at every start
# cuts the free server's wake-up from about 23 to 15 seconds (measured 2026-12-20).
RUN python -m compileall -q /usr/local/lib/python3.12 /app/src
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER c2c
EXPOSE 10000
# Render sets PORT; 10000 is its default.
CMD ["sh", "-c", "exec uvicorn c2c_api.main:app --host 0.0.0.0 --port ${PORT:-10000} --proxy-headers --forwarded-allow-ips '*'"]

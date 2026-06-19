# PhotoVault NL Search Agent — hardened, non-root image.
FROM python:3.12-slim AS base

# Don't write .pyc, unbuffered logs, no pip cache.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install deps first for layer caching.
COPY pyproject.toml ./
RUN pip install --no-cache-dir \
        "fastapi>=0.111" \
        "uvicorn[standard]>=0.30" \
        "httpx>=0.27" \
        "pydantic>=2.7" \
        "pydantic-settings>=2.3" \
        "python-dateutil>=2.9"

COPY app ./app

# Non-root user (matches `user: 10001:10001` in compose). The root FS is mounted
# read-only at runtime; only /tmp is writable (tmpfs).
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser
USER 10001:10001

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

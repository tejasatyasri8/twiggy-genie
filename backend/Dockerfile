# Twiggy Genie Backend (FastAPI + /mcp Streamable HTTP + Order Simulator)
# Build context: backend/
# Example: docker build -f backend/Dockerfile backend
#
# Strict $0 / INR 0 Free-Tier Hosting:
# - Hugging Face Spaces Free Docker (default PORT=7860, non-root UID 1000)
# - Render Free Web Service (injects $PORT dynamically; see ../render.yaml)

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=7860

# Create non-root user (UID 1000 required by Hugging Face Spaces Docker SDK)
RUN useradd --create-home --uid 1000 appuser

WORKDIR /app

# Install Python dependencies first for better layer caching
COPY --chown=appuser:appuser pyproject.toml ./
COPY --chown=appuser:appuser app ./app
COPY --chown=appuser:appuser alembic.ini ./
COPY --chown=appuser:appuser alembic ./alembic
COPY --chown=appuser:appuser scripts ./scripts

RUN pip install --upgrade pip && \
    pip install .

USER appuser

EXPOSE 7860

# Health check using stdlib (no curl package required in slim image)
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '7860'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=4)"

# Single Uvicorn worker matches the in-process SSE broadcaster & simulator advisory safety
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]

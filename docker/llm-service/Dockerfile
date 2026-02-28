# ── Build stage ──────────────────────────────────────────────────
FROM python:3.12-slim AS builder

WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ── Runtime stage ────────────────────────────────────────────────
FROM python:3.12-slim

LABEL maintainer="NETAI Project <netai@nrp.ai>"
LABEL org.opencontainers.image.source="https://github.com/netai/kubernetes-deployment"
LABEL org.opencontainers.image.description="NETAI LLM Service - AI-powered network diagnostics chatbot"

RUN groupadd -r netai && useradd -r -g netai -d /app netai

WORKDIR /app
COPY --from=builder /install /usr/local
COPY app.py .

RUN chown -R netai:netai /app
USER netai

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import httpx; httpx.get('http://localhost:8000/healthz').raise_for_status()"

ENTRYPOINT ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]

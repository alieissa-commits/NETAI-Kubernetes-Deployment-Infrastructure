"""
NETAI LLM Service - Kubernetes-native chatbot interface for network diagnostics.

Integrates with NRP's managed LLM service (Qwen3-VL, GLM-4.7, GPT-OSS) to provide
intelligent network diagnostics assistance via RESTful API.
"""

import os
import logging
import time
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response
import httpx
import uvicorn

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ── Prometheus metrics ──────────────────────────────────────────
REQUEST_COUNT = Counter(
    "llm_requests_total", "Total LLM API requests", ["model", "status"]
)
REQUEST_LATENCY = Histogram(
    "llm_request_duration_seconds", "LLM request latency", ["model"],
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0],
)
TOKEN_COUNT = Counter(
    "llm_tokens_total", "Total tokens processed", ["model", "direction"]
)

# ── Configuration ───────────────────────────────────────────────
LLM_ENDPOINT = os.getenv("LLM_ENDPOINT", "https://llm.nrp.ai/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "qwen3-vl")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "2048"))

SYSTEM_PROMPT = """You are NETAI, an AI-powered network diagnostics assistant for the 
National Research Platform (NRP). You help network operators understand complex network 
behaviors, diagnose anomalies, and provide remediation strategies. You have expertise in:
- perfSONAR measurements (throughput, latency, packet loss, retransmits)
- Traceroute analysis and network path diagnostics
- Network topology and routing
- Common network issues and their resolutions
Provide clear, actionable responses based on network telemetry data."""

# ── FastAPI application ─────────────────────────────────────────
app = FastAPI(
    title="NETAI LLM Service",
    description="AI-powered network diagnostics chatbot for NRP",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request / Response models ───────────────────────────────────
class ChatRequest(BaseModel):
    message: str = Field(..., description="User message for the chatbot")
    model: str = Field(default=DEFAULT_MODEL, description="LLM model to use")
    context: dict | None = Field(default=None, description="Optional network telemetry context")
    conversation_history: list[dict] | None = Field(default=None, description="Previous messages")


class ChatResponse(BaseModel):
    response: str
    model: str
    tokens_used: int
    latency_ms: float
    timestamp: str


class HealthResponse(BaseModel):
    status: str
    version: str
    uptime_seconds: float
    llm_endpoint: str


START_TIME = time.time()


# ── Endpoints ───────────────────────────────────────────────────
@app.get("/healthz", response_model=HealthResponse)
async def health():
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        uptime_seconds=round(time.time() - START_TIME, 2),
        llm_endpoint=LLM_ENDPOINT,
    )


@app.get("/readyz")
async def ready():
    return {"status": "ready"}


@app.get("/metrics")
async def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/api/v1/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Send a message to the LLM and get a network diagnostics response."""
    start = time.time()
    model = request.model or DEFAULT_MODEL

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    # Inject network telemetry context if provided
    if request.context:
        context_msg = f"Current network telemetry data:\n{_format_context(request.context)}"
        messages.append({"role": "system", "content": context_msg})

    # Add conversation history
    if request.conversation_history:
        messages.extend(request.conversation_history)

    messages.append({"role": "user", "content": request.message})

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{LLM_ENDPOINT}/chat/completions",
                headers={"Authorization": f"Bearer {LLM_API_KEY}"},
                json={
                    "model": model,
                    "messages": messages,
                    "max_tokens": MAX_TOKENS,
                    "temperature": 0.7,
                },
            )
            resp.raise_for_status()
            data = resp.json()

        answer = data["choices"][0]["message"]["content"]
        tokens = data.get("usage", {}).get("total_tokens", 0)
        latency = (time.time() - start) * 1000

        REQUEST_COUNT.labels(model=model, status="success").inc()
        REQUEST_LATENCY.labels(model=model).observe(latency / 1000)
        TOKEN_COUNT.labels(model=model, direction="total").inc(tokens)

        return ChatResponse(
            response=answer,
            model=model,
            tokens_used=tokens,
            latency_ms=round(latency, 2),
            timestamp=datetime.utcnow().isoformat(),
        )

    except httpx.HTTPStatusError as exc:
        REQUEST_COUNT.labels(model=model, status="error").inc()
        logger.error("LLM API error: %s", exc.response.text)
        raise HTTPException(status_code=502, detail="LLM service error") from exc
    except Exception as exc:
        REQUEST_COUNT.labels(model=model, status="error").inc()
        logger.error("Unexpected error: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error") from exc


@app.get("/api/v1/models")
async def list_models():
    """List available LLM models."""
    return {
        "models": [
            {"id": "qwen3-vl", "name": "Qwen3-VL", "provider": "NRP"},
            {"id": "glm-4.7", "name": "GLM-4.7", "provider": "NRP"},
            {"id": "gpt-oss", "name": "GPT-OSS", "provider": "NRP"},
        ]
    }


def _format_context(context: dict) -> str:
    """Format network telemetry context for LLM consumption."""
    lines = []
    for key, value in context.items():
        if isinstance(value, dict):
            lines.append(f"  {key}:")
            for k, v in value.items():
                lines.append(f"    {k}: {v}")
        else:
            lines.append(f"  {key}: {value}")
    return "\n".join(lines)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)

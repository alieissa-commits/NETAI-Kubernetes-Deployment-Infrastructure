"""
NETAI Anomaly Detector - Deep learning model serving for network anomaly detection.

Provides real-time inference for detecting network anomalies in perfSONAR telemetry,
including slow links, high packet loss, excessive retransmits, and failed tests.
Deployed as GPU-enabled Kubernetes workload for model training and inference.
"""

import os
import logging
import time
from datetime import datetime

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response
import uvicorn

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ── Prometheus metrics ──────────────────────────────────────────
INFERENCE_COUNT = Counter(
    "anomaly_inference_total", "Total anomaly detection inferences", ["status"]
)
INFERENCE_LATENCY = Histogram(
    "anomaly_inference_duration_seconds", "Inference latency",
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5],
)
ANOMALIES_DETECTED = Counter(
    "anomalies_detected_total", "Total anomalies detected", ["severity", "type"]
)
MODEL_LOADED = Gauge("anomaly_model_loaded", "Whether model is loaded (1=yes, 0=no)")

# ── Configuration ───────────────────────────────────────────────
MODEL_PATH = os.getenv("MODEL_PATH", "/models/anomaly_detector.pt")
ANOMALY_THRESHOLD = float(os.getenv("ANOMALY_THRESHOLD", "0.85"))
DEVICE = os.getenv("DEVICE", "cpu")  # "cpu" or "cuda"

app = FastAPI(
    title="NETAI Anomaly Detector",
    description="Deep learning-based network anomaly detection service",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

START_TIME = time.time()


# ── Data models ─────────────────────────────────────────────────
class NetworkMetrics(BaseModel):
    """Input metrics from perfSONAR measurements."""
    throughput_mbps: float = Field(..., description="End-to-end throughput in Mbps")
    latency_ms: float = Field(..., description="Round-trip latency in milliseconds")
    packet_loss_pct: float = Field(..., description="Packet loss percentage")
    retransmits: int = Field(default=0, description="Number of TCP retransmits")
    jitter_ms: float = Field(default=0.0, description="Jitter in milliseconds")
    source_ip: str = Field(default="", description="Source endpoint IP")
    dest_ip: str = Field(default="", description="Destination endpoint IP")
    timestamp: str | None = Field(default=None, description="Measurement timestamp")


class AnomalyResult(BaseModel):
    is_anomaly: bool
    anomaly_score: float
    anomaly_type: str | None
    severity: str
    explanation: str
    recommendations: list[str]
    inference_time_ms: float
    timestamp: str


class BatchRequest(BaseModel):
    metrics: list[NetworkMetrics]


class BatchResponse(BaseModel):
    results: list[AnomalyResult]
    total_anomalies: int
    processing_time_ms: float


class ModelInfo(BaseModel):
    name: str
    version: str
    device: str
    threshold: float
    loaded: bool


# ── Anomaly detection logic ─────────────────────────────────────
class AnomalyDetectorModel:
    """
    Lightweight anomaly detection using statistical thresholds + scoring.
    In production, this would load a trained PyTorch autoencoder or LSTM model.
    """

    THRESHOLDS = {
        "throughput_low": 100.0,      # Mbps
        "latency_high": 50.0,         # ms
        "packet_loss_high": 0.1,      # percentage
        "retransmits_high": 100,
        "jitter_high": 10.0,          # ms
    }

    def __init__(self):
        self.loaded = True
        MODEL_LOADED.set(1)
        logger.info("Anomaly detection model initialized (device=%s)", DEVICE)

    def predict(self, metrics: NetworkMetrics) -> AnomalyResult:
        start = time.time()
        scores = []
        anomaly_types = []

        # Throughput anomaly
        if metrics.throughput_mbps < self.THRESHOLDS["throughput_low"]:
            score = 1.0 - (metrics.throughput_mbps / self.THRESHOLDS["throughput_low"])
            scores.append(score)
            anomaly_types.append("low_throughput")

        # Latency anomaly
        if metrics.latency_ms > self.THRESHOLDS["latency_high"]:
            score = min(1.0, metrics.latency_ms / (self.THRESHOLDS["latency_high"] * 5))
            scores.append(score)
            anomaly_types.append("high_latency")

        # Packet loss anomaly
        if metrics.packet_loss_pct > self.THRESHOLDS["packet_loss_high"]:
            score = min(1.0, metrics.packet_loss_pct / 5.0)
            scores.append(score)
            anomaly_types.append("packet_loss")

        # Retransmit anomaly
        if metrics.retransmits > self.THRESHOLDS["retransmits_high"]:
            score = min(1.0, metrics.retransmits / 1000)
            scores.append(score)
            anomaly_types.append("excessive_retransmits")

        # Jitter anomaly
        if metrics.jitter_ms > self.THRESHOLDS["jitter_high"]:
            score = min(1.0, metrics.jitter_ms / 50.0)
            scores.append(score)
            anomaly_types.append("high_jitter")

        anomaly_score = max(scores) if scores else 0.0
        is_anomaly = anomaly_score >= ANOMALY_THRESHOLD
        primary_type = anomaly_types[np.argmax(scores)] if scores else None
        severity = self._classify_severity(anomaly_score)
        explanation = self._generate_explanation(metrics, anomaly_types, anomaly_score)
        recommendations = self._generate_recommendations(anomaly_types)

        elapsed = (time.time() - start) * 1000

        if is_anomaly and primary_type:
            ANOMALIES_DETECTED.labels(severity=severity, type=primary_type).inc()

        return AnomalyResult(
            is_anomaly=is_anomaly,
            anomaly_score=round(anomaly_score, 4),
            anomaly_type=primary_type,
            severity=severity,
            explanation=explanation,
            recommendations=recommendations,
            inference_time_ms=round(elapsed, 2),
            timestamp=datetime.utcnow().isoformat(),
        )

    @staticmethod
    def _classify_severity(score: float) -> str:
        if score >= 0.9:
            return "critical"
        if score >= 0.7:
            return "warning"
        if score >= 0.5:
            return "minor"
        return "normal"

    @staticmethod
    def _generate_explanation(metrics: NetworkMetrics, types: list, score: float) -> str:
        if not types:
            return "All network metrics are within normal parameters."
        parts = []
        if "low_throughput" in types:
            parts.append(f"throughput is {metrics.throughput_mbps:.1f} Mbps (below 100 Mbps threshold)")
        if "high_latency" in types:
            parts.append(f"latency is {metrics.latency_ms:.1f} ms (above 50 ms threshold)")
        if "packet_loss" in types:
            parts.append(f"packet loss is {metrics.packet_loss_pct:.2f}% (above 0.1% threshold)")
        if "excessive_retransmits" in types:
            parts.append(f"retransmits count is {metrics.retransmits} (above 100 threshold)")
        if "high_jitter" in types:
            parts.append(f"jitter is {metrics.jitter_ms:.1f} ms (above 10 ms threshold)")
        return f"Anomaly detected (score: {score:.2f}): " + "; ".join(parts) + "."

    @staticmethod
    def _generate_recommendations(types: list) -> list[str]:
        recs = []
        if "low_throughput" in types:
            recs.append("Check for network congestion or misconfigured QoS policies")
            recs.append("Verify MTU settings along the network path")
        if "high_latency" in types:
            recs.append("Run traceroute to identify slow hops")
            recs.append("Check for routing changes or suboptimal paths")
        if "packet_loss" in types:
            recs.append("Inspect interface error counters on intermediate switches")
            recs.append("Check for CRC errors or failing optics")
        if "excessive_retransmits" in types:
            recs.append("Verify TCP window scaling settings")
            recs.append("Check for buffer bloat on intermediate devices")
        if "high_jitter" in types:
            recs.append("Investigate queuing policies on intermediate routers")
        return recs if recs else ["No action required — all metrics are within normal ranges."]


detector = AnomalyDetectorModel()


# ── Endpoints ───────────────────────────────────────────────────
@app.get("/healthz")
async def health():
    return {
        "status": "healthy",
        "version": "1.0.0",
        "uptime_seconds": round(time.time() - START_TIME, 2),
        "model_loaded": detector.loaded,
        "device": DEVICE,
    }


@app.get("/readyz")
async def ready():
    if not detector.loaded:
        raise HTTPException(status_code=503, detail="Model not loaded")
    return {"status": "ready"}


@app.get("/metrics")
async def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/api/v1/detect", response_model=AnomalyResult)
async def detect_anomaly(metrics: NetworkMetrics):
    """Run anomaly detection on a single set of network metrics."""
    try:
        result = detector.predict(metrics)
        INFERENCE_COUNT.labels(status="success").inc()
        INFERENCE_LATENCY.observe(result.inference_time_ms / 1000)
        return result
    except Exception as exc:
        INFERENCE_COUNT.labels(status="error").inc()
        logger.error("Inference error: %s", exc)
        raise HTTPException(status_code=500, detail="Inference failed") from exc


@app.post("/api/v1/detect/batch", response_model=BatchResponse)
async def detect_batch(request: BatchRequest):
    """Run anomaly detection on a batch of network metrics."""
    start = time.time()
    results = []
    for m in request.metrics:
        results.append(detector.predict(m))
    elapsed = (time.time() - start) * 1000
    return BatchResponse(
        results=results,
        total_anomalies=sum(1 for r in results if r.is_anomaly),
        processing_time_ms=round(elapsed, 2),
    )


@app.get("/api/v1/model", response_model=ModelInfo)
async def model_info():
    """Get information about the loaded anomaly detection model."""
    return ModelInfo(
        name="netai-anomaly-detector",
        version="1.0.0",
        device=DEVICE,
        threshold=ANOMALY_THRESHOLD,
        loaded=detector.loaded,
    )


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)

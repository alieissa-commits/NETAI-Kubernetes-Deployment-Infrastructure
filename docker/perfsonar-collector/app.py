"""
NETAI perfSONAR Collector - Collects network telemetry from perfSONAR endpoints.

Periodically fetches throughput, latency, packet loss, and traceroute data from
perfSONAR measurement archives and stores them for analysis by the anomaly
detection and LLM services.
"""

import os
import logging
import time
import sqlite3
from datetime import datetime, timedelta
from contextlib import contextmanager

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from prometheus_client import Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response
import httpx
import uvicorn

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ── Prometheus metrics ──────────────────────────────────────────
COLLECTION_COUNT = Counter(
    "perfsonar_collections_total", "Total data collections", ["endpoint", "status"]
)
COLLECTION_LATENCY = Histogram(
    "perfsonar_collection_duration_seconds", "Collection latency", ["endpoint"]
)
MEASUREMENTS_STORED = Counter(
    "perfsonar_measurements_stored_total", "Total measurements stored", ["type"]
)
ENDPOINTS_MONITORED = Gauge(
    "perfsonar_endpoints_monitored", "Number of perfSONAR endpoints being monitored"
)

# ── Configuration ───────────────────────────────────────────────
DB_PATH = os.getenv("DB_PATH", "/data/perfsonar.db")
PERFSONAR_ENDPOINTS = os.getenv("PERFSONAR_ENDPOINTS", "").split(",") if os.getenv("PERFSONAR_ENDPOINTS") else []
COLLECTION_INTERVAL = int(os.getenv("COLLECTION_INTERVAL", "300"))  # 5 minutes

app = FastAPI(
    title="NETAI perfSONAR Collector",
    description="Network telemetry collection from perfSONAR endpoints",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

START_TIME = time.time()


# ── Database ────────────────────────────────────────────────────
def init_db():
    """Initialize the SQLite database for telemetry storage."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True) if os.path.dirname(DB_PATH) else None
    conn = sqlite3.connect(DB_PATH)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS throughput_measurements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            destination TEXT NOT NULL,
            throughput_bps REAL NOT NULL,
            timestamp TEXT NOT NULL,
            tool TEXT DEFAULT 'iperf3',
            collected_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS latency_measurements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            destination TEXT NOT NULL,
            min_rtt_ms REAL,
            mean_rtt_ms REAL,
            max_rtt_ms REAL,
            loss_pct REAL DEFAULT 0.0,
            timestamp TEXT NOT NULL,
            tool TEXT DEFAULT 'owamp',
            collected_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS traceroute_measurements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            destination TEXT NOT NULL,
            hops TEXT NOT NULL,  -- JSON array of hops
            path_mtu INTEGER,
            timestamp TEXT NOT NULL,
            collected_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS collection_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            endpoint TEXT NOT NULL,
            status TEXT NOT NULL,
            measurements_count INTEGER DEFAULT 0,
            duration_ms REAL,
            error_message TEXT,
            collected_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_throughput_ts ON throughput_measurements(timestamp);
        CREATE INDEX IF NOT EXISTS idx_latency_ts ON latency_measurements(timestamp);
        CREATE INDEX IF NOT EXISTS idx_traceroute_ts ON traceroute_measurements(timestamp);
        CREATE INDEX IF NOT EXISTS idx_collection_log_ts ON collection_log(collected_at);
    """)
    conn.close()
    logger.info("Database initialized at %s", DB_PATH)


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


init_db()
ENDPOINTS_MONITORED.set(len(PERFSONAR_ENDPOINTS))


# ── Data models ─────────────────────────────────────────────────
class ThroughputRecord(BaseModel):
    source: str
    destination: str
    throughput_bps: float
    timestamp: str
    tool: str = "iperf3"


class LatencyRecord(BaseModel):
    source: str
    destination: str
    min_rtt_ms: float
    mean_rtt_ms: float
    max_rtt_ms: float
    loss_pct: float = 0.0
    timestamp: str
    tool: str = "owamp"


class CollectionStatus(BaseModel):
    endpoint: str
    status: str
    measurements_count: int
    duration_ms: float
    collected_at: str


# ── Endpoints ───────────────────────────────────────────────────
@app.get("/healthz")
async def health():
    return {
        "status": "healthy",
        "version": "1.0.0",
        "uptime_seconds": round(time.time() - START_TIME, 2),
        "db_path": DB_PATH,
        "endpoints_monitored": len(PERFSONAR_ENDPOINTS),
    }


@app.get("/readyz")
async def ready():
    try:
        with get_db() as conn:
            conn.execute("SELECT 1")
        return {"status": "ready"}
    except Exception:
        return Response(status_code=503, content='{"status": "not ready"}')


@app.get("/metrics")
async def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/v1/throughput")
async def get_throughput(
    source: str = Query(default=None),
    destination: str = Query(default=None),
    hours: int = Query(default=24, ge=1, le=168),
    limit: int = Query(default=100, ge=1, le=1000),
):
    """Query throughput measurements."""
    since = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
    query = "SELECT * FROM throughput_measurements WHERE timestamp >= ?"
    params: list = [since]
    if source:
        query += " AND source = ?"
        params.append(source)
    if destination:
        query += " AND destination = ?"
        params.append(destination)
    query += " ORDER BY timestamp DESC LIMIT ?"
    params.append(limit)

    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()
    return {"measurements": [dict(r) for r in rows], "count": len(rows)}


@app.get("/api/v1/latency")
async def get_latency(
    source: str = Query(default=None),
    destination: str = Query(default=None),
    hours: int = Query(default=24, ge=1, le=168),
    limit: int = Query(default=100, ge=1, le=1000),
):
    """Query latency measurements."""
    since = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
    query = "SELECT * FROM latency_measurements WHERE timestamp >= ?"
    params: list = [since]
    if source:
        query += " AND source = ?"
        params.append(source)
    if destination:
        query += " AND destination = ?"
        params.append(destination)
    query += " ORDER BY timestamp DESC LIMIT ?"
    params.append(limit)

    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()
    return {"measurements": [dict(r) for r in rows], "count": len(rows)}


@app.get("/api/v1/traceroutes")
async def get_traceroutes(
    source: str = Query(default=None),
    destination: str = Query(default=None),
    hours: int = Query(default=24, ge=1, le=168),
    limit: int = Query(default=50, ge=1, le=500),
):
    """Query traceroute measurements."""
    since = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
    query = "SELECT * FROM traceroute_measurements WHERE timestamp >= ?"
    params: list = [since]
    if source:
        query += " AND source = ?"
        params.append(source)
    if destination:
        query += " AND destination = ?"
        params.append(destination)
    query += " ORDER BY timestamp DESC LIMIT ?"
    params.append(limit)

    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()
    return {"measurements": [dict(r) for r in rows], "count": len(rows)}


@app.get("/api/v1/collection/status")
async def collection_status(limit: int = Query(default=20, ge=1, le=100)):
    """Get recent collection job statuses."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM collection_log ORDER BY collected_at DESC LIMIT ?",
            [limit],
        ).fetchall()
    return {"logs": [dict(r) for r in rows]}


@app.get("/api/v1/endpoints")
async def list_endpoints():
    """List monitored perfSONAR endpoints."""
    return {
        "endpoints": PERFSONAR_ENDPOINTS,
        "count": len(PERFSONAR_ENDPOINTS),
    }


@app.get("/api/v1/stats")
async def stats():
    """Get telemetry database statistics."""
    with get_db() as conn:
        throughput_count = conn.execute("SELECT COUNT(*) FROM throughput_measurements").fetchone()[0]
        latency_count = conn.execute("SELECT COUNT(*) FROM latency_measurements").fetchone()[0]
        traceroute_count = conn.execute("SELECT COUNT(*) FROM traceroute_measurements").fetchone()[0]
    return {
        "throughput_measurements": throughput_count,
        "latency_measurements": latency_count,
        "traceroute_measurements": traceroute_count,
        "total": throughput_count + latency_count + traceroute_count,
        "db_path": DB_PATH,
    }


@app.post("/api/v1/collect")
async def trigger_collection():
    """Manually trigger a data collection from all endpoints."""
    results = []
    for endpoint in PERFSONAR_ENDPOINTS:
        start = time.time()
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(f"{endpoint}/esmond/perfsonar/archive/")
                count = len(resp.json()) if resp.status_code == 200 else 0

            elapsed = (time.time() - start) * 1000
            COLLECTION_COUNT.labels(endpoint=endpoint, status="success").inc()
            COLLECTION_LATENCY.labels(endpoint=endpoint).observe(elapsed / 1000)

            with get_db() as conn:
                conn.execute(
                    "INSERT INTO collection_log (endpoint, status, measurements_count, duration_ms, collected_at) VALUES (?, ?, ?, ?, ?)",
                    [endpoint, "success", count, elapsed, datetime.utcnow().isoformat()],
                )

            results.append(CollectionStatus(
                endpoint=endpoint, status="success",
                measurements_count=count, duration_ms=round(elapsed, 2),
                collected_at=datetime.utcnow().isoformat(),
            ))
        except Exception as exc:
            elapsed = (time.time() - start) * 1000
            COLLECTION_COUNT.labels(endpoint=endpoint, status="error").inc()
            logger.error("Collection from %s failed: %s", endpoint, exc)

            with get_db() as conn:
                conn.execute(
                    "INSERT INTO collection_log (endpoint, status, duration_ms, error_message, collected_at) VALUES (?, ?, ?, ?, ?)",
                    [endpoint, "error", elapsed, str(exc), datetime.utcnow().isoformat()],
                )

            results.append(CollectionStatus(
                endpoint=endpoint, status="error",
                measurements_count=0, duration_ms=round(elapsed, 2),
                collected_at=datetime.utcnow().isoformat(),
            ))

    return {"results": results, "total_endpoints": len(PERFSONAR_ENDPOINTS)}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8002)

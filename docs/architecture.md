# Architecture Overview

## System Architecture

The NETAI platform follows a **microservices architecture** deployed on Kubernetes, with each component running as an independent, scalable service.

### Component Interaction

```
                              ┌──────────────────┐
                              │   NRP LLM API    │
                              │  (llm.nrp.ai)   │
                              └────────▲─────────┘
                                       │ HTTPS
┌──────────────────────────────────────┼─────────────────────────────────────┐
│  Kubernetes Cluster                  │                                      │
│                                      │                                      │
│  ┌───────────┐    ┌─────────────────┴────────────┐    ┌───────────────┐   │
│  │  Ingress  │───▶│   Diagnostics Dashboard       │───▶│  perfSONAR    │   │
│  │           │    │   :8080                        │    │  Collector    │   │
│  └───────────┘    │                                │    │  :8002        │   │
│                   │  - Serves web UI               │    │               │   │
│                   │  - Proxies chat to LLM service │    │  - Fetches    │   │
│                   │  - Displays metrics             │    │    telemetry  │   │
│                   │  - Shows anomaly alerts         │    │  - Stores in  │   │
│                   └───────┬──────────┬─────────────┘    │    SQLite     │   │
│                           │          │                   └───────┬───────┘   │
│                    ┌──────▼──┐  ┌────▼───────────┐              │           │
│                    │  LLM    │  │    Anomaly      │              │           │
│                    │ Service │  │   Detector      │◀─────────────┘           │
│                    │ :8000   │  │   :8001         │     feeds data           │
│                    │         │  │   [GPU Pod]     │                          │
│                    └─────────┘  └────────────────┘                          │
│                                                                              │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  Infrastructure Layer                                                  │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌─────────┐  ┌──────────────┐  │  │
│  │  │  Prometheus   │  │   Grafana    │  │  RBAC   │  │ NetworkPolicy│  │  │
│  │  │  + Alerts     │  │  Dashboards  │  │         │  │              │  │  │
│  │  └──────────────┘  └──────────────┘  └─────────┘  └──────────────┘  │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
│                                                                              │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  Storage Layer                                                         │  │
│  │  ┌─────────────────────┐  ┌─────────────────────┐                    │  │
│  │  │  PVC: Model Storage  │  │  PVC: Telemetry DB   │                    │  │
│  │  │  (10Gi, RWO)         │  │  (20Gi, RWO)         │                    │  │
│  │  └─────────────────────┘  └─────────────────────┘                    │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────────┘

External:
  ┌─────────────────┐
  │  perfSONAR       │  Network measurement endpoints
  │  Endpoints       │  (throughput, latency, traceroute)
  └─────────────────┘
```

## Design Principles

### 1. Cloud-Native & Kubernetes-First
- All services are containerized with multi-stage Docker builds
- Deployed via Helm charts with configurable values
- Uses Kubernetes-native features: Deployments, Services, CronJobs, PVCs, HPA

### 2. Security by Default
- **Non-root containers**: All pods run as UID 1000
- **Pod Security Standards**: Namespace enforces `restricted` policy
- **NetworkPolicies**: Traffic is restricted to only necessary paths
- **RBAC**: Minimal permissions via Role and RoleBinding
- **No hardcoded secrets**: API keys injected via Kubernetes Secrets

### 3. Observability
- **Prometheus metrics** exposed on every service (`/metrics` endpoint)
- **Structured health checks**: `/healthz` (liveness) and `/readyz` (readiness)
- **Custom alerting rules** for each component
- **Grafana dashboards** for platform overview and GPU metrics

### 4. Scalability
- **Horizontal Pod Autoscaler** for the LLM service
- **GPU pod scheduling** for compute-intensive anomaly detection
- **Configurable replicas** per environment (dev: 1, production: 2-3)
- **Resource quotas and limits** to prevent noisy-neighbor issues

### 5. Separation of Concerns
- **Helm values files** for environment-specific configuration
- **Kustomize overlays** for namespace-level resource management
- **Makefile targets** for common operational tasks

## Data Flow

1. **perfSONAR Collector** fetches network telemetry (throughput, latency, traceroute) from measurement endpoints
2. Data is stored in a **SQLite database** on persistent volume
3. **Anomaly Detector** analyzes metrics using ML models (GPU-accelerated when available)
4. **LLM Service** provides natural language explanations via NRP's managed LLM API
5. **Diagnostics Dashboard** aggregates everything into a web interface

## Networking

| Source | Destination | Port | Purpose |
|--------|------------|------|---------|
| Ingress | Dashboard | 8080 | External web access |
| Dashboard | LLM Service | 8000 | Chat proxy |
| Dashboard | Anomaly Detector | 8001 | Status checks |
| Dashboard | perfSONAR Collector | 8002 | Telemetry queries |
| LLM Service | NRP LLM API | 443 | LLM inference |
| perfSONAR Collector | perfSONAR endpoints | 443 | Data collection |
| Prometheus | All services | */metrics | Metrics scraping |

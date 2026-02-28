# Monitoring Guide

Comprehensive monitoring and observability for the NETAI platform using Prometheus and Grafana.

## Overview

The monitoring stack provides:

- **Metrics collection** from all NETAI services via Prometheus
- **Custom dashboards** in Grafana for platform and GPU monitoring
- **Alerting rules** for proactive issue detection
- **Service discovery** via Kubernetes ServiceMonitor

## Architecture

```
┌─────────────────┐     ┌───────────────┐     ┌───────────────┐
│  NETAI Services  │────▶│  Prometheus   │────▶│   Grafana     │
│  /metrics        │     │  (scrape)     │     │  (visualize)  │
└─────────────────┘     └───────┬───────┘     └───────────────┘
                                │
                        ┌───────▼───────┐
                        │ Alertmanager  │
                        │ (notify)      │
                        └───────────────┘
```

## Deploying the Monitoring Stack

### Automated Setup

```bash
make deploy-monitoring
```

### Manual Setup

```bash
# Add Prometheus Helm repo
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

# Install kube-prometheus-stack
helm upgrade --install prometheus prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace \
  --values monitoring/kube-prometheus-stack-values.yaml \
  --wait --timeout 10m

# Import Grafana dashboards
make import-dashboards
```

## Accessing Dashboards

### Grafana

```bash
make port-forward-grafana
# Open http://localhost:3000
# Credentials: admin / netai-admin
```

### Prometheus UI

```bash
kubectl port-forward -n monitoring svc/prometheus-kube-prometheus-prometheus 9090:9090
# Open http://localhost:9090
```

## Custom Dashboards

### NETAI Platform Overview

**Location**: Grafana → NETAI folder → NETAI Platform Overview

Panels:
| Panel | Description |
|-------|-------------|
| LLM Requests/sec | Rate of LLM API calls |
| LLM Error Rate | Percentage of failed LLM requests |
| Anomalies Detected (1h) | Number of anomalies in the last hour |
| perfSONAR Collections (1h) | Successful data collections |
| LLM Request Latency | p50/p95/p99 response times |
| LLM Token Usage | Tokens processed by model |
| Anomaly Detection Latency | p95 inference latency |
| Anomalies by Severity | Breakdown of critical/warning/minor |
| Collection Success Rate | Gauge showing collection reliability |
| Pod CPU/Memory Usage | Per-pod resource consumption |

### NETAI GPU Metrics

**Location**: Grafana → NETAI folder → NETAI GPU Metrics

Panels:
| Panel | Description |
|-------|-------------|
| GPU Utilization | Current GPU compute usage |
| GPU Memory Used | Framebuffer memory percentage |
| GPU Temperature | GPU core temperature |
| GPU Utilization Over Time | Historical GPU usage |
| GPU Memory Usage Over Time | Historical memory trends |
| GPU Power Usage | Wattage consumption |
| GPU SM Clock | Streaming multiprocessor frequency |

## Service Metrics

Each NETAI service exposes Prometheus metrics at the `/metrics` endpoint:

### LLM Service (`:8000/metrics`)

| Metric | Type | Description |
|--------|------|-------------|
| `llm_requests_total` | Counter | Total LLM API requests (by model, status) |
| `llm_request_duration_seconds` | Histogram | Request latency (by model) |
| `llm_tokens_total` | Counter | Tokens processed (by model, direction) |

### Anomaly Detector (`:8001/metrics`)

| Metric | Type | Description |
|--------|------|-------------|
| `anomaly_inference_total` | Counter | Total inferences (by status) |
| `anomaly_inference_duration_seconds` | Histogram | Inference latency |
| `anomalies_detected_total` | Counter | Anomalies found (by severity, type) |
| `anomaly_model_loaded` | Gauge | Model load status (0/1) |

### Diagnostics Dashboard (`:8080/metrics`)

| Metric | Type | Description |
|--------|------|-------------|
| `dashboard_page_views_total` | Counter | Page views (by page) |
| `dashboard_api_calls_total` | Counter | API calls (by endpoint, status) |
| `dashboard_api_duration_seconds` | Histogram | API response latency |

### perfSONAR Collector (`:8002/metrics`)

| Metric | Type | Description |
|--------|------|-------------|
| `perfsonar_collections_total` | Counter | Data collections (by endpoint, status) |
| `perfsonar_collection_duration_seconds` | Histogram | Collection latency |
| `perfsonar_measurements_stored_total` | Counter | Measurements stored (by type) |
| `perfsonar_endpoints_monitored` | Gauge | Number of monitored endpoints |

## Alerting Rules

### LLM Service Alerts

| Alert | Condition | Severity |
|-------|-----------|----------|
| LLMServiceHighErrorRate | Error rate > 10% for 5m | Warning |
| LLMServiceHighLatency | p95 latency > 30s for 5m | Warning |

### Anomaly Detector Alerts

| Alert | Condition | Severity |
|-------|-----------|----------|
| AnomalyDetectorDown | Service unreachable for 3m | Critical |
| HighAnomalyRate | Critical anomalies elevated for 10m | Warning |
| AnomalyModelNotLoaded | Model not loaded for 2m | Critical |

### perfSONAR Collector Alerts

| Alert | Condition | Severity |
|-------|-----------|----------|
| PerfSONARCollectionFailures | > 30% failure rate for 15m | Warning |
| PerfSONARNoCollections | No collections in 30m | Warning |

### Infrastructure Alerts

| Alert | Condition | Severity |
|-------|-----------|----------|
| NetAIPodCrashLooping | Pod restarting frequently | Critical |
| NetAIHighMemoryUsage | Memory > 90% of limit | Warning |
| NetAIPVCNearlyFull | PVC > 85% capacity | Warning |

## ServiceMonitor Configuration

The Helm chart creates a `ServiceMonitor` resource that configures Prometheus to scrape all NETAI services:

```yaml
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: netai
spec:
  selector:
    matchLabels:
      app.kubernetes.io/part-of: netai
  endpoints:
    - port: http
      path: /metrics
      interval: 30s
```

## Useful PromQL Queries

```promql
# LLM request rate by model
sum(rate(llm_requests_total[5m])) by (model)

# Anomaly detection success rate
sum(rate(anomaly_inference_total{status="success"}[5m]))
/ sum(rate(anomaly_inference_total[5m]))

# perfSONAR collection success rate
sum(rate(perfsonar_collections_total{status="success"}[1h]))
/ sum(rate(perfsonar_collections_total[1h]))

# Total anomalies in last 24 hours
sum(increase(anomalies_detected_total[24h]))

# Average LLM latency (p95)
histogram_quantile(0.95, sum(rate(llm_request_duration_seconds_bucket[5m])) by (le))
```

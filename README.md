# 🌐 NETAI Kubernetes Deployment & Infrastructure

**AI-Powered Network Anomaly Detection Platform for the National Research Platform**

[![Helm Lint](https://img.shields.io/badge/helm-lint%20passing-success)](helm/netai/)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![Kubernetes](https://img.shields.io/badge/kubernetes-1.28+-blue.svg)](https://kubernetes.io/)
[![GPU Support](https://img.shields.io/badge/GPU-NVIDIA%20CUDA-76B900.svg)](docs/gpu-setup.md)

---

## Overview

This repository provides production-ready **Kubernetes infrastructure** for deploying the NETAI platform — an AI-powered network anomaly detection and diagnostics system for the [National Research Platform (NRP)](https://nrp.ai/).

The infrastructure deploys four containerized microservices orchestrated via Helm, with GPU support, persistent storage, CI/CD pipelines, and comprehensive monitoring.

### Platform Components

| Component | Description | Port |
|-----------|-------------|------|
| **LLM Service** | Chatbot interface integrating NRP's managed LLM service (Qwen3-VL, GLM-4.7, GPT-OSS) | 8000 |
| **Anomaly Detector** | Deep learning model serving for network anomaly detection | 8001 |
| **Diagnostics Dashboard** | Web UI with network topology visualization and AI assistant | 8080 |
| **perfSONAR Collector** | Network telemetry collection from perfSONAR endpoints | 8002 |

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                    Kubernetes Cluster (NRP)                        │
│                                                                    │
│  ┌─────────────┐  ┌──────────────────┐  ┌─────────────────────┐  │
│  │  Ingress     │  │   Prometheus     │  │     Grafana          │  │
│  │  Controller  │  │   + Alertmanager │  │   (Dashboards)       │  │
│  └──────┬───────┘  └────────┬─────────┘  └─────────────────────┘  │
│         │                   │ scrape                               │
│  ┌──────▼─────────────────────────────────────────────────────┐   │
│  │                    NETAI Namespace                           │   │
│  │                                                              │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  │   │
│  │  │  LLM Service  │  │   Anomaly    │  │    perfSONAR     │  │   │
│  │  │  (FastAPI)    │  │  Detector    │  │    Collector     │  │   │
│  │  │  Port: 8000   │  │  Port: 8001  │  │    Port: 8002   │  │   │
│  │  │               │  │  [GPU Pod]   │  │                  │  │   │
│  │  └───────┬───────┘  └──────┬───────┘  └────────┬─────────┘  │   │
│  │          │                  │                    │            │   │
│  │  ┌───────▼──────────────────▼────────────────────▼─────────┐ │   │
│  │  │              Diagnostics Dashboard                       │ │   │
│  │  │              (FastAPI + Web UI)   Port: 8080             │ │   │
│  │  └─────────────────────────────────────────────────────────┘ │   │
│  │                                                              │   │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │   │
│  │  │ PVC: Models  │  │ PVC: Data   │  │ CronJob: Collector  │ │   │
│  │  │ (10Gi)       │  │ (20Gi)      │  │ (every 5 min)       │ │   │
│  │  └─────────────┘  └─────────────┘  └─────────────────────┘ │   │
│  └──────────────────────────────────────────────────────────────┘   │
│                                                                    │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │  External Services                                            │  │
│  │  • NRP LLM API (llm.nrp.ai)                                 │  │
│  │  • perfSONAR Endpoints                                        │  │
│  └──────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────┘
```

See [docs/architecture.md](docs/architecture.md) for detailed architecture documentation.

---

## Quick Start

### Prerequisites

- **Kubernetes** 1.28+ cluster
- **Helm** 3.12+
- **kubectl** configured for your cluster
- **Docker** (for building images)
- *(Optional)* NVIDIA GPU nodes with device plugin for GPU workloads

### 1. Clone & Setup

```bash
git clone https://github.com/netai/kubernetes-deployment.git
cd kubernetes-deployment

# Initial cluster setup (namespace, monitoring, GPU checks)
make setup
# or: bash scripts/setup.sh
```

### 2. Build & Push Images

```bash
# Build all Docker images
make build

# Push to container registry
make push
```

### 3. Deploy

```bash
# Deploy with default values (CPU mode)
make deploy

# Deploy with GPU support
make deploy-gpu

# Deploy production configuration
make deploy-prod
```

### 4. Verify

```bash
# Check deployment status
make status

# Access the dashboard
make port-forward-dashboard
# Open http://localhost:8080

# Access Grafana
make port-forward-grafana
# Open http://localhost:3000
```

---

## Repository Structure

```
.
├── docker/                          # Containerized microservices
│   ├── llm-service/                 #   LLM chatbot service
│   ├── anomaly-detector/            #   ML anomaly detection
│   ├── diagnostics-dashboard/       #   Web dashboard
│   └── perfsonar-collector/         #   Network telemetry collection
│
├── helm/netai/                      # Helm chart
│   ├── Chart.yaml                   #   Chart metadata
│   ├── values.yaml                  #   Default values
│   ├── values-production.yaml       #   Production overrides
│   ├── values-gpu.yaml              #   GPU-enabled overrides
│   ├── templates/                   #   Kubernetes templates
│   │   ├── llm-service/             #     Deployment, Service, HPA
│   │   ├── anomaly-detector/        #     Deployment, Service
│   │   ├── diagnostics-dashboard/   #     Deployment, Service, Ingress
│   │   ├── perfsonar-collector/     #     Deployment, Service, CronJob
│   │   ├── storage/                 #     PersistentVolumeClaims
│   │   ├── monitoring/              #     ServiceMonitor, PrometheusRules
│   │   ├── gpu/                     #     GPU training Job
│   │   ├── networkpolicy.yaml       #     Network isolation
│   │   └── rbac.yaml                #     RBAC roles
│   └── tests/                       #   Helm test hooks
│
├── kubernetes/                      # Kustomize configurations
│   ├── base/                        #   Namespace, quotas, limits
│   └── overlays/                    #   Dev and production overlays
│
├── monitoring/                      # Observability stack
│   ├── kube-prometheus-stack-values.yaml
│   └── grafana/
│       ├── dashboards/              #   Custom Grafana dashboards
│       └── datasources/             #   Prometheus datasource
│
├── .gitlab-ci.yml                   # CI/CD pipeline
├── Makefile                         # Build automation
├── scripts/                         # Setup, deploy, validate scripts
├── tests/                           # Automated tests
└── docs/                            # Documentation
```

---

## Deployment Configurations

### Default (Development / CPU)
```bash
helm upgrade --install netai helm/netai/ \
  --namespace netai --create-namespace \
  --values helm/netai/values.yaml
```

### Production
```bash
helm upgrade --install netai helm/netai/ \
  --namespace netai-production --create-namespace \
  --values helm/netai/values-production.yaml
```

Production configuration includes:
- Multi-replica deployments (LLM: 3, Anomaly: 2, Dashboard: 2)
- Horizontal Pod Autoscaler for LLM service
- Ingress with TLS termination
- Network policies for pod isolation
- GPU-enabled anomaly detector

### GPU-Enabled
```bash
helm upgrade --install netai helm/netai/ \
  --namespace netai --create-namespace \
  --values helm/netai/values.yaml \
  --values helm/netai/values-gpu.yaml
```

GPU configuration includes:
- NVIDIA GPU resource requests for anomaly detector
- GPU tolerations and node selectors
- CUDA-enabled inference (DEVICE=cuda)
- GPU training job template

---

## Monitoring & Observability

The platform includes comprehensive monitoring via **Prometheus** and **Grafana**:

### Custom Dashboards
- **NETAI Platform Overview** — LLM requests, anomaly rates, collection metrics, infrastructure
- **GPU Metrics** — NVIDIA GPU utilization, memory, temperature, power

### Alerting Rules
- LLM service error rate / latency
- Anomaly detector availability
- perfSONAR collection failures
- Pod crash-looping, high memory, PVC capacity

See [docs/monitoring.md](docs/monitoring.md) for full details.

---

## CI/CD Pipeline

The GitLab CI/CD pipeline (`.gitlab-ci.yml`) automates:

| Stage | Jobs |
|-------|------|
| **Lint** | Helm lint, YAML lint, Dockerfile lint, Python lint |
| **Build** | Docker build & push for all 4 services |
| **Test** | Helm template validation, Kustomize build, unit tests |
| **Security** | Trivy config scan, container image scan |
| **Deploy Staging** | Auto-deploy to staging on main branch |
| **Deploy Production** | Manual approval gate for production |

---

## Testing

```bash
# Run all tests
make test

# Individual test suites
make test-helm       # Helm chart validation
make test-docker     # Docker build tests
make test-manifests  # Kubernetes manifest tests

# Full project validation
make validate
```

---

## Key Features

| Feature | Implementation |
|---------|---------------|
| **Helm Charts** | Full chart with subcharts, values overlays, test hooks |
| **GPU Support** | NVIDIA device plugin, GPU tolerations, CUDA inference |
| **Persistent Storage** | PVCs for model weights and telemetry data |
| **Auto-scaling** | HPA for LLM service based on CPU/memory |
| **Monitoring** | Prometheus ServiceMonitor, custom alerts, Grafana dashboards |
| **Security** | Non-root containers, NetworkPolicies, RBAC, pod security |
| **CI/CD** | Multi-stage GitLab pipeline with security scanning |
| **Multi-env** | Kustomize overlays for dev/production |
| **Health Checks** | Liveness/readiness probes on all services |
| **Metrics** | Prometheus instrumentation on every microservice |

---

## Documentation

- [Architecture Overview](docs/architecture.md)
- [Deployment Guide](docs/deployment-guide.md)
- [GPU Setup Guide](docs/gpu-setup.md)
- [Monitoring Guide](docs/monitoring.md)

---

## Technologies

| Category | Technologies |
|----------|-------------|
| **Orchestration** | Kubernetes, Helm, Kustomize |
| **Containers** | Docker (multi-stage builds) |
| **CI/CD** | GitLab CI/CD, Trivy |
| **Monitoring** | Prometheus, Grafana, Alertmanager |
| **GPU** | NVIDIA Device Plugin, CUDA |
| **Applications** | Python, FastAPI, SQLite |
| **Networking** | perfSONAR, Ingress NGINX |
| **Security** | NetworkPolicies, RBAC, Pod Security Standards |

---

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/my-feature`)
3. Run tests (`make test && make validate`)
4. Commit changes and open a Pull Request

---

## License

This project is developed as part of the [Google Summer of Code 2026](https://summerofcode.withgoogle.com/) for the [National Research Platform](https://nrp.ai/).

## Acknowledgments

- **National Research Platform (NRP)** — Infrastructure and LLM services
- **perfSONAR** — Network measurement framework
- **Mentors** — Dmitry Mishin, Derek Weitzel

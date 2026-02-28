# Deployment Guide

This guide walks through deploying the NETAI platform on a Kubernetes cluster.

## Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| Kubernetes | 1.28+ | Container orchestration |
| Helm | 3.12+ | Package management |
| kubectl | 1.28+ | Cluster management |
| Docker | 24+ | Image building |

## Step 1: Initial Setup

Run the setup script to prepare the cluster:

```bash
bash scripts/setup.sh
```

This will:
- Verify tool versions and cluster connectivity
- Create the `netai` namespace with pod security policies
- Apply resource quotas and limit ranges
- Check for GPU node availability
- Install the monitoring stack (Prometheus + Grafana)
- Add required Helm repositories

## Step 2: Build Container Images

```bash
# Build all images
make build

# Or build individually
make build-llm-service
make build-anomaly-detector
make build-diagnostics-dashboard
make build-perfsonar-collector
```

Each image uses multi-stage Docker builds for minimal size and includes:
- Non-root user execution
- Health check instructions
- Prometheus metrics endpoints

## Step 3: Push Images

```bash
# Configure your registry
export REGISTRY=ghcr.io/your-org

# Push all images
make push REGISTRY=$REGISTRY
```

## Step 4: Configure Values

### Minimal Configuration

Edit `helm/netai/values.yaml`:

```yaml
global:
  image:
    registry: ghcr.io/your-org  # Your registry
    tag: "latest"

llmService:
  secrets:
    llmApiKey: "your-nrp-llm-api-key"

perfsonarCollector:
  env:
    PERFSONAR_ENDPOINTS: "https://ps1.nrp.ai,https://ps2.nrp.ai"
```

### Production Configuration

The `values-production.yaml` overlay adds:
- Multi-replica deployments
- Autoscaling
- Ingress with TLS
- Network policies
- GPU inference

### GPU Configuration

The `values-gpu.yaml` overlay enables:
- NVIDIA GPU resource requests
- CUDA device selection
- GPU node tolerations
- Training job template

## Step 5: Deploy

### Development
```bash
make deploy
# or
bash scripts/deploy.sh
```

### Production
```bash
make deploy-prod
# or
bash scripts/deploy.sh --production
```

### With GPU Support
```bash
make deploy-gpu
# or
bash scripts/deploy.sh --gpu
```

### Dry Run
```bash
bash scripts/deploy.sh --dry-run
```

## Step 6: Verify

```bash
# Check pod status
make status

# Expected output:
# NAME                                         READY   STATUS    RESTARTS
# netai-llm-service-xxx                        1/1     Running   0
# netai-anomaly-detector-xxx                   1/1     Running   0
# netai-diagnostics-dashboard-xxx              1/1     Running   0
# netai-perfsonar-collector-xxx                1/1     Running   0
```

### Access the Dashboard

```bash
# Port-forward
make port-forward-dashboard
# Open http://localhost:8080
```

### Access Grafana

```bash
make port-forward-grafana
# Open http://localhost:3000
# Default credentials: admin / netai-admin
```

## Step 7: Run Helm Tests

```bash
helm test netai -n netai
```

## Upgrading

```bash
# Update image tag and upgrade
make deploy IMAGE_TAG=v1.1.0
```

## Uninstalling

```bash
make undeploy
```

## Troubleshooting

### Pods not starting
```bash
kubectl describe pod -n netai <pod-name>
kubectl logs -n netai <pod-name>
```

### PVC not binding
```bash
kubectl get pvc -n netai
kubectl describe pvc -n netai <pvc-name>
```

### GPU pods pending
```bash
# Check GPU node availability
kubectl get nodes -l nvidia.com/gpu.present=true
kubectl describe node <gpu-node>
```

### Service connectivity issues
```bash
# Test internal DNS
kubectl run test --rm -it --image=busybox -- wget -qO- http://netai-llm-service:8000/healthz
```

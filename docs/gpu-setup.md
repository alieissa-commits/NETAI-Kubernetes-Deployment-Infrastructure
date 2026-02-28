# GPU Setup Guide

This guide covers configuring GPU-enabled pods for ML model training and inference on NRP's Kubernetes cluster.

## Overview

The NETAI platform uses GPU resources for two purposes:

1. **Inference** — The anomaly detector runs inference on network telemetry using GPU-accelerated models
2. **Training** — Periodic training jobs retrain the anomaly detection model on new data

## Prerequisites

- Kubernetes nodes with NVIDIA GPUs
- [NVIDIA Device Plugin](https://github.com/NVIDIA/k8s-device-plugin) installed
- NVIDIA drivers on GPU nodes

### Verify GPU Availability

```bash
# Check for GPU nodes
kubectl get nodes -l nvidia.com/gpu.present=true

# Check allocatable GPU resources
kubectl describe nodes | grep -A5 "nvidia.com/gpu"

# Verify NVIDIA device plugin
kubectl get pods -n kube-system | grep nvidia
```

## Deploying with GPU Support

### Option 1: GPU Values Overlay

```bash
helm upgrade --install netai helm/netai/ \
  --namespace netai --create-namespace \
  --values helm/netai/values.yaml \
  --values helm/netai/values-gpu.yaml
```

### Option 2: Make Target

```bash
make deploy-gpu
```

### Option 3: Selective GPU Settings

```bash
helm upgrade --install netai helm/netai/ \
  --namespace netai --create-namespace \
  --values helm/netai/values.yaml \
  --set anomalyDetector.gpu.enabled=true \
  --set anomalyDetector.gpu.count=1 \
  --set anomalyDetector.env.DEVICE=cuda
```

## GPU Configuration Details

### Anomaly Detector (Inference)

The `values-gpu.yaml` configures the anomaly detector for GPU inference:

```yaml
anomalyDetector:
  env:
    DEVICE: "cuda"           # Use CUDA for inference
  gpu:
    enabled: true
    count: 1                 # Number of GPUs per pod
    type: "nvidia.com/gpu"   # Resource type
  resources:
    requests:
      cpu: "1"
      memory: 4Gi
    limits:
      cpu: "4"
      memory: 8Gi
  tolerations:
    - key: nvidia.com/gpu
      operator: Exists
      effect: NoSchedule
  nodeSelector:
    nvidia.com/gpu.present: "true"
```

### GPU Training Job

When enabled, a Kubernetes Job runs model training on GPU:

```yaml
gpuTraining:
  enabled: true
  resources:
    requests:
      cpu: "4"
      memory: 16Gi
      nvidia.com/gpu: "1"
    limits:
      cpu: "8"
      memory: 32Gi
      nvidia.com/gpu: "1"
  env:
    EPOCHS: "100"
    BATCH_SIZE: "32"
    LEARNING_RATE: "0.001"
```

### Triggering a Training Job

```bash
# Enable GPU training in Helm values and upgrade
helm upgrade netai helm/netai/ \
  --namespace netai \
  --values helm/netai/values.yaml \
  --values helm/netai/values-gpu.yaml \
  --set gpuTraining.enabled=true

# Monitor training job
kubectl get jobs -n netai -l app.kubernetes.io/component=gpu-training
kubectl logs -n netai -l app.kubernetes.io/component=gpu-training -f
```

## NRP-Specific Configuration

The National Research Platform provides GPU resources through its Kubernetes infrastructure. To use NRP GPUs:

1. **Request GPU allocation** through the NRP portal
2. **Verify namespace quotas** allow GPU requests:
   ```bash
   kubectl describe resourcequota -n netai
   ```
3. **Check available GPU types** on NRP nodes:
   ```bash
   kubectl get nodes -o json | jq '.items[].status.allocatable | select(."nvidia.com/gpu")'
   ```

### Common NRP GPU Types

| GPU | Memory | Use Case |
|-----|--------|----------|
| NVIDIA A100 | 40/80 GB | Training large models |
| NVIDIA V100 | 16/32 GB | Training and inference |
| NVIDIA T4 | 16 GB | Inference optimization |

## Monitoring GPU Usage

### Grafana Dashboard

The `NETAI GPU Metrics` dashboard displays:
- GPU utilization percentage
- GPU memory usage
- GPU temperature
- Power consumption
- SM clock frequency

Access: `make port-forward-grafana` → Open http://localhost:3000 → NETAI folder → GPU Metrics

### DCGM Metrics

GPU monitoring relies on [DCGM Exporter](https://github.com/NVIDIA/dcgm-exporter) metrics:

| Metric | Description |
|--------|-------------|
| `DCGM_FI_DEV_GPU_UTIL` | GPU utilization (%) |
| `DCGM_FI_DEV_FB_USED` | Framebuffer memory used (MB) |
| `DCGM_FI_DEV_FB_FREE` | Framebuffer memory free (MB) |
| `DCGM_FI_DEV_GPU_TEMP` | GPU temperature (°C) |
| `DCGM_FI_DEV_POWER_USAGE` | Power usage (W) |

## Troubleshooting

### Pod stuck in Pending

```bash
# Check events
kubectl describe pod -n netai <pod-name>

# Common causes:
# - No GPU nodes available
# - GPU quota exceeded
# - Missing tolerations
```

### CUDA errors

```bash
# Verify CUDA availability inside the pod
kubectl exec -n netai <pod-name> -- python -c "import torch; print(torch.cuda.is_available())"

# Check NVIDIA driver version
kubectl exec -n netai <pod-name> -- nvidia-smi
```

### Insufficient GPU memory

Reduce batch size or model size in the training job:

```bash
helm upgrade netai helm/netai/ \
  --set gpuTraining.env.BATCH_SIZE="16"
```

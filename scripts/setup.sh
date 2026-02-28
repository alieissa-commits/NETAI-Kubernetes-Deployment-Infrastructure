#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────
# NETAI Platform - Initial Cluster Setup
# ─────────────────────────────────────────────────────────────────
set -euo pipefail

NAMESPACE="${NAMESPACE:-netai}"
MONITORING_NAMESPACE="monitoring"

echo "╔══════════════════════════════════════════════════════════╗"
echo "║            NETAI Platform - Cluster Setup                ║"
echo "╚══════════════════════════════════════════════════════════╝"

# ── Pre-flight checks ───────────────────────────────────────────
echo ""
echo "── Pre-flight checks ──────────────────────────────────────"

command -v kubectl >/dev/null 2>&1 || { echo "❌ kubectl not found"; exit 1; }
command -v helm >/dev/null 2>&1 || { echo "❌ helm not found"; exit 1; }

echo "  ✅ kubectl $(kubectl version --client --short 2>/dev/null || kubectl version --client -o yaml | grep gitVersion | head -1)"
echo "  ✅ helm $(helm version --short)"

if kubectl cluster-info >/dev/null 2>&1; then
    echo "  ✅ Kubernetes cluster reachable"
else
    echo "  ❌ Cannot connect to Kubernetes cluster"
    exit 1
fi

# ── Create namespace ────────────────────────────────────────────
echo ""
echo "── Creating namespace ─────────────────────────────────────"

kubectl apply -f kubernetes/base/namespace.yaml 2>/dev/null || \
    kubectl create namespace "$NAMESPACE" --dry-run=client -o yaml | kubectl apply -f -
echo "  ✅ Namespace $NAMESPACE ready"

# ── Apply resource quotas ──────────────────────────────────────
echo ""
echo "── Applying resource quotas ───────────────────────────────"

kubectl apply -f kubernetes/base/resource-quotas.yaml -n "$NAMESPACE"
echo "  ✅ Resource quotas applied"

# ── Check GPU support ──────────────────────────────────────────
echo ""
echo "── Checking GPU support ───────────────────────────────────"

GPU_NODES=$(kubectl get nodes -l nvidia.com/gpu.present=true --no-headers 2>/dev/null | wc -l || echo 0)
if [ "$GPU_NODES" -gt 0 ]; then
    echo "  ✅ Found $GPU_NODES GPU-enabled nodes"
    echo "  ℹ️  GPU support available — use values-gpu.yaml for GPU workloads"
else
    echo "  ⚠️  No GPU nodes found — GPU workloads will not be schedulable"
    echo "  ℹ️  Use default values.yaml (CPU-only mode)"
fi

# ── Install NVIDIA device plugin (if GPU nodes exist) ─────────
if [ "$GPU_NODES" -gt 0 ]; then
    echo ""
    echo "── Checking NVIDIA device plugin ──────────────────────────"
    if kubectl get ds -n kube-system nvidia-device-plugin-daemonset >/dev/null 2>&1; then
        echo "  ✅ NVIDIA device plugin already installed"
    else
        echo "  ℹ️  Installing NVIDIA device plugin..."
        kubectl apply -f https://raw.githubusercontent.com/NVIDIA/k8s-device-plugin/v0.15.0/deployments/static/nvidia-device-plugin.yml
        echo "  ✅ NVIDIA device plugin installed"
    fi
fi

# ── Add Helm repos ─────────────────────────────────────────────
echo ""
echo "── Adding Helm repositories ───────────────────────────────"

helm repo add prometheus-community https://prometheus-community.github.io/helm-charts 2>/dev/null || true
helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx 2>/dev/null || true
helm repo update >/dev/null 2>&1
echo "  ✅ Helm repos updated"

# ── Install monitoring stack ───────────────────────────────────
echo ""
echo "── Installing monitoring stack ────────────────────────────"

if helm list -n "$MONITORING_NAMESPACE" | grep -q prometheus; then
    echo "  ✅ Prometheus stack already installed"
else
    echo "  ℹ️  Installing kube-prometheus-stack..."
    helm upgrade --install prometheus prometheus-community/kube-prometheus-stack \
        --namespace "$MONITORING_NAMESPACE" --create-namespace \
        --values monitoring/kube-prometheus-stack-values.yaml \
        --wait --timeout 10m
    echo "  ✅ Prometheus + Grafana deployed"
fi

# ── Summary ─────────────────────────────────────────────────────
echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║              Setup Complete! ✅                           ║"
echo "╠══════════════════════════════════════════════════════════╣"
echo "║  Next steps:                                             ║"
echo "║    1. Build images:  make build                          ║"
echo "║    2. Push images:   make push                           ║"
echo "║    3. Deploy:        make deploy                         ║"
echo "║    4. Check status:  make status                         ║"
echo "╚══════════════════════════════════════════════════════════╝"

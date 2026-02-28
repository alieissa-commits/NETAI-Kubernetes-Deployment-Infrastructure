#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────
# NETAI Platform - Deployment Script
# ─────────────────────────────────────────────────────────────────
set -euo pipefail

NAMESPACE="${NAMESPACE:-netai}"
HELM_RELEASE="${HELM_RELEASE:-netai}"
VALUES="${VALUES:-helm/netai/values.yaml}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
TIMEOUT="${TIMEOUT:-10m}"

usage() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  --namespace NAME     Kubernetes namespace (default: netai)"
    echo "  --values FILE        Helm values file (default: helm/netai/values.yaml)"
    echo "  --tag TAG            Image tag (default: latest)"
    echo "  --gpu                Enable GPU support"
    echo "  --production         Use production values"
    echo "  --dry-run            Perform a dry run"
    echo "  -h, --help           Show this help"
}

DRY_RUN=""
GPU_VALUES=""

while [[ $# -gt 0 ]]; do
    case $1 in
        --namespace) NAMESPACE="$2"; shift 2 ;;
        --values) VALUES="$2"; shift 2 ;;
        --tag) IMAGE_TAG="$2"; shift 2 ;;
        --gpu) GPU_VALUES="--values helm/netai/values-gpu.yaml"; shift ;;
        --production) VALUES="helm/netai/values-production.yaml"; shift ;;
        --dry-run) DRY_RUN="--dry-run --debug"; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1"; usage; exit 1 ;;
    esac
done

echo "╔══════════════════════════════════════════════════════════╗"
echo "║          NETAI Platform - Deployment                     ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""
echo "  Namespace: $NAMESPACE"
echo "  Values:    $VALUES"
echo "  Tag:       $IMAGE_TAG"
echo "  GPU:       $([ -n "$GPU_VALUES" ] && echo "enabled" || echo "disabled")"
echo ""

# ── Lint first ──────────────────────────────────────────────────
echo "── Linting Helm chart ─────────────────────────────────────"
helm lint helm/netai/ --values "$VALUES" $GPU_VALUES 2>/dev/null
echo "  ✅ Lint passed"

# ── Deploy ──────────────────────────────────────────────────────
echo ""
echo "── Deploying ──────────────────────────────────────────────"

# shellcheck disable=SC2086
helm upgrade --install "$HELM_RELEASE" helm/netai/ \
    --namespace "$NAMESPACE" \
    --create-namespace \
    --values "$VALUES" \
    $GPU_VALUES \
    --set global.image.tag="$IMAGE_TAG" \
    --wait --timeout "$TIMEOUT" \
    $DRY_RUN

if [ -z "$DRY_RUN" ]; then
    echo ""
    echo "── Deployment Status ──────────────────────────────────────"
    kubectl get pods -n "$NAMESPACE" -l app.kubernetes.io/part-of=netai
    echo ""
    kubectl get svc -n "$NAMESPACE" -l app.kubernetes.io/part-of=netai
    echo ""
    echo "  ✅ Deployment complete!"
else
    echo ""
    echo "  ℹ️  Dry run complete — no changes applied"
fi

#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────
# NETAI Platform - Project Validation Script
# ─────────────────────────────────────────────────────────────────
set -euo pipefail

PASS=0
FAIL=0
WARN=0

pass() { echo "  ✅ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ❌ $1"; FAIL=$((FAIL + 1)); }
warn() { echo "  ⚠️  $1"; WARN=$((WARN + 1)); }

echo "╔══════════════════════════════════════════════════════════╗"
echo "║         NETAI Platform - Project Validation              ║"
echo "╚══════════════════════════════════════════════════════════╝"

# ── Check required files ────────────────────────────────────────
echo ""
echo "── Required files ─────────────────────────────────────────"

REQUIRED_FILES=(
    "Makefile"
    ".gitlab-ci.yml"
    ".gitignore"
    "README.md"
    "helm/netai/Chart.yaml"
    "helm/netai/values.yaml"
    "helm/netai/values-production.yaml"
    "helm/netai/values-gpu.yaml"
    "helm/netai/templates/_helpers.tpl"
    "helm/netai/templates/NOTES.txt"
    "helm/netai/templates/llm-service/deployment.yaml"
    "helm/netai/templates/anomaly-detector/deployment.yaml"
    "helm/netai/templates/diagnostics-dashboard/deployment.yaml"
    "helm/netai/templates/perfsonar-collector/deployment.yaml"
    "helm/netai/templates/storage/pvc.yaml"
    "helm/netai/templates/monitoring/servicemonitor.yaml"
    "helm/netai/templates/monitoring/prometheus-rules.yaml"
    "helm/netai/templates/gpu/gpu-training-job.yaml"
    "helm/netai/templates/networkpolicy.yaml"
    "helm/netai/templates/rbac.yaml"
    "docker/llm-service/Dockerfile"
    "docker/llm-service/app.py"
    "docker/anomaly-detector/Dockerfile"
    "docker/anomaly-detector/app.py"
    "docker/diagnostics-dashboard/Dockerfile"
    "docker/diagnostics-dashboard/app.py"
    "docker/perfsonar-collector/Dockerfile"
    "docker/perfsonar-collector/app.py"
    "kubernetes/base/kustomization.yaml"
    "kubernetes/base/namespace.yaml"
    "kubernetes/base/resource-quotas.yaml"
    "kubernetes/overlays/dev/kustomization.yaml"
    "kubernetes/overlays/production/kustomization.yaml"
    "monitoring/kube-prometheus-stack-values.yaml"
    "monitoring/grafana/dashboards/netai-overview.json"
    "monitoring/grafana/dashboards/gpu-metrics.json"
    "monitoring/grafana/datasources/prometheus.yaml"
    "docs/architecture.md"
    "docs/deployment-guide.md"
    "docs/gpu-setup.md"
    "docs/monitoring.md"
)

for f in "${REQUIRED_FILES[@]}"; do
    if [ -f "$f" ]; then
        pass "$f"
    else
        fail "$f — MISSING"
    fi
done

# ── Check Dockerfiles ───────────────────────────────────────────
echo ""
echo "── Dockerfile validation ──────────────────────────────────"

for dockerfile in docker/*/Dockerfile; do
    service=$(dirname "$dockerfile" | xargs basename)
    if grep -q "HEALTHCHECK" "$dockerfile"; then
        pass "$service — has HEALTHCHECK"
    else
        warn "$service — missing HEALTHCHECK"
    fi
    if grep -q "USER" "$dockerfile"; then
        pass "$service — runs as non-root"
    else
        warn "$service — no USER directive (runs as root)"
    fi
    if grep -q "AS builder" "$dockerfile"; then
        pass "$service — multi-stage build"
    else
        warn "$service — no multi-stage build"
    fi
done

# ── Check Helm chart ───────────────────────────────────────────
echo ""
echo "── Helm chart validation ──────────────────────────────────"

if command -v helm >/dev/null 2>&1; then
    if helm lint helm/netai/ --values helm/netai/values.yaml >/dev/null 2>&1; then
        pass "Helm lint (default values)"
    else
        fail "Helm lint (default values)"
    fi
    if helm lint helm/netai/ --values helm/netai/values-production.yaml >/dev/null 2>&1; then
        pass "Helm lint (production values)"
    else
        fail "Helm lint (production values)"
    fi
    if helm template netai helm/netai/ --values helm/netai/values.yaml >/dev/null 2>&1; then
        pass "Helm template render (default)"
    else
        fail "Helm template render (default)"
    fi
    if helm template netai helm/netai/ --values helm/netai/values-production.yaml >/dev/null 2>&1; then
        pass "Helm template render (production)"
    else
        fail "Helm template render (production)"
    fi
    if helm template netai helm/netai/ --values helm/netai/values.yaml --values helm/netai/values-gpu.yaml >/dev/null 2>&1; then
        pass "Helm template render (GPU)"
    else
        fail "Helm template render (GPU)"
    fi
else
    warn "helm not installed — skipping chart validation"
fi

# ── Check Python syntax ────────────────────────────────────────
echo ""
echo "── Python syntax check ────────────────────────────────────"

for pyfile in docker/*/app.py; do
    service=$(dirname "$pyfile" | xargs basename)
    if python3 -c "import ast; ast.parse(open('$pyfile').read())" 2>/dev/null; then
        pass "$service/app.py — valid Python"
    else
        fail "$service/app.py — syntax error"
    fi
done

# ── Check YAML syntax ──────────────────────────────────────────
echo ""
echo "── YAML syntax check ──────────────────────────────────────"

if python3 -c "import yaml" 2>/dev/null; then
    for yamlfile in helm/netai/values.yaml helm/netai/values-production.yaml \
                    helm/netai/values-gpu.yaml kubernetes/base/*.yaml \
                    monitoring/kube-prometheus-stack-values.yaml \
                    monitoring/grafana/datasources/*.yaml; do
        if [ -f "$yamlfile" ]; then
            if python3 -c "import yaml; list(yaml.safe_load_all(open('$yamlfile')))" 2>/dev/null; then
                pass "$yamlfile"
            else
                fail "$yamlfile — invalid YAML"
            fi
        fi
    done
else
    warn "PyYAML not installed — skipping YAML validation"
fi

# ── Check JSON syntax ──────────────────────────────────────────
echo ""
echo "── JSON syntax check ──────────────────────────────────────"

for jsonfile in monitoring/grafana/dashboards/*.json; do
    if python3 -c "import json; json.load(open('$jsonfile'))" 2>/dev/null; then
        pass "$jsonfile"
    else
        fail "$jsonfile — invalid JSON"
    fi
done

# ── Summary ─────────────────────────────────────────────────────
echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║  Results: ✅ $PASS passed | ❌ $FAIL failed | ⚠️  $WARN warnings  "
echo "╚══════════════════════════════════════════════════════════╝"

if [ "$FAIL" -gt 0 ]; then
    exit 1
fi
echo ""
echo "All validations passed! ✓"

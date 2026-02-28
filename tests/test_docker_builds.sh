#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────
# NETAI Platform - Docker Build Tests
# ─────────────────────────────────────────────────────────────────
set -euo pipefail

PASS=0
FAIL=0
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

pass() { echo "  ✅ $1"; PASS=$((PASS + 1)); }
fail() { echo "  ❌ $1"; FAIL=$((FAIL + 1)); }

echo "── Docker Build Tests ─────────────────────────────────────"

SERVICES=(llm-service anomaly-detector diagnostics-dashboard perfsonar-collector)

for service in "${SERVICES[@]}"; do
    SERVICE_DIR="$PROJECT_DIR/docker/$service"

    # Check Dockerfile exists
    if [ -f "$SERVICE_DIR/Dockerfile" ]; then
        pass "$service: Dockerfile exists"
    else
        fail "$service: Dockerfile missing"
        continue
    fi

    # Check requirements.txt exists
    if [ -f "$SERVICE_DIR/requirements.txt" ]; then
        pass "$service: requirements.txt exists"
    else
        fail "$service: requirements.txt missing"
    fi

    # Check app.py exists
    if [ -f "$SERVICE_DIR/app.py" ]; then
        pass "$service: app.py exists"
    else
        fail "$service: app.py missing"
    fi

    # Validate Dockerfile best practices
    if grep -q "^FROM.*AS builder" "$SERVICE_DIR/Dockerfile"; then
        pass "$service: multi-stage build"
    else
        fail "$service: missing multi-stage build"
    fi

    if grep -q "^USER" "$SERVICE_DIR/Dockerfile"; then
        pass "$service: non-root user"
    else
        fail "$service: runs as root"
    fi

    if grep -q "^HEALTHCHECK" "$SERVICE_DIR/Dockerfile"; then
        pass "$service: health check defined"
    else
        fail "$service: no health check"
    fi

    if grep -q "^EXPOSE" "$SERVICE_DIR/Dockerfile"; then
        pass "$service: port exposed"
    else
        fail "$service: no port exposed"
    fi

    # Validate Python syntax
    if python3 -c "import ast; ast.parse(open('$SERVICE_DIR/app.py').read())" 2>/dev/null; then
        pass "$service: Python syntax valid"
    else
        fail "$service: Python syntax error"
    fi

    # Check for Prometheus metrics endpoint in app.py
    if grep -q "/metrics" "$SERVICE_DIR/app.py"; then
        pass "$service: Prometheus metrics endpoint"
    else
        fail "$service: missing /metrics endpoint"
    fi

    # Check for health endpoints
    if grep -q "/healthz" "$SERVICE_DIR/app.py"; then
        pass "$service: health endpoint"
    else
        fail "$service: missing /healthz endpoint"
    fi

    if grep -q "/readyz" "$SERVICE_DIR/app.py"; then
        pass "$service: readiness endpoint"
    else
        fail "$service: missing /readyz endpoint"
    fi
done

echo ""
echo "── Results: ✅ $PASS passed | ❌ $FAIL failed ──"

if [ "$FAIL" -gt 0 ]; then
    exit 1
fi

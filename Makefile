.PHONY: help build push lint test deploy clean validate all

# Configuration
REGISTRY ?= ghcr.io/netai
VERSION ?= $(shell git describe --tags --always --dirty 2>/dev/null || echo "dev")
NAMESPACE ?= netai
HELM_RELEASE ?= netai
KUBE_CONTEXT ?= $(shell kubectl config current-context 2>/dev/null)

# Docker image names
IMAGES := llm-service anomaly-detector diagnostics-dashboard perfsonar-collector

help: ## Show this help message
	@echo "NETAI Kubernetes Deployment & Infrastructure"
	@echo "============================================="
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-25s\033[0m %s\n", $$1, $$2}'

# ──────────────────────────────────────────────────────────────
# Docker
# ──────────────────────────────────────────────────────────────

build: ## Build all Docker images
	@for img in $(IMAGES); do \
		echo "Building $(REGISTRY)/$$img:$(VERSION)..."; \
		docker build -t $(REGISTRY)/$$img:$(VERSION) -t $(REGISTRY)/$$img:latest ./docker/$$img; \
	done

build-%: ## Build a specific Docker image (e.g., make build-llm-service)
	docker build -t $(REGISTRY)/$*:$(VERSION) -t $(REGISTRY)/$*:latest ./docker/$*

push: ## Push all Docker images to registry
	@for img in $(IMAGES); do \
		echo "Pushing $(REGISTRY)/$$img:$(VERSION)..."; \
		docker push $(REGISTRY)/$$img:$(VERSION); \
		docker push $(REGISTRY)/$$img:latest; \
	done

push-%: ## Push a specific Docker image (e.g., make push-llm-service)
	docker push $(REGISTRY)/$*:$(VERSION)
	docker push $(REGISTRY)/$*:latest

# ──────────────────────────────────────────────────────────────
# Helm & Kubernetes
# ──────────────────────────────────────────────────────────────

lint: ## Lint Helm chart and Kubernetes manifests
	helm lint helm/netai/ --values helm/netai/values.yaml
	helm lint helm/netai/ --values helm/netai/values-production.yaml
	@echo "Running kubeval validation..."
	helm template $(HELM_RELEASE) helm/netai/ | kubeval --strict --ignore-missing-schemas || true
	@echo "Helm lint passed ✓"

template: ## Render Helm templates locally
	helm template $(HELM_RELEASE) helm/netai/ --namespace $(NAMESPACE) --values helm/netai/values.yaml

template-prod: ## Render Helm templates with production values
	helm template $(HELM_RELEASE) helm/netai/ --namespace $(NAMESPACE) --values helm/netai/values-production.yaml

dry-run: ## Dry-run Helm install
	helm install $(HELM_RELEASE) helm/netai/ --namespace $(NAMESPACE) --create-namespace --dry-run --debug

deploy: ## Deploy to Kubernetes cluster
	@echo "Deploying NETAI to namespace $(NAMESPACE)..."
	helm upgrade --install $(HELM_RELEASE) helm/netai/ \
		--namespace $(NAMESPACE) \
		--create-namespace \
		--values helm/netai/values.yaml \
		--set global.image.tag=$(VERSION) \
		--wait --timeout 10m
	@echo "Deployment complete ✓"

deploy-prod: ## Deploy to production
	@echo "Deploying NETAI (production) to namespace $(NAMESPACE)..."
	helm upgrade --install $(HELM_RELEASE) helm/netai/ \
		--namespace $(NAMESPACE) \
		--create-namespace \
		--values helm/netai/values-production.yaml \
		--set global.image.tag=$(VERSION) \
		--wait --timeout 15m
	@echo "Production deployment complete ✓"

deploy-gpu: ## Deploy with GPU support
	helm upgrade --install $(HELM_RELEASE) helm/netai/ \
		--namespace $(NAMESPACE) \
		--create-namespace \
		--values helm/netai/values.yaml \
		--values helm/netai/values-gpu.yaml \
		--set global.image.tag=$(VERSION) \
		--wait --timeout 15m

undeploy: ## Remove deployment from cluster
	helm uninstall $(HELM_RELEASE) --namespace $(NAMESPACE) || true
	kubectl delete namespace $(NAMESPACE) --ignore-not-found

# ──────────────────────────────────────────────────────────────
# Monitoring
# ──────────────────────────────────────────────────────────────

deploy-monitoring: ## Deploy Prometheus and Grafana monitoring stack
	helm repo add prometheus-community https://prometheus-community.github.io/helm-charts || true
	helm repo update
	helm upgrade --install prometheus prometheus-community/kube-prometheus-stack \
		--namespace monitoring --create-namespace \
		--values monitoring/kube-prometheus-stack-values.yaml \
		--wait --timeout 10m
	kubectl apply -f monitoring/grafana/datasources/
	@echo "Monitoring stack deployed ✓"

import-dashboards: ## Import Grafana dashboards
	@for dashboard in monitoring/grafana/dashboards/*.json; do \
		echo "Importing $$dashboard..."; \
		kubectl create configmap $$(basename $$dashboard .json) \
			--from-file=$$dashboard \
			--namespace monitoring \
			--dry-run=client -o yaml | kubectl apply -f -; \
	done

# ──────────────────────────────────────────────────────────────
# Testing
# ──────────────────────────────────────────────────────────────

test: ## Run all tests
	@echo "Running tests..."
	bash tests/test_docker_builds.sh
	python3 tests/test_helm_charts.py
	python3 tests/test_k8s_manifests.py
	@echo "All tests passed ✓"

test-helm: ## Run Helm chart tests
	helm unittest helm/netai/ || python3 tests/test_helm_charts.py

test-docker: ## Test Docker builds
	bash tests/test_docker_builds.sh

test-manifests: ## Validate Kubernetes manifests
	python3 tests/test_k8s_manifests.py

# ──────────────────────────────────────────────────────────────
# Utilities
# ──────────────────────────────────────────────────────────────

validate: ## Validate entire project structure and configs
	bash scripts/validate.sh

setup: ## Initial cluster setup
	bash scripts/setup.sh

clean: ## Clean build artifacts
	@for img in $(IMAGES); do \
		docker rmi $(REGISTRY)/$$img:$(VERSION) 2>/dev/null || true; \
		docker rmi $(REGISTRY)/$$img:latest 2>/dev/null || true; \
	done
	@echo "Cleaned ✓"

status: ## Show deployment status
	@echo "=== Namespace ==="
	kubectl get ns $(NAMESPACE) 2>/dev/null || echo "Namespace $(NAMESPACE) not found"
	@echo ""
	@echo "=== Pods ==="
	kubectl get pods -n $(NAMESPACE) 2>/dev/null || true
	@echo ""
	@echo "=== Services ==="
	kubectl get svc -n $(NAMESPACE) 2>/dev/null || true
	@echo ""
	@echo "=== Ingresses ==="
	kubectl get ingress -n $(NAMESPACE) 2>/dev/null || true

logs-%: ## Show logs for a service (e.g., make logs-llm-service)
	kubectl logs -n $(NAMESPACE) -l app.kubernetes.io/component=$* --tail=100 -f

port-forward-dashboard: ## Port-forward diagnostics dashboard to localhost:8080
	kubectl port-forward -n $(NAMESPACE) svc/$(HELM_RELEASE)-diagnostics-dashboard 8080:80

port-forward-grafana: ## Port-forward Grafana to localhost:3000
	kubectl port-forward -n monitoring svc/prometheus-grafana 3000:80

all: lint build test ## Run lint, build, and test

"""
NETAI Kubernetes Manifest Tests - Validates Kubernetes manifest structure
and correctness without requiring a cluster.
"""

import os
import unittest
import yaml
import json

PROJECT_DIR = os.path.join(os.path.dirname(__file__), "..")


def load_yaml(path):
    """Load a YAML file, handling multi-document files."""
    full_path = os.path.join(PROJECT_DIR, path)
    with open(full_path) as f:
        docs = list(yaml.safe_load_all(f.read()))
    return [d for d in docs if d is not None]


def load_json(path):
    """Load a JSON file."""
    full_path = os.path.join(PROJECT_DIR, path)
    with open(full_path) as f:
        return json.load(f)


class TestKustomizeBase(unittest.TestCase):
    """Test base Kustomize configuration."""

    def test_kustomization_valid(self):
        docs = load_yaml("kubernetes/base/kustomization.yaml")
        self.assertEqual(len(docs), 1)
        kustomization = docs[0]
        self.assertEqual(kustomization["apiVersion"], "kustomize.config.k8s.io/v1beta1")
        self.assertEqual(kustomization["kind"], "Kustomization")

    def test_namespace_yaml(self):
        docs = load_yaml("kubernetes/base/namespace.yaml")
        ns = docs[0]
        self.assertEqual(ns["kind"], "Namespace")
        self.assertEqual(ns["metadata"]["name"], "netai")

    def test_namespace_has_pod_security(self):
        docs = load_yaml("kubernetes/base/namespace.yaml")
        labels = docs[0]["metadata"]["labels"]
        self.assertIn("pod-security.kubernetes.io/enforce", labels)

    def test_resource_quotas(self):
        docs = load_yaml("kubernetes/base/resource-quotas.yaml")
        quota = next((d for d in docs if d["kind"] == "ResourceQuota"), None)
        self.assertIsNotNone(quota)
        hard = quota["spec"]["hard"]
        self.assertIn("requests.cpu", hard)
        self.assertIn("requests.memory", hard)
        self.assertIn("requests.nvidia.com/gpu", hard)

    def test_limit_range(self):
        docs = load_yaml("kubernetes/base/resource-quotas.yaml")
        lr = next((d for d in docs if d["kind"] == "LimitRange"), None)
        self.assertIsNotNone(lr)


class TestKustomizeOverlays(unittest.TestCase):
    """Test Kustomize overlay configurations."""

    def test_dev_overlay(self):
        docs = load_yaml("kubernetes/overlays/dev/kustomization.yaml")
        k = docs[0]
        self.assertEqual(k["namespace"], "netai-dev")
        self.assertEqual(k["namePrefix"], "dev-")

    def test_production_overlay(self):
        docs = load_yaml("kubernetes/overlays/production/kustomization.yaml")
        k = docs[0]
        self.assertEqual(k["namespace"], "netai-production")
        self.assertEqual(k["namePrefix"], "prod-")


class TestHelmValuesStructure(unittest.TestCase):
    """Test Helm values files have expected structure."""

    def test_default_values_structure(self):
        docs = load_yaml("helm/netai/values.yaml")
        v = docs[0]
        self.assertIn("global", v)
        self.assertIn("llmService", v)
        self.assertIn("anomalyDetector", v)
        self.assertIn("diagnosticsDashboard", v)
        self.assertIn("perfsonarCollector", v)
        self.assertIn("gpuTraining", v)
        self.assertIn("monitoring", v)

    def test_llm_service_values(self):
        docs = load_yaml("helm/netai/values.yaml")
        llm = docs[0]["llmService"]
        self.assertTrue(llm["enabled"])
        self.assertIn("replicaCount", llm)
        self.assertIn("service", llm)
        self.assertIn("resources", llm)
        self.assertIn("env", llm)

    def test_anomaly_detector_has_gpu_config(self):
        docs = load_yaml("helm/netai/values.yaml")
        ad = docs[0]["anomalyDetector"]
        self.assertIn("gpu", ad)
        self.assertIn("enabled", ad["gpu"])
        self.assertIn("count", ad["gpu"])

    def test_production_values_override(self):
        docs = load_yaml("helm/netai/values-production.yaml")
        v = docs[0]
        self.assertEqual(v["llmService"]["replicaCount"], 3)
        self.assertTrue(v["llmService"]["autoscaling"]["enabled"])
        self.assertTrue(v["anomalyDetector"]["gpu"]["enabled"])
        self.assertTrue(v["diagnosticsDashboard"]["ingress"]["enabled"])
        self.assertTrue(v["networkPolicy"]["enabled"])

    def test_gpu_values_override(self):
        docs = load_yaml("helm/netai/values-gpu.yaml")
        v = docs[0]
        self.assertTrue(v["anomalyDetector"]["gpu"]["enabled"])
        self.assertEqual(v["anomalyDetector"]["env"]["DEVICE"], "cuda")
        self.assertTrue(v["gpuTraining"]["enabled"])


class TestChartYaml(unittest.TestCase):
    """Test Chart.yaml structure."""

    def test_chart_metadata(self):
        docs = load_yaml("helm/netai/Chart.yaml")
        chart = docs[0]
        self.assertEqual(chart["apiVersion"], "v2")
        self.assertEqual(chart["name"], "netai")
        self.assertEqual(chart["type"], "application")
        self.assertIn("version", chart)
        self.assertIn("appVersion", chart)
        self.assertIn("description", chart)

    def test_chart_has_maintainers(self):
        docs = load_yaml("helm/netai/Chart.yaml")
        self.assertIn("maintainers", docs[0])


class TestGrafanaDashboards(unittest.TestCase):
    """Test Grafana dashboard JSON files are valid."""

    def test_overview_dashboard(self):
        dashboard = load_json("monitoring/grafana/dashboards/netai-overview.json")
        self.assertIn("panels", dashboard)
        self.assertIn("title", dashboard)
        self.assertEqual(dashboard["title"], "NETAI Platform Overview")
        self.assertTrue(len(dashboard["panels"]) > 5)

    def test_gpu_dashboard(self):
        dashboard = load_json("monitoring/grafana/dashboards/gpu-metrics.json")
        self.assertIn("panels", dashboard)
        self.assertEqual(dashboard["title"], "NETAI GPU Metrics")

    def test_dashboards_have_uid(self):
        overview = load_json("monitoring/grafana/dashboards/netai-overview.json")
        gpu = load_json("monitoring/grafana/dashboards/gpu-metrics.json")
        self.assertIn("uid", overview)
        self.assertIn("uid", gpu)
        self.assertNotEqual(overview["uid"], gpu["uid"])


class TestGitLabCI(unittest.TestCase):
    """Test GitLab CI/CD configuration."""

    def test_gitlab_ci_valid(self):
        docs = load_yaml(".gitlab-ci.yml")
        ci = docs[0]
        self.assertIn("stages", ci)

    def test_required_stages_present(self):
        docs = load_yaml(".gitlab-ci.yml")
        stages = docs[0]["stages"]
        required = ["lint", "build", "test", "security"]
        for s in required:
            self.assertIn(s, stages, f"Stage '{s}' missing from CI pipeline")

    def test_deploy_stages_present(self):
        docs = load_yaml(".gitlab-ci.yml")
        stages = docs[0]["stages"]
        self.assertIn("deploy-staging", stages)
        self.assertIn("deploy-production", stages)


class TestMonitoringConfig(unittest.TestCase):
    """Test monitoring configuration."""

    def test_prometheus_stack_values(self):
        docs = load_yaml("monitoring/kube-prometheus-stack-values.yaml")
        v = docs[0]
        self.assertIn("prometheus", v)
        self.assertIn("grafana", v)
        self.assertIn("alertmanager", v)

    def test_datasource_config(self):
        docs = load_yaml("monitoring/grafana/datasources/prometheus.yaml")
        ds = docs[0]
        self.assertEqual(ds["kind"], "ConfigMap")


if __name__ == "__main__":
    unittest.main(verbosity=2)

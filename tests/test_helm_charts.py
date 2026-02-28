"""
NETAI Helm Chart Tests - Validates Helm chart templates render correctly
with different value configurations.
"""

import subprocess
import json
import unittest
import os
import yaml

CHART_PATH = os.path.join(os.path.dirname(__file__), "..", "helm", "netai")
VALUES_DEFAULT = os.path.join(CHART_PATH, "values.yaml")
VALUES_PROD = os.path.join(CHART_PATH, "values-production.yaml")
VALUES_GPU = os.path.join(CHART_PATH, "values-gpu.yaml")


def helm_template(values_files, set_values=None, release_name="netai"):
    """Run helm template and return rendered YAML documents."""
    cmd = ["helm", "template", release_name, CHART_PATH]
    for vf in values_files:
        cmd.extend(["--values", vf])
    if set_values:
        for sv in set_values:
            cmd.extend(["--set", sv])
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"helm template failed: {result.stderr}")
    docs = list(yaml.safe_load_all(result.stdout))
    return [d for d in docs if d is not None]


def find_resource(docs, kind, name_contains=None):
    """Find a resource by kind and optional name substring."""
    for doc in docs:
        if doc.get("kind") == kind:
            if name_contains is None or name_contains in doc["metadata"]["name"]:
                return doc
    return None


def find_all_resources(docs, kind):
    """Find all resources of a given kind."""
    return [d for d in docs if d.get("kind") == kind]


class TestHelmLint(unittest.TestCase):
    """Test that Helm chart passes lint with all value files."""

    def test_lint_default_values(self):
        result = subprocess.run(
            ["helm", "lint", CHART_PATH, "--values", VALUES_DEFAULT],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, f"Lint failed: {result.stderr}")

    def test_lint_production_values(self):
        result = subprocess.run(
            ["helm", "lint", CHART_PATH, "--values", VALUES_PROD],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, f"Lint failed: {result.stderr}")

    def test_lint_gpu_values(self):
        result = subprocess.run(
            ["helm", "lint", CHART_PATH, "--values", VALUES_DEFAULT, "--values", VALUES_GPU],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, f"Lint failed: {result.stderr}")


class TestDefaultDeployments(unittest.TestCase):
    """Test that default values render expected deployments."""

    @classmethod
    def setUpClass(cls):
        cls.docs = helm_template([VALUES_DEFAULT])

    def test_llm_service_deployment_exists(self):
        dep = find_resource(self.docs, "Deployment", "llm-service")
        self.assertIsNotNone(dep, "LLM Service deployment not found")

    def test_anomaly_detector_deployment_exists(self):
        dep = find_resource(self.docs, "Deployment", "anomaly-detector")
        self.assertIsNotNone(dep, "Anomaly Detector deployment not found")

    def test_diagnostics_dashboard_deployment_exists(self):
        dep = find_resource(self.docs, "Deployment", "diagnostics-dashboard")
        self.assertIsNotNone(dep, "Diagnostics Dashboard deployment not found")

    def test_perfsonar_collector_deployment_exists(self):
        dep = find_resource(self.docs, "Deployment", "perfsonar-collector")
        self.assertIsNotNone(dep, "perfSONAR Collector deployment not found")

    def test_all_services_exist(self):
        services = find_all_resources(self.docs, "Service")
        service_names = [s["metadata"]["name"] for s in services]
        self.assertTrue(any("llm-service" in n for n in service_names))
        self.assertTrue(any("anomaly-detector" in n for n in service_names))
        self.assertTrue(any("diagnostics-dashboard" in n for n in service_names))
        self.assertTrue(any("perfsonar-collector" in n for n in service_names))

    def test_pvcs_created(self):
        pvcs = find_all_resources(self.docs, "PersistentVolumeClaim")
        self.assertTrue(len(pvcs) >= 2, f"Expected at least 2 PVCs, got {len(pvcs)}")

    def test_service_account_created(self):
        sa = find_resource(self.docs, "ServiceAccount")
        self.assertIsNotNone(sa, "ServiceAccount not found")

    def test_rbac_created(self):
        role = find_resource(self.docs, "Role")
        self.assertIsNotNone(role, "Role not found")
        rb = find_resource(self.docs, "RoleBinding")
        self.assertIsNotNone(rb, "RoleBinding not found")


class TestDeploymentSpec(unittest.TestCase):
    """Test deployment specifications are correct."""

    @classmethod
    def setUpClass(cls):
        cls.docs = helm_template([VALUES_DEFAULT])

    def test_llm_service_has_health_probes(self):
        dep = find_resource(self.docs, "Deployment", "llm-service")
        container = dep["spec"]["template"]["spec"]["containers"][0]
        self.assertIn("livenessProbe", container)
        self.assertIn("readinessProbe", container)

    def test_anomaly_detector_has_health_probes(self):
        dep = find_resource(self.docs, "Deployment", "anomaly-detector")
        container = dep["spec"]["template"]["spec"]["containers"][0]
        self.assertIn("livenessProbe", container)
        self.assertIn("readinessProbe", container)

    def test_containers_have_resource_limits(self):
        deployments = find_all_resources(self.docs, "Deployment")
        for dep in deployments:
            container = dep["spec"]["template"]["spec"]["containers"][0]
            self.assertIn("resources", container, f"{dep['metadata']['name']} missing resources")

    def test_pods_run_as_non_root(self):
        deployments = find_all_resources(self.docs, "Deployment")
        for dep in deployments:
            sec_ctx = dep["spec"]["template"]["spec"].get("securityContext", {})
            self.assertTrue(
                sec_ctx.get("runAsNonRoot", False),
                f"{dep['metadata']['name']} not running as non-root",
            )

    def test_labels_present(self):
        deployments = find_all_resources(self.docs, "Deployment")
        for dep in deployments:
            labels = dep["metadata"]["labels"]
            self.assertIn("app.kubernetes.io/component", labels)
            self.assertIn("app.kubernetes.io/part-of", labels)


class TestProductionValues(unittest.TestCase):
    """Test production values render correctly."""

    @classmethod
    def setUpClass(cls):
        cls.docs = helm_template([VALUES_PROD])

    def test_llm_service_scaled_up(self):
        dep = find_resource(self.docs, "Deployment", "llm-service")
        self.assertEqual(dep["spec"]["replicas"], 3)

    def test_hpa_enabled(self):
        hpa = find_resource(self.docs, "HorizontalPodAutoscaler")
        self.assertIsNotNone(hpa, "HPA not found in production")

    def test_ingress_enabled(self):
        ingress = find_resource(self.docs, "Ingress")
        self.assertIsNotNone(ingress, "Ingress not found in production")

    def test_network_policy_enabled(self):
        np = find_all_resources(self.docs, "NetworkPolicy")
        self.assertTrue(len(np) > 0, "NetworkPolicies not found in production")


class TestGPUValues(unittest.TestCase):
    """Test GPU values render correctly."""

    @classmethod
    def setUpClass(cls):
        cls.docs = helm_template([VALUES_DEFAULT, VALUES_GPU])

    def test_gpu_training_job_created(self):
        job = find_resource(self.docs, "Job", "gpu-training")
        self.assertIsNotNone(job, "GPU training job not found")

    def test_gpu_resources_requested(self):
        dep = find_resource(self.docs, "Deployment", "anomaly-detector")
        container = dep["spec"]["template"]["spec"]["containers"][0]
        resources = container["resources"]
        # Check that GPU resource is in either requests or limits
        has_gpu = False
        for section in ["requests", "limits"]:
            if section in resources:
                if "nvidia.com/gpu" in resources[section]:
                    has_gpu = True
        self.assertTrue(has_gpu, "GPU resources not found in anomaly-detector")

    def test_gpu_tolerations(self):
        dep = find_resource(self.docs, "Deployment", "anomaly-detector")
        tolerations = dep["spec"]["template"]["spec"].get("tolerations", [])
        gpu_toleration = any(t.get("key") == "nvidia.com/gpu" for t in tolerations)
        self.assertTrue(gpu_toleration, "GPU toleration not found")


class TestMonitoringResources(unittest.TestCase):
    """Test monitoring resources render correctly."""

    @classmethod
    def setUpClass(cls):
        cls.docs = helm_template([VALUES_DEFAULT])

    def test_service_monitor_created(self):
        sm = find_resource(self.docs, "ServiceMonitor")
        self.assertIsNotNone(sm, "ServiceMonitor not found")

    def test_prometheus_rules_created(self):
        pr = find_resource(self.docs, "PrometheusRule")
        self.assertIsNotNone(pr, "PrometheusRule not found")

    def test_prometheus_rules_have_alerts(self):
        pr = find_resource(self.docs, "PrometheusRule")
        groups = pr["spec"]["groups"]
        all_rules = []
        for g in groups:
            all_rules.extend(g.get("rules", []))
        self.assertTrue(len(all_rules) >= 5, f"Expected ≥5 alert rules, got {len(all_rules)}")


class TestDisabledComponents(unittest.TestCase):
    """Test that components can be individually disabled."""

    def test_disable_llm_service(self):
        docs = helm_template([VALUES_DEFAULT], set_values=["llmService.enabled=false"])
        dep = find_resource(docs, "Deployment", "llm-service")
        self.assertIsNone(dep, "LLM Service should be disabled")

    def test_disable_anomaly_detector(self):
        docs = helm_template([VALUES_DEFAULT], set_values=["anomalyDetector.enabled=false"])
        dep = find_resource(docs, "Deployment", "anomaly-detector")
        self.assertIsNone(dep, "Anomaly Detector should be disabled")

    def test_disable_monitoring(self):
        docs = helm_template(
            [VALUES_DEFAULT],
            set_values=["monitoring.serviceMonitor.enabled=false", "monitoring.prometheusRules.enabled=false"],
        )
        sm = find_resource(docs, "ServiceMonitor")
        pr = find_resource(docs, "PrometheusRule")
        self.assertIsNone(sm, "ServiceMonitor should be disabled")
        self.assertIsNone(pr, "PrometheusRule should be disabled")


if __name__ == "__main__":
    unittest.main(verbosity=2)

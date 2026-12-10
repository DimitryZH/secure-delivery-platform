"""Offline provider plans for scoped, opt-in exporter-failure notifications."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]

class CollectorExportAlertingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cache = Path(os.environ.get("SDP_TERRAFORM_PROVIDER_DIR", str(ROOT / "terraform/bootstrap/.terraform/providers"))).resolve()
        if not shutil.which("terraform") or not cache.is_dir():
            raise unittest.SkipTest("Terraform and locked provider cache required")
        (ROOT / ".local-validation").mkdir(exist_ok=True)
        cls.temporary = tempfile.TemporaryDirectory(dir=ROOT / ".local-validation")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.directory = Path(cls.temporary.name)
        cls.root = cls.directory / "terraform/foundation"
        cls.root.mkdir(parents=True)
        cls.env = {k:v for k,v in os.environ.items() if not k.startswith(("TF_", "GOOGLE_", "CLOUDSDK_"))}
        cls.env["TF_DATA_DIR"] = str(cls.directory / "tfdata")
        text = (ROOT / "terraform/foundation/shop-observability.tf").read_text()
        selection = re.search(r'^variable "shop_collector_export_alerting_enabled" \{.*?^\}', text, re.M | re.S).group()
        policy = re.search(r'^resource "google_monitoring_alert_policy" "shop_collector_export_failures" \{.*?^\}', text, re.M | re.S).group()
        schedule = re.search(r'^\s*shop_monitor_schedule\s*=.*$', text, re.M).group().strip()
        (cls.root / "alert.tf").write_text(selection + "\n" + policy + "\nlocals {\n" + schedule + "\n}\n")
        template = Path("monitoring/online-shop/collector-export-failures.logging-filter.tftpl")
        (cls.directory / template).parent.mkdir(parents=True)
        shutil.copyfile(ROOT / template, cls.directory / template)
        shutil.copyfile(ROOT / "terraform/bootstrap/.terraform.lock.hcl", cls.root / ".terraform.lock.hcl")
        (cls.root / "fixture.tf").write_text('''terraform {
  required_providers {
    google = { source = "hashicorp/google", version = "= 5.45.2" }
  }
}
provider "google" {
  project = "fixture-project"
  access_token = "offline-fixture-not-a-credential"
  monitoring_custom_endpoint = "http://127.0.0.1:9/"
}
variable "project_id" { default = "fixture-project" }
variable "gke_cluster_name" { default = "fixture-cluster" }
variable "gke_location" { default = "fixture-zone" }
variable "shop_observability_enabled" { default = true }
variable "shop_observability_schedule_enabled" { default = true }
variable "platform_runtime_enabled" { default = true }
resource "google_monitoring_notification_channel" "shop_operator" {
  count = var.shop_observability_enabled ? 1 : 0
  display_name = "fixture"
  type = "email"
  labels = { email_address = "operator@example.invalid" }
}
''')
        result = cls.tf("init", "-backend=false", "-input=false", "-lockfile=readonly", "-plugin-dir=" + str(cache))
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        result = cls.tf("validate", "-no-color")
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    @classmethod
    def tf(cls, *args):
        return subprocess.run(["terraform", "-chdir=" + str(cls.root), *args], env=cls.env,
                              capture_output=True, text=True, encoding="utf-8", timeout=90)

    def plan(self, *variables):
        plan = self.root / "fixture.tfplan"
        args = ["plan", "-refresh=false", "-input=false", "-lock=false", "-out=" + str(plan)]
        args += ["-var=" + x for x in variables]
        result = self.tf(*args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        result = self.tf("show", "-json", str(plan))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.last_plan = json.loads(result.stdout)
        return self.last_plan.get("resource_changes", [])

    def alert(self, changes):
        return [x for x in changes if x["type"] == "google_monitoring_alert_policy"]

    def test_default_and_disabled_observability_do_not_add_alert(self):
        self.assertEqual(self.alert(self.plan()), [])
        self.assertEqual(self.alert(self.plan("shop_collector_export_alerting_enabled=true", "shop_observability_enabled=false")), [])

    def test_opt_in_is_notification_only_and_uses_existing_channel(self):
        changes = self.plan("shop_collector_export_alerting_enabled=true")
        self.assertEqual({x["type"] for x in changes}, {"google_monitoring_notification_channel", "google_monitoring_alert_policy"})
        value = self.alert(changes)[0]["change"]["after"]
        self.assertTrue(value["enabled"])
        self.assertEqual(value["severity"], "WARNING")
        self.assertTrue(self.alert(changes)[0]["change"]["after_unknown"]["notification_channels"])
        config = next(x for x in self.last_plan["configuration"]["root_module"]["resources"] if x["type"] == "google_monitoring_alert_policy")
        self.assertIn("google_monitoring_notification_channel.shop_operator[0].name", config["expressions"]["notification_channels"]["references"])
        strategy = value["alert_strategy"][0]
        self.assertEqual(strategy["auto_close"], "1800s")
        self.assertEqual(strategy["notification_rate_limit"][0]["period"], "300s")
        conditions = value["conditions"]
        self.assertEqual(len(conditions), 1)
        matched = conditions[0]["condition_matched_log"][0]
        self.assertEqual(matched["label_extractors"], {"environment": "EXTRACT(resource.labels.namespace_name)"})
        query = matched["filter"]
        for exact in ['resource.labels.project_id="fixture-project"', 'resource.labels.cluster_name="fixture-cluster"', 'resource.labels.location="fixture-zone"', 'resource.labels.container_name="collector"']:
            self.assertIn(exact, query)
        for role in ["catalog-collector-", "shop-redis-metrics-"]:
            self.assertIn(role, query)
        for field in ["textPayload", "jsonPayload.message", "jsonPayload.msg"]:
            self.assertIn(field + ':"Exporting failed."', query)
            self.assertIn(field + ':"Unable to send metric descriptor."', query)
        self.assertNotIn("severity", query)  # stderr/startup warnings are not export failure proof.
        self.assertNotIn("SEARCH", query)  # Match the diagnostic message fields, not stack records.
        self.assertIn('("dev" OR "stage" OR "prod")', query)

    def test_schedule_gate_preserves_explicit_notification_activation(self):
        changes = self.plan("shop_collector_export_alerting_enabled=true", "shop_observability_schedule_enabled=false")
        self.assertFalse(self.alert(changes)[0]["change"]["after"]["enabled"])

    def test_cold_runtime_retains_but_disables_notification_policy(self):
        changes = self.plan("shop_collector_export_alerting_enabled=true", "platform_runtime_enabled=false")
        self.assertEqual(len(self.alert(changes)), 1)
        self.assertFalse(self.alert(changes)[0]["change"]["after"]["enabled"])

if __name__ == "__main__":
    unittest.main()

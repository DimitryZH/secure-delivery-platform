"""Plan canonical pool sizing with the locked provider, offline and without apply."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
OMITTED = object()


class GkeCapacityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cache = Path(os.environ.get("SDP_TERRAFORM_PROVIDER_DIR",
                                    str(REPO / "terraform/bootstrap/.terraform/providers"))).resolve()
        if not shutil.which("terraform") or not cache.is_dir():
            raise unittest.SkipTest("Terraform and installed locked provider cache required")
        (REPO / ".local-validation").mkdir(parents=True, exist_ok=True)
        cls.temporary = tempfile.TemporaryDirectory(dir=REPO / ".local-validation")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name).resolve()
        cls.env = {k: v for k, v in os.environ.items() if not k.startswith(("TF_", "GOOGLE_", "CLOUDSDK_"))}
        cls.env["TF_DATA_DIR"] = str(cls.root / "tfdata")
        source = REPO / "terraform/foundation"
        for name in ["variables.tf", "gke.tf", "gke-capacity.tf"]:
            shutil.copyfile(source / name, cls.root / name)
        shop = re.search(r'^resource "google_container_node_pool" "complete_shop" \{.*?^\}',
                         (source / "complete-shop.tf").read_text(), re.M | re.S).group(0)
        (cls.root / "shop.tf").write_text(shop, encoding="utf-8")
        promotion = (source / "complete-promotion.tf").read_text()
        opt_in = re.search(r'^variable "complete_promotion_enabled" \{.*?^\}', promotion, re.M | re.S).group(0)
        internal = re.search(r'^resource "google_container_node_pool" "complete_internal" \{.*?^\}', promotion, re.M | re.S).group(0)
        (cls.root / "internal.tf").write_text(opt_in + "\n" + internal, encoding="utf-8")
        shutil.copyfile(REPO / "terraform/bootstrap/.terraform.lock.hcl", cls.root / ".terraform.lock.hcl")
        (cls.root / "fixture.tf").write_text('''terraform {
  required_providers {
    google = { source = "hashicorp/google", version = "= 5.45.2" }
  }
}
provider "google" {
  project = var.project_id
  access_token = "offline-fixture-not-a-credential"
  container_custom_endpoint = "http://127.0.0.1:9/"
  iam_custom_endpoint = "http://127.0.0.1:9/"
  binary_authorization_custom_endpoint = "http://127.0.0.1:9/"
}
variable "shop_observability_schedule_enabled" { default = false }
resource "google_service_account" "node" { account_id = "fixture-node" }
resource "google_project_service" "required" {
  for_each = toset([])
  service = each.value
}
resource "google_binary_authorization_policy" "application" {
  default_admission_rule {
    evaluation_mode = "ALWAYS_ALLOW"
    enforcement_mode = "ENFORCED_BLOCK_AND_AUDIT_LOG"
  }
}
''', encoding="utf-8")
        guard = re.search(r'output "gke_cluster_name" \{.*?^\}', (source / "outputs.tf").read_text(), re.M | re.S).group(0)
        (cls.root / "guard.tf").write_text(guard, encoding="utf-8")
        result = cls.run_tf("init", "-backend=false", "-input=false", "-lockfile=readonly", "-plugin-dir=" + str(cache))
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    @classmethod
    def run_tf(cls, *args):
        return subprocess.run(["terraform", "-chdir=" + str(cls.root), *args], env=cls.env,
                              capture_output=True, encoding="utf-8", errors="replace", timeout=90)

    def plan(self, mode=None, separate=True, valid=True, promotion=False,
             shop_machine=None, default_machine=OMITTED, cluster_machine=None, runtime=OMITTED, schedule=False,
             error="gke_capacity_mode"):
        values = {"project_id": "fixture-project", "deployment_operator_principal": "user:operator@example.test",
                  "gke_create_separate_default_pool": separate, "complete_promotion_enabled": promotion}
        values["shop_observability_schedule_enabled"] = schedule
        if runtime is not OMITTED:
            values["platform_runtime_enabled"] = runtime
        if mode is not None:
            values["gke_capacity_mode"] = mode
        if shop_machine is not None:
            values["gke_shop_node_machine_type"] = shop_machine
        if default_machine is not OMITTED:
            values["gke_default_pool_machine_type"] = default_machine
        if cluster_machine is not None:
            values["gke_node_machine_type"] = cluster_machine
        inputs = self.root / "inputs.tfvars.json"
        inputs.write_text(json.dumps(values), encoding="utf-8")
        result = self.run_tf("plan", "-refresh=false", "-input=false", "-no-color",
                             "-var-file=" + str(inputs), "-out=" + str(self.root / "fixture.tfplan"))
        if not valid:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stdout + result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        result = self.run_tf("show", "-json", str(self.root / "fixture.tfplan"))
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        return {x["address"]: x["change"] for x in plan["resource_changes"]}

    def test_cold_stop_presence_and_invalid_combinations(self):
        cold = self.plan("paused", runtime=False, promotion=True)
        self.assertFalse(any(a.startswith("google_container_") for a in cold))
        for kwargs in [dict(mode="running"), dict(mode=None), dict(mode="paused", separate=False),
                       dict(mode="paused", schedule=True)]:
            with self.subTest(kwargs=kwargs):
                self.plan(runtime=False, valid=False, error="Cold stop requires", **kwargs)

    def test_runtime_switch_default_preserves_daily_capacity(self):
        for mode in ["running", "paused"]:
            with self.subTest(mode=mode):
                self.assertEqual(self.plan(mode, promotion=True),
                                 self.plan(mode, promotion=True, runtime=True))

    def test_runtime_switch_cannot_destroy_protected_gke_resources(self):
        running = self.plan("running", promotion=True)
        schemas = json.loads(self.run_tf("providers", "schema", "-json").stdout)
        schemas = schemas["provider_schemas"]["registry.terraform.io/hashicorp/google"]["resource_schemas"]
        state = self.root / "terraform.tfstate"
        try:
            for address, change in running.items():
                if not address.startswith("google_container_"):
                    continue
                resource_type, name = address.removesuffix("[0]").split(".")
                # Synthetic local fixture state only; never apply or contact GCP.
                attributes = dict(change["after"], id="fixture-resource")
                state.write_text(json.dumps({"version": 4, "serial": 1,
                    "lineage": "8d022e2e-3ab1-4cc9-8ba4-30fb041174c5", "outputs": {},
                    "resources": [{"mode": "managed", "type": resource_type, "name": name,
                        "provider": 'provider["registry.terraform.io/hashicorp/google"]',
                        "instances": [{"index_key": 0, "schema_version": schemas[resource_type]["version"],
                                       "attributes": attributes}]}]}), encoding="utf-8")
                with self.subTest(address=address):
                    self.plan("paused", runtime=False, promotion=True, valid=False,
                              error="lifecycle.prevent_destroy")
        finally:
            state.unlink(missing_ok=True)

    def test_running(self):
        changes = self.plan("running")
        for pool in ["existing_default", "complete_shop"]:
            after = changes["google_container_node_pool." + pool + "[0]"]["after"]
            self.assertEqual(after["node_count"], 1)
            self.assertEqual(after["upgrade_settings"][0]["max_surge"], 1)
            self.assertEqual(after["upgrade_settings"][0]["max_unavailable"], 0)
            self.assertEqual(after["node_config"][0]["workload_metadata_config"][0]["mode"], "GKE_METADATA")

    def test_default_pool_override_changes_only_managed_default_pool(self):
        for separate, mode in [(True, "running"), (True, "paused"), (False, None)]:
            with self.subTest(separate=separate, mode=mode):
                baseline = self.plan(mode, separate=separate, promotion=separate)
                overridden = self.plan(mode, separate=separate, promotion=separate,
                                       default_machine="e2-standard-4")
                self.assertEqual(baseline.keys(), overridden.keys())
                for address in baseline:
                    before, after = baseline[address]["after"], overridden[address]["after"]
                    if address == "google_container_node_pool.existing_default[0]":
                        self.assertEqual(before["node_config"][0]["machine_type"], "e2-standard-2")
                        self.assertEqual(after["node_config"][0]["machine_type"], "e2-standard-4")
                        after["node_config"][0]["machine_type"] = "e2-standard-2"
                    self.assertEqual(before, after, address)

    def test_omitted_and_null_default_pool_override_preserve_inherited_type(self):
        for separate, inherited in [(True, "e2-standard-2"), (False, "e2-standard-8")]:
            with self.subTest(separate=separate, inherited=inherited):
                omitted = self.plan("running", separate=separate, cluster_machine=inherited)
                explicit_null = self.plan("running", separate=separate, cluster_machine=inherited,
                                          default_machine=None)
                self.assertEqual(omitted, explicit_null)
                for address in ["google_container_cluster.platform[0]", "google_container_node_pool.existing_default[0]"]:
                    self.assertEqual(omitted[address]["after"]["node_config"][0]["machine_type"], inherited)

    def test_default_pool_override_rejects_blank_values(self):
        for value in ["", " ", "\t"]:
            with self.subTest(value=value):
                self.plan("running", default_machine=value, valid=False,
                          error="gke_default_pool_machine_type")

    def test_six_vcpu_profile_changes_only_workload_machine_type(self):
        baseline = self.plan("running", promotion=True)
        larger = self.plan("running", promotion=True, shop_machine="e2-custom-6-16384")
        self.assertEqual(baseline.keys(), larger.keys())
        for address in baseline:
            before, after = baseline[address]["after"], larger[address]["after"]
            if address == "google_container_node_pool.complete_shop[0]":
                self.assertEqual(before["node_config"][0]["machine_type"], "e2-standard-4")
                self.assertEqual(after["node_config"][0]["machine_type"], "e2-custom-6-16384")
                after["node_config"][0]["machine_type"] = "e2-standard-4"
            self.assertEqual(before, after, address)

    def test_six_vcpu_profile_still_pauses_all_pools(self):
        running = self.plan("running", promotion=True, shop_machine="e2-custom-6-16384")
        paused = self.plan("paused", promotion=True, shop_machine="e2-custom-6-16384")
        for address in running:
            before, after = running[address]["after"], paused[address]["after"]
            if address.startswith("google_container_node_pool."):
                self.assertEqual(before["node_count"], 1)
                self.assertEqual(after["node_count"], 0)
                after["node_count"] = 1
            self.assertEqual(before, after, address)

    def test_sizing_is_closed_and_requires_explicit_managed_pools(self):
        for machine in ["e2-standard-8", "e2-custom-4-16384", "", "n2-standard-4"]:
            with self.subTest(machine=machine):
                self.plan("running", shop_machine=machine, valid=False,
                          error="gke_shop_node_machine_type")
        self.plan(separate=False, shop_machine="e2-custom-6-16384", valid=False,
                  error="Six-vCPU workload capacity requires")

    def test_paused_changes_only_managed_pool_counts(self):
        running, paused = self.plan("running"), self.plan("paused")
        self.assertEqual(running.keys(), paused.keys())
        for address in running:
            before, after = running[address]["after"], paused[address]["after"]
            if address.startswith("google_container_node_pool."):
                self.assertEqual(before["node_count"], 1)
                self.assertEqual(after["node_count"], 0)
                before = dict(before, node_count=0)
            self.assertEqual(before, after, address)
        self.assertEqual(paused["google_container_cluster.platform[0]"]["after"]["initial_node_count"], 1)

    def test_invalid_modes(self):
        for value in ["stop", "", "PAUSED"]:
            with self.subTest(value=value):
                self.plan(value, valid=False)

    def test_separate_pools_require_explicit_mode(self):
        self.plan(valid=False)

    def test_historical_default_pool_stays_unmanaged_for_count(self):
        for mode in [None, "running"]:
            with self.subTest(mode=mode):
                changes = self.plan(mode, separate=False)
                default = changes["google_container_node_pool.existing_default[0]"]
                self.assertIsNone(default["after"].get("node_count"))
                self.assertTrue(default["after_unknown"]["node_count"])
                self.assertEqual(changes["google_container_node_pool.complete_shop[0]"]["after"]["node_count"], 1)
                self.assertFalse(changes["google_container_cluster.platform[0]"]["after"]["remove_default_node_pool"])

    def test_historical_pause_is_rejected(self):
        self.plan("paused", separate=False, valid=False)

    def test_optional_internal_pool_follows_manual_mode_without_other_changes(self):
        running, paused = self.plan("running", promotion=True), self.plan("paused", promotion=True)
        address = "google_container_node_pool.complete_internal[0]"
        self.assertNotIn(address, self.plan("running"))
        self.assertEqual(running[address]["after"]["node_config"][0]["machine_type"], "e2-standard-4")
        for name in running:
            before, after = running[name]["after"], paused[name]["after"]
            if name.startswith("google_container_node_pool."):
                self.assertEqual(before["node_count"], 1)
                self.assertEqual(after["node_count"], 0)
                before = dict(before, node_count=0)
            self.assertEqual(before, after, name)


if __name__ == "__main__":
    unittest.main()

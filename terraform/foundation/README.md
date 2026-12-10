# Terraform Foundation

This directory manages the shared Google Cloud/GKE infrastructure with explicit resources rather than a reusable platform framework.

## Configuration inventory

- `main.tf`: provider settings, baseline APIs, Artifact Registry repository.
- `service-accounts.tf`: build/deploy/node/reviewer accounts and scoped bindings.
- `gke.tf`: cluster and explicitly managed node pools.
- `gke-capacity.tf`: explicit manual running/paused mode for separately managed pools.
- `kubernetes.tf`: namespaces/provider retained in the existing combined root.
- `legacy-default-pool-import.tf`: adoption of an existing default pool in the combined root.
- `attestation.tf`: separate signer, KMS key, note/attestor, signing IAM, and attestation source bucket.
- `binary-authorization.tf`: protected cluster admission policy.
- `clouddeploy.tf`: API, Job Runner binding, serial pipeline/targets, and source/render artifact bucket.
- `dashboard.tf`: the retained Online Shop dev dashboard.
- `outputs.tf`: resource identities and integration outputs.

Sample-only resources are removed from desired configuration; see [retirement scope](../../docs/sample-service-retirement.md). Online Shop, shared dev target, identities, trust, storage and paused capacity are retained. New plans and evidence stay private; apply requires separate authorization.

## Validation and backend

Terraform requires version 1.6 or later and the repository provider constraints/lock. Supply project/operator inputs privately in ignored files or the local session. For validation without backend initialization:

```sh
terraform init -backend=false
terraform fmt -check
terraform validate
```

The configured backend is GCS. For an existing reviewed backend, use an ignored `backend.hcl` based on `backend.hcl.example`, with `<TF_STATE_BUCKET>` and the existing `secure-delivery-platform/foundation` prefix. Backend initialization and any initial migration are separately authorized operations; never migrate an established backend as validation.

Use fresh locked plans and explicit apply authorization as described in [Operator Runbook](../../docs/operator-runbook.md#infrastructure-and-credential-safety). State and binary/JSON plans can contain private inputs; never commit them. [Bootstrap](../bootstrap/README.md) owns initial state-bucket setup.

For daily worker downtime, follow [manual GKE pause/resume](../../docs/gke-pause-resume.md).
Persist the selected `gke_capacity_mode` in the approved private foundation inputs;
separate-pool roots reject an omitted mode. The cluster and persistent resources remain.

## Provider quota requirement

The Google provider sets `user_project_override=true` and `billing_project=var.project_id`, sending the target project as the quota/billing project for provider requests. The authenticated caller needs `serviceusage.services.use` on that project. This setting grants no permissions or API enablement; the GCS backend credentials/configuration are separate.

See [provider quota configuration](https://registry.terraform.io/providers/hashicorp/google/5.45.2/docs/guides/provider_reference#quota-management-configuration). Keep the current quota setting without reproducing credential-consumer identifiers or historical troubleshooting output.

## Isolated execution roots

For a new environment, use `python scripts/prepare-greenfield.py` to generate execution snapshots from canonical Terraform sources. The generator's reviewed profile selects the environment directory; generated files are not an independently maintained Terraform copy. Its explicit allowlist includes required dashboard templates and provider lock entries, excludes private inputs/caches/plans, and writes a SHA-256 manifest. Endpoint and synthetic provisioning are excluded from this initial profile. Changing that scope requires review.

Run `python scripts/prepare-greenfield.py --check` after generation and after any source edit. Unexpected files, redirected paths and stale snapshots fail closed. Before each separately authorized plan/apply, run `python scripts/prepare-greenfield.py --check-execution <ROOT>` in the same process, where `<ROOT>` is `bootstrap`, `foundation` or `kubernetes`. The guard checks snapshot freshness, the profile's isolated authentication selection, root-specific data directory, workspace and cached backend identity. It does not authenticate, invoke Terraform or prevent a later command from supplying different arguments.

Use absolute paths for `<ENV_ROOT>`, private var-files and backend settings. Each root needs its own `TF_DATA_DIR=<ENV_ROOT>/tfdata/<ROOT>` and workspace `default`. Explicitly select approved ADC credentials; inherited Terraform arguments, variable overrides and credential overrides must be cleared. Do not copy an existing `.terraform` directory or automatically loaded tfvars into generated roots.

Keep the approved authentication location in ignored `<ENV_ROOT>/execution-settings.private.json`: `{"version":1,"sdk_config_directory":"<ABSOLUTE_ISOLATED_SDK_DIRECTORY>"}`. The guard requires that directory to match `CLOUDSDK_CONFIG` and its `application_default_credentials.json` to match `GOOGLE_APPLICATION_CREDENTIALS`; it does not read credential contents. This file stays outside generated roots and must not be published.

`TF_DATA_DIR` does not relocate local state. The generated bootstrap root declares an absolute local backend path `<ENV_ROOT>/state/bootstrap/terraform.tfstate`. Foundation uses a separately reviewed new GCS backend. Kubernetes requires a distinct backend prefix; never reuse foundation state or migrate historical state into a new environment.

Ownership and ordering:

1. Bootstrap owns the state bucket and Storage API.
2. Cloud foundation owns APIs, IAM, registry, trust, storage, cluster and node pools. Its generated root excludes the Kubernetes provider and namespace resources.
3. The separate Kubernetes root owns namespaces. Pass the exact sensitive `kubernetes_connection` output as private `cloud_connection` input, plus matching project ID. Treat state and output transport as private; never publish endpoint/CA output or tokens. A working cluster is required before planning this root.
4. Restore verified artifacts and reviewed delivery contracts before deployment. Existing attestations do not authorize different registry URIs.

For greenfield pools, the temporary cluster-created pool is removed before the separately managed default pool is created. Historical adoption remains in the combined root; do not apply that import to a nonexistent pool. The singleton Binary Authorization import is retained: after separately authorized API enablement, confirm the project policy exists before planning its import. If absent, review creation semantics rather than deleting the import automatically.

Other prerequisites include state-bucket name availability, API/quota/IAM review, node/surge capacity and the retained shared GitHub connection/repository. That connection is not created by this Terraform. Offline validation is not a live readiness check.

## Retained-foundation cold lifecycle

`platform_runtime_enabled` defaults to `true` for existing environments. It controls
runtime presence independently of `gke_capacity_mode`:

| Runtime enabled | Capacity mode | Desired state |
| --- | --- | --- |
| `true` | `running` | Cluster and separately managed pools present with workers |
| `true` | `paused` | Cluster and pools present with zero workers |
| `false` | `paused` | Runtime absent; approved foundation retained |

Cold absence requires separate-pool ownership, explicit paused capacity and
`shop_observability_schedule_enabled=false`. Historical combined-root cold stop is
unsupported. Keep existing promotion/ownership opt-ins and machine types unchanged.
Do not turn off endpoint/observability composition to simulate cold stop: those
features also own retained resources.

The switch conditionally removes the cluster, its pools, the application address/A
record, Cloud Armor policy and executable synthetic resources with their local
invocation bindings. Scheduled checks and their alerts disappear; retained
application/Collector alert configurations are disabled. It retains registry,
signing/trust resources, delivery targets/history, identities/IAM, storage, DNS
authorization/CNAME, certificate/map and SSL policy. Controller-owned Gateway,
HTTPRoute, load balancer, NEG and firewall resources remain controller-owned.

Six declarative moves preserve existing singleton addresses as index `[0]`; the
already indexed internal pool does not move. Review a fresh full plan before any
execution. The Cloud Deploy target uses the configured cluster URI even while the
cluster is absent, with creation ordering retained. A reused URI does not establish
that an old rollout can deploy to a newly created cluster.

Cluster name/location remain configured identities. `kubernetes_connection` becomes
null (and disappears from Terraform state outputs) while runtime is absent; edge
address/security-policy output fields become null. Retire namespaces through the
separate Kubernetes root while the cluster/controllers are reachable. Its execution
guard rejects cold absence or an empty connection. After recreation, transport a
fresh applied foundation connection privately before using that root; the guard
checks presence, not endpoint freshness or live reachability.

The switch grants no destruction authority. Canonical `prevent_destroy`, existing
GKE deletion-protection configuration and execution guards remain unchanged. Cold
planning against protected live resources is intentionally blocked. A future
destructive transition needs separately approved controller cleanup, exact removal
scope and a temporary reviewed change limited to retiring GKE protections; restore
canonical protections afterward. Never relax signing, trust, storage or IAM
protections. Offline fixtures do not authorize a destructive apply.

See [cold recovery safety boundaries](../../docs/cold-recovery-and-teardown.md#retained-foundation-lifecycle-controls)
for the remaining execution prerequisites.

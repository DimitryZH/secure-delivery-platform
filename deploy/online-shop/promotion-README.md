# Controlled complete-release promotion (#152)

For the subsequent single-release Dev → Stage → Prod ownership transition, use
the [unified delivery procedure](unified-README.md). The #152 records below retain
their original split-pipeline identities; they are not rewritten as #157 results.

Status: **Stage and Prod accepted on 2026-12-02**, for the explicitly approved
internal demonstration with synthetic data only. See [native promotion evidence](promotion-acceptance.json),
[separate owner risk decisions](promotion-owner-risk-acceptance.json) and
[infrastructure evidence](promotion-infrastructure-validation.json). The earlier
[implementation review evidence](promotion-implementation-validation.json) remains
historical. Refs #152.

Both `stage-001` and `prod-001` received separate explicit owner instructions and
native Cloud Deploy approvals within their fresh preflight windows, then reached
SUCCEEDED. Each environment passed one 14-request shopping journey, exact runtime
digests, health, Service/endpoint routing and native telemetry for all ten apps
plus Redis metrics. Exact synthetic keys were removed and owned forwards closed.

The original deployment revision remains `af116468ba6427676c661125024ae0421eac51e3`;
the separately reviewed validator is `123a2f0ef629191d1d34cc95029e5d5262e8d1aa`.
Dev retains its original `catalog-dev` release and deployment identity. Final
observation: three Ready nodes, Dev 15 Ready Pods, Stage 13 and Prod 13, zero
container restarts. All three environments remain running. Source, both promoted
rendered manifests and both resolved Skaffold generations now have temporary holds;
their bytes and generation identities are unchanged. Future execution still needs
its own fresh canonical guards; holds do not waive freshness checks.

No image was rebuilt, retagged or re-signed. Previous-release contracts and trust
files remain unchanged. No live rollback was executed and Issue #152 remains open.

## Identity and review gates

The accepted release-set remains
`sha256:47e32630757d416227fc8359981c65a5529b5a830af4276823fbb19c4b8a5ca3`.
Use the held candidate and original producing configuration from
[complete production acceptance](../../cloudbuild/online-shop/updated-complete-acceptance.json).
Reuse all ten application images, Redis and Collector, signatures and attestations.
There is no image build, tag change or signing action in this path.

The accepted [Dev runtime](updated-dev-acceptance.json) remains on its original
`catalog-dev` release and deployment revision. Its frozen renderer, validators,
endpoint and previous-release dispatcher are unchanged. A new `complete-shop`
pipeline has Dev, Stage and Prod profiles; its protected release snapshots all three.
It starts at Stage with initial rollout disabled, after independently checking the
actual accepted Dev runtime. Creating a second *delivery release* preserves the
same *application release-set*; it does not redeploy Dev or alter old snapshots.

Merge the implementation through canonical-main review before any live execution.
`promotion.py` compares all executable promotion files to a deployment revision
reachable from canonical main before obtaining cloud credentials. Run from those
exact reviewed bytes. Offline rendering/tests are not deployment authorization.
[Cloud Deploy release creation](https://docs.cloud.google.com/sdk/gcloud/reference/deploy/releases/create)
uses `--disable-initial-rollout` alone. `--to-target` selects an automatic initial
rollout and is mutually exclusive with disabling it. The subsequent reviewed
rollout request explicitly selects Stage; Dev is not redeployed.

## Environment-specific risk decision

The [Dev assessment](updated-dev-risk-assessment.md) remains the finding/source
record, including catalog Critical/High counts 16/60 and frontend 14/60. Existing
Dev owner acceptance covers only public demonstration Dev with synthetic data.
It authorizes neither internal Stage nor internal Prod.

For this execution, the owner separately accepted the documented Stage and Prod
risks for this exact release-set; the generation-held decisions are summarized in
the [owner record](promotion-owner-risk-acceptance.json). These scoped decisions do
not grant production security approval, approve another release-set, or replace
either mandatory native rollout approval.

Stage and Prod use the same vulnerable binaries and reachable application handlers.
Form parsing memory exhaustion (CVE-2025-61726), static-file Range CPU exhaustion
(CVE-2026-78667), and unresolved compiler bounds-check uncertainty
(CVE-2026-27143) therefore remain material. Inactive AlloyDB, unused SSH features
and non-public application gRPC reduce specific exposure, not the whole risk.

Stage/Prod have only ClusterIP Services, no Gateway/HTTPRoute/Ingress or external
load balancer, and use authenticated, temporary operator loopback forwards for
acceptance. They have no public HTTPS/Cloud Armor edge: internal requests must not
be described as WAF-protected. Dev retains its existing HTTPS/Armor controls.

Current GKE has neither NetworkPolicy enforcement nor Dataplane V2. Separate
namespaces, Redis Services, Collector configuration, release annotations and
telemetry attributes provide configuration/data/observability separation, **not
hostile-tenant network segmentation**. Other authorized cluster workloads can
reach these Services; host-mounted Collector visibility and the reused telemetry
GSA also remain shared trust assumptions. A compromised workload or resource
exhaustion could affect the shared cluster, including Dev. Dedicated placement,
resource requests/limits and capacity reserves reduce contention but do not
eliminate that risk. No claim of confidential-data or production-grade isolation
is made. Stronger network isolation needs a separately reviewed cluster change.

Recommendation: conditional GO only for trusted internal demonstration Stage and
Prod, synthetic data, no hostile tenants, and **explicit owner acceptance separately
naming each environment and this exact release-set**. Until then: NO-GO for live
promotion. This is not a blanket exception, finding remediation or production
security approval. Keep admission, IAM, signature and artifact controls intact.
The known Dev Collector deadline/loss observation remains unresolved; acceptance
checks actual correlated signals but does not claim loss-free telemetry.

Record only a real owner decision in a create-only, generation-pinned, held private
GCS object. Each environment has its own exact schema:

```json
{
  "version": 1,
  "environment": "stage",
  "release_set_id": "sha256:47e32630757d416227fc8359981c65a5529b5a830af4276823fbb19c4b8a5ca3",
  "decision": "pending",
  "scope": "internal demonstration; synthetic data only; shared trusted cluster",
  "owner_approval_reference": "",
  "accepted_at": ""
}
```

`pending` intentionally fails preflight. After explicit owner acceptance, the
trusted operator records `owner_accepted`, the actual approval reference and UTC
time, protects/readbacks the object, and retains its generation URI and SHA-256.
The tool checks scope and binding; it cannot independently establish authorship of
an arbitrary operator-written approval reference. Never manufacture owner consent.
Repeat separately with `environment: prod`; do not repurpose the Dev decision.

## Infrastructure and capacity

After merge, use the existing isolated foundation generation/execution procedure,
backend, approved identities and private var-file. Set
`complete_promotion_enabled = true` persistently, retaining `gke_capacity_mode =
"running"` and all existing selections. Generate/check roots and create a **fresh
full plan**, with normal refresh and locking. Never apply the pre-merge preview.

The reviewed preview has ten creates, no existing updates/deletes/replacements:
Stage/Prod Cloud Deploy targets (both require approval), one serial pipeline, two
exact namespace KSA bindings on the existing telemetry GSA, two stdout exclusions,
two dashboards using existing metrics, and one shared internal worker pool.
Existing project exporter roles, human administrative access, Dev pool, targets,
pipeline, ingress and monitoring infrastructure remain unchanged. Feature-disabled
control plan is no-change. Stop for unrelated drift or a different live plan scope.
Apply the reviewed fresh plan through the existing canonical procedure; retain
private plan/input provenance and verify a full no-change control plan afterwards.

The incremental pool is one `e2-standard-4`, 50GB `pd-standard`, fixed manual count,
existing node identity/metadata mode and surge 1. Baseline shared cluster becomes
10 vCPU versus observed global quota 16; one 4-vCPU surge totals 14. Quota does not
reserve zonal stock or concurrent upgrades. No extra load balancer, exporter
identity, scheduled function or alert destination is introduced.

Both internal environments select this pool. Their Collector agents request 100m
CPU/512Mi each, retaining 800m/768Mi limits; Dev Collector requests remain unchanged.
Dev's existing DaemonSet will also cover the new node, and its demand is included
in the projection. The explicit per-node placement model fits the first Stage then
Prod deployments with the existing operational reserves. This is a projection,
not live capacity acceptance. Every promotion rechecks actual allocatable space,
foreign Pods, placement, Redis Recreate semantics and overlap. Future rolling
updates may need more capacity; do not weaken the overlap guard to fit them.

The optional pool follows the same running/paused lifecycle. Once enabled, review
all **three** pool count changes in a full pause/resume plan; never flip the feature
back to false to pause (the pool has prevent_destroy). See
[GKE lifecycle](../../docs/gke-pause-resume.md). #152 leaves all environments running.

## Operator execution after merge and owner decisions

Use existing private operator execution context, not an inherited ambiguous SDK or
kubeconfig. Install the pinned operator dependency only if absent:
`python -m pip install -r deploy/online-shop/promotion-requirements.txt`.
This changes no workload image. Keep command output, source bundles, sessions and
raw cloud responses in ignored private execution storage.

All commands below use `python deploy/online-shop/promotion.py ACTION` and these
common arguments (PowerShell arrays are convenient):

```powershell
$common = @('--candidate', $heldCandidateLocalFile,
  '--deployment-revision', $mergedImplementationSha,
  '--release', $fullCompleteShopReleaseResource)
```

The release resource must be a new fixed ID beneath
`projects/sdp-gcp/locations/us-central1/deliveryPipelines/complete-shop/releases/`.
Choose it once and retain intent files; never create another ID to evade recovery.

1. `prepare @common --output-dir $newPrivateBundleDirectory` independently verifies
   all eleven component proofs plus Collector support and the held accepted
   candidate. It produces a deterministic closed source archive, three inventories
   and reviewed Skaffold profiles, without a build section.
2. `create-release @common --bundle $newPrivateBundleDirectory` uploads create-only
   protected source and creates the Cloud Deploy release with no initial rollout.
   Wait for native render SUCCEEDED. Never patch release snapshots or artifacts.
3. Stage: add `--environment stage --risk-object $stageHeldGenerationUri
   --risk-sha256 $stageDecisionSha256`. Run `preflight @common ...`, then
   `request @common ...`; request performs its own fresh preflight and creates one
   pending native rollout. It does **not** approve it.
4. Immediately before human approval, rerun `preflight` with the same arguments.
   Its mutable observation window is five minutes; artifact protection must cover
   at least 75 minutes. Resolve stale/blocked observations before approving.
   A separately authorized owner/approver uses the existing native Cloud Deploy
   approval procedure. `requireApproval=true` remains mandatory. There is no
   approve action, automation or bypass in this CLI. Native approval remains an
   explicit human operation; the console itself does not enforce the local
   preflight timestamp. See [promotion and approvals](https://docs.cloud.google.com/deploy/docs/promote-release).
5. After native APPROVED/SUCCEEDED, run `runtime @common ...`, then
   `journey @common ... --output-dir $newStageJourneyDirectory`. Journey owns scoped
   kubeconfig and two loopback forwards; it checks catalog, product details,
   currency, cart, checkout and confirmation once. Finally it DEL/EXISTS only its
   exact synthetic Redis session key and closes its own process trees. Failed
   journeys retain ownership records; never flush Redis or kill unrelated helpers.
6. `accept @common ... --journey-dir $newStageJourneyDirectory` checks current exact
   runtime digests, controller/endpoint health, namespace identity, enforced
   Binary Authorization, Dev preservation and native correlated traces/logs/metrics
   for all ten apps plus Redis. It polls propagation without replaying checkout and
   writes a generation-held Stage acceptance record. Retain its URI/hash.
7. For Prod repeat steps 3–6 with `--environment prod`, its independent owner
   decision and additionally `--stage-acceptance $stageHeldAcceptanceUri
   --stage-acceptance-sha256 $stageAcceptanceSha256` on preflight/request. The held
   Stage proof must bind this same new Cloud Deploy release, approved successful
   Stage rollout and current healthy Stage. Prod cannot skip Stage. Both actual
   Dev and Stage are rechecked during Prod acceptance.

A timed-out create is recovered by native lookup under its fixed identity, never
blind retry. Local fsynced exclusive intent records prevent resubmission if outcome
is still unknown. Existing source/rollout collisions fail closed. Do not delete
intent records, invent a replacement ID, edit API evidence or reuse another
environment's snapshot. Resolve an absent outcome through the canonical recovery
review before any new mutation. Risk acceptance does not override a failed trust,
capacity, freshness, isolation or runtime check.

For the initial #152 execution, the old bare SDK name failed to start on Windows;
an absolute-path invocation then failed SDK argument validation before a release
API request. Native lookup confirmed the fixed release absent. After this focused
SDK correction merges, retain the rejected command, local error evidence and
original intent hashes. Only with proven pre-API failure and a fresh native 404,
archive the failed local source/release intents (never erase them), regenerate the
bundle from the corrected canonical deployment revision, and reuse the same fixed
release ID. Existing protected source objects remain untouched. This narrow
recovery does not authorize resubmitting an unknown server-side create outcome.

For an already created immutable release, `--deployment-revision` always remains
the original protected source/render revision. A later narrowly scoped validator
correction can be selected with `--validator-revision <merged-validator-sha>` for
preflight/request/runtime/journey/accept only. Both revisions must be canonical-main
reviewed. All promotion policy, Skaffold, operator requirements, accepted evidence
and runtime acceptance code must still match the deployment revision; the current
promotion program must exactly match the validator revision. Source/rendered bytes,
inventory commitments and native release annotations remain bound to the original
deployment revision. Never recreate/reannotate the release for a validator fix.
Retain the reported validator revision separately alongside the held acceptance
record and its unchanged deployment identity. A validator override cannot prepare
or create source for a different deployment revision.

Resolved Skaffold permits only the observed native `deploy.logs.prefix: container`
presentation default in addition to `kubectl: {}`. The complete closed config
rejects other deployers, hooks, namespace overrides, manifests and build artifacts.
Native schema versions remain explicitly bounded; future defaults require review.

## Evidence and remaining boundaries

Retain private native API observations, protected source/rendered generations,
release annotations/inventory hashes, owner decisions, approval/rollout identities,
exact running digest checks, per-environment journeys and scoped cleanup. Publish
sanitized outcomes with producing/deployment identities and held evidence hashes;
never publish credentials, session IDs, private endpoints or raw checkout data.
No Stage/Prod runtime claim may be made from offline fixtures or Terraform plans.

Dashboards reuse existing Google Monitoring/Trace/Logging; each query, app resource
and Collector filter carries its environment. Redis uses separate namespace DNS
and data. Internal acceptance traffic uses owned authenticated port-forwards.
Existing public Dev synthetic monitoring is preserved. There is no continuous
Stage/Prod synthetic check: the existing external runner cannot reach ClusterIP,
and introducing VPC connectivity/a new runner is outside this focused path.

Preserve all previous candidate/source/rendered generations and signatures, and
[previous-release compatibility](../../cloudbuild/online-shop/previous-release-v1.json).
No live rollback is performed. Environments remain running after successful live
acceptance; implementation approval alone is not acceptance of a live promotion.

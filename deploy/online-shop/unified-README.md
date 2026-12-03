# Unified complete-shop progression (#157)

Status: #158 and #159 merged. The held baseline passed and a fresh full Terraform
plan applied only the legacy writer suspension; its full control plan reported
no changes. Release `trail-supply-157-47e32630` rendered successfully for all three
targets. Fresh Dev preflight passed with #159's validator; `dev-001` SUCCEEDED
(UID `d5ee24bf809a45e48847a2c648ae5f01`, no native approval required).
Dev journey then stopped before checkout: the runtime validator treated the
DaemonSet controller's native per-node affinity as template drift. Execution is
paused for canonical-main review of that focused validator correction. Stage/Prod
remain on their accepted historical release. This is not runtime acceptance. The original
[implementation review evidence](unified-implementation-validation.json) remains
historical.
Refs #157.

After the affinity correction merges, reuse the existing held baseline, source
bundle, release and successful Dev rollout. Preserve deployment revision
`1f1bfde3fd39195e5c876d69fea2d7fd8ea3f327`; pass the correction's canonical merge
revision separately as `--validator-revision`. Resume with Dev `journey`, then
`accept`; no checkout was performed by the blocked journey. Do not repeat the
baseline, Terraform apply, source preparation, release creation or Dev rollout.
Stage and Prod still require their separate pending native
approvals and the new same-release predecessor acceptances.

## Ownership and immutable identities

`unified.py` adds the missing Dev-first path to the existing `complete-shop`
pipeline. It uses the accepted application release-set
`sha256:47e32630757d416227fc8359981c65a5529b5a830af4276823fbb19c4b8a5ca3`,
all existing images, Redis/Collector, signatures and attestations. No image build,
retag or re-sign action is provided. The three-profile source is a deterministic
archive with protected source/inventory commitments; initial rollout is disabled.
A new fixed release ID is chosen once for the complete sequence.

The transition begins from the reviewed [accepted #152 evidence](promotion-acceptance.json).
Historical Dev is independently checked against its original `catalog-dev`
release, original deployment revision and actual Pod/controller labels. Historical
Stage/Prod are checked against their accepted `complete-shop` release. A new held
baseline records those identities, namespace/controller UIDs and current Dev edge
and monitoring configuration. It does not relabel an old snapshot or recreate a
historical acceptance record.

After canonical merge, a fresh full Terraform plan opts into
`complete_unified_ownership_enabled=true`. The reviewed preview changes **only**
`catalog-dev.suspended: false -> true` in place: no create, delete or replacement.
Historical releases, snapshots and rollback references remain available. The
existing `complete-shop` pipeline stays active. Every new preflight requires this
single-writer state, no conflicting in-flight rollout and no automation in either
pipeline. Other reconciling controllers, unexpected delivery labels, replaced
controller/namespace UIDs and unrelated configuration drift fail closed.

Cloud Deploy applies the same named Dev resources in place; its native labels and
Pod templates converge to the new `complete-shop` release through the normal
rollout. No force adoption, manual Pod relabel, resource deletion or Dev namespace
recreation is used. Once Dev passes the new rollout and acceptance, subsequent
stages require **this new release's Dev acceptance**, never historical #150 as a
permanent predecessor. Prod requires both new Dev and Stage acceptance, their
current healthy runtimes and matching successful native rollouts in this release.

## Existing capacity and scope of risk decisions

Read-only assessment found that the current single internal worker cannot satisfy
full Stage/Prod old/new rolling overlap. The implementation keeps all three
existing nodes and the existing CPU/memory limits, application requests, 800m
operational reserve and 100m/128Mi per-node headroom. The unchanged canonical
capacity algorithm is reused; it still accounts for actual foreign Pods, old Pod
placement, full rolling overlap, Redis/metrics Recreate combinations and pending
Pods. An aggregate CPU total is insufficient.

Dev application selectors are unchanged. Stage/Prod can use the three existing
Linux/amd64 GKE_METADATA nodes, and their namespace-scoped Collector DaemonSets
cover all eligible nodes. Each internal agent retains its reviewed 100m/512Mi
request and 800m/768Mi limit. The steady-state addition is four agents (400m CPU,
2Gi memory requested), not extra VM/node pools, exporters or monitoring services.
Current sequential projections fit Dev, then Stage, then Prod, including the
expanded foreign agents. These are projections; each live stage must re-evaluate
actual placement and capacity. The last projection has only 166m aggregate CPU
left **after** full overlap and the existing reserves.

Placement is broader than #152's internal pool and can increase contention with
Dev. The retained decisions are scoped to each environment, this exact image
release-set and a shared trusted cluster, rather than a Cloud Deploy release ID.
The binaries, public/internal exposure, identities, resource limits and data scope
are unchanged. No new risk decision is manufactured by this implementation:
Dev reuses the explicit reviewed public-demo/synthetic-data decision in #150;
Stage/Prod reuse their generation-held internal-demo decisions. The placement
change is explicit for implementation review. A scope change or newly material
risk outside those decisions still requires owner acceptance before execution.

Do not infer future update/rollback capacity from this first sequence. A
conservative projected later Dev repeat with both expanded internal agents does
not fit the pinned Dev placement. Actual post-rollout distribution must be
assessed afresh; later operations may need a focused capacity/placement correction.
The guard remains blocking in that case. This issue does not promise a successful
live rollback or weaken reserves to make a plan fit.

## Canonical execution after merge

Run the exact merged files with `python deploy/online-shop/unified.py ACTION`.
Use the existing private operator context, candidate file, project, backend and
root-specific execution guards. No unmerged preview plan may be applied.

Common arguments are `--candidate <accepted-local-file> --deployment-revision
<merged-implementation-sha> --release <full-complete-shop-release-resource>`.
Keep this deployment revision fixed after source creation. A separately merged
`--validator-revision` may be used only for preflight/request/runtime/journey/accept;
all other frozen contracts must still match the deployment revision. It cannot
create a baseline or replacement source. Raw records, sessions, credentials and
operator paths stay in ignored private storage.

The validator override may update `unified.py` and `unified-acceptance.py` only
when both match the reviewed validator revision on canonical main. All remaining
deployment contracts, including edge checks, policy and rendered source inputs,
remain bound to the original deployment revision. For DaemonSet children, runtime
accepts only Kubernetes' exact native affinity form: one `metadata.name In` field
matching the Pod's actual node, no additional terms/preferences, and one controlling
DaemonSet owner reference matching the observed controller UID. Its template must
retain the reviewed node selector and no affinity. Deployment affinity is still
compared exactly; eligible-node, health and complete agent-coverage gates remain.
See the [Kubernetes DaemonSet scheduling contract](https://kubernetes.io/docs/concepts/workloads/controllers/daemonset/#how-daemon-pods-are-scheduled).

1. `baseline --output-dir <new-private-directory>` verifies accepted artifacts and
   current historical runtime/ownership, Dev edge and monitoring, then creates a
   generation-held baseline. Retain its returned URI/hash.
2. Persist the unified ownership opt-in in the same approved foundation var-file.
   Regenerate/check isolated roots and review a **fresh full plan**. Expect only
   the catalog-dev suspension update. Apply through the existing authorized
   procedure; verify a full no-change control plan. Do not change IAM, nodes,
   endpoint, monitor source, alert policies or existing complete-shop targets.
3. `prepare --output-dir <new-bundle>` then `create-release --bundle <bundle>`.
   Retain the fixed release ID and exclusive intent records. Wait for all three
   native renders to succeed. There is no automatic initial rollout.
4. Dev: `request --environment dev --baseline <held-uri> --baseline-sha256 <sha>`.
   This performs fresh preflight, including current source/render, writer, edge,
   full overlap and Gateway server dry-run checks, then creates `dev-001`.
   Dev keeps its existing no-approval target policy; this task authorizes deployment.
5. After Dev SUCCEEDED, `journey` with the same arguments and a new `--output-dir`
   checks the public HTTPS storefront/catalog/cart/checkout/confirmation. Only an
   owned Redis forward is used. `accept --journey-dir <directory>` validates exact
   runtime, native traces/logs/metrics, original control fingerprints and a fresh
   **naturally scheduled** synthetic success correlated to the current frontend,
   plus HTTPS uptime results. It polls propagation without replaying checkout or
   manually triggering monitoring. Hold the returned Dev acceptance URI/hash.
6. Stage: add its existing `--risk-object/--risk-sha256`, the held baseline and
   `--dev-acceptance/--dev-acceptance-sha256`. `request --environment stage` creates
   only a pending native approval. Immediately before owner approval, rerun fresh
   `preflight`; its mutable window is five minutes, protection minimum 75 minutes.
   Obtain an explicit owner instruction for this exact pending rollout, then use
   the native approval procedure. The CLI has no approve/bypass action.
7. After Stage APPROVED/SUCCEEDED, run its `journey` and `accept`. It uses owned
   loopback forwards, exact-key DEL/EXISTS and closes owned helpers. Native signals,
   Dev preservation and scheduled monitoring must pass. Retain held Stage proof.
8. Prod: supply both new Dev and Stage acceptance URI/hash pairs, its own retained
   risk decision and the baseline. Repeat pending request, fresh preflight,
   separate owner/native approval, journey and acceptance. No stage may be skipped.
9. Verify one native release has exactly one successful rollout per target,
   identical images, current ownership and healthy workloads. Protect the same
   source/rendered/resolved generations with holds, publish sanitized acceptance
   evidence and open one final PR with `Refs #157`. Leave all environments running.

For preflight/request/runtime/journey/accept after Dev, keep providing the baseline
and all applicable predecessor pairs. Native rollouts and held acceptance objects
are looked up by fixed identity; unknown outcomes are recovered by readback, never
blindly resubmitted. Do not delete intents, invent replacement release IDs, patch
source/rendered objects or treat an approval for a different release as reusable.
Failed read-only checks justify diagnosis and a fresh check, not another checkout.

## Security and remaining boundaries

Dev preserves the same 45-resource public edge inventory, HTTPS certificate/DNS,
MODERN TLS policy, enforced Armor rules, Binary Authorization and monitoring
function/check/alert identities. Known API defaults are normalized narrowly:
HTTPRoute parent group/kind and an omitted root path match; all other source
specifications remain exact. Effective HTTPS health and the benign existing Armor
probe, current Gateway/route reconciliation and policy attachment are checked.
Monitor function revision/build are bound to the accepted #150 artifact. Edge and
monitoring fingerprints and namespace/controller UIDs must remain unchanged.

Stage/Prod retain 39 internal resources each and no public routes, ingress or
external Service. Shared-cluster placement is not hostile-tenant network isolation:
NetworkPolicy remains unenforced. Existing vulnerability and Collector timeout/loss
limits remain; successful signal correlation does not establish loss-free export.
No continuous internal synthetic runner, new infrastructure, vulnerability
remediation, failed-update simulation, advanced strategy or live rollback is added.

The old pipelines/releases, frozen validators and previous-release dispatcher stay
retained. Direct deployment through suspended catalog-dev is intentionally blocked.
Any future rollback that needs that writer must use a separately reviewed explicit
single-writer handoff, or a reviewed rollback path in complete-shop. Never silently
unsuspend the historical writer. Preserving artifact compatibility is not claiming
that a live rollback or its capacity has already been validated.

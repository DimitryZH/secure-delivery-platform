> Updated catalog artifact production and trust verification completed at SDP
> `bf68bad63ec28f927e9ff0a35174b8fe797716a8`. Catalog acceptance merged at
> `2f472fe8cb10712c972d783fcfc918816cd204a9`; subsequent production retains the
> original catalog identity and fresh accepted-chain checks. See
> [sanitized catalog acceptance](../../cloudbuild/online-shop/updated-catalog-acceptance.json).
> No runtime, deployment or live rollback acceptance is established.

# Complete Online Shop in dev (issue #100)

For controlled promotion of the accepted updated complete release, use the
[Stage/Prod procedure and environment-specific risk assessment](promotion-README.md).
Its implementation review evidence does not establish live Stage/Prod acceptance.

Active workload: **Online Shop**. Sample-service is retired; any sample preservation or health observations below are **historical evidence only**, never a prerequisite for recovery, delivery or acceptance. Existing recorded runs retain their original results.

The historical complete dev integration for [#100](https://github.com/DimitryZH/secure-delivery-platform/issues/100) used reviewed SDP `00e925e724808ac80f1313fb85da1c6b3ec19f3f`, application AML `89fd1cde8285761cc2a35dfb22d145adb2eed980` and Redis dependency contract `23b5b28de59e73fbfe2d4eff027f33bd82ae5e26`. The full application was deployed together; no service subset was promoted independently. See [sanitized validation](complete-validation.json).

**Recorded decision: signals acceptance passed for the preserved journey; pending review of #100.** Merged validator `55e6706edffc1b05bfb2104be20232ceb4f1ff18` returned CLI exit 0 with its normal independent guard. Actual deployment remains `0c12993dccb802b47270ca2730a4e0c2005a98a6` and producing configuration remains `00e925e724808ac80f1313fb85da1c6b3ec19f3f`. Only the original journey record was added to a copy of the historical snapshot. No deployment, journey, traffic or live mutation occurred. This validates the recorded run, not current application state. Historical failures remain unchanged.

## Active delivery configuration

Use the [reviewed environment binding and staged catalog acceptance procedure](../../cloudbuild/online-shop/README.md#reviewed-environment-binding-and-stage-gates). Historical runs in this document keep their original configuration/references; they are not acceptance of the active environment. A complete release requires a newly verified accepted catalog and Collector proof for the active binding. Missing build IDs, generations, hashes or occurrences block the corresponding stage. No old attestation authorizes a new registry URI.

`endpoint_enabled` in [deployment-policy.json](deployment-policy.json) is a required exact boolean in a closed version-1 project/binding-specific policy, pinned to the reviewed deployment SHA. The legacy field in [environments.json](../environments.json) remains immutable producing evidence and does not control this render. Producing/signing contracts and accepted candidate identity remain unchanged. `false` renders exactly 39 resources, without Gateway, HTTPRoutes or endpoint policies; exact inventory rejects their unexpected addition. Common capacity, artifact protection, admission, digest and source guards remain required. `true` renders all 45 resources and retains endpoint infrastructure/DNS/TLS/Armor, redirect and actual Gateway server-side dry-run guards. Changing this mode requires review and a new protected render/release; a snapshot cannot turn it off. Public endpoint journeys reject endpoint-off mode. Endpoint/synthetic infrastructure remains a separate provisioning decision.

Collector exporter project/resource attribution must match the active binding. Catalog release/digest attributes are filled from the validated candidate during rendering. Redis cleanup derives its dev target from the same environment, retains exact session ownership and DEL/EXISTS scope, and remains independent of renewed cloud verification.

## Active source adoption

The active source is `12ca7759918d5ceb1f6afb89ce200f4b3a434fa6` under
`workloads/trail-supply`. Frozen hashes and the extracted runtime contract come
from Git objects at that revision. Existing service identities, resources, endpoint
mode and exact 39/45-resource inventories are preserved; loadgenerator is excluded.
Inherited AML image references are replaced only by independently verified SDP artifacts.

The catalog acceptance in [updated-policy.json](updated-policy.json) merged in PR #147 with verified artifact/signature evidence.
All ten application images require the new `SOURCE_REVISION`: catalog build,
independent verification, separate signing and accepted catalog first, then nine
application builds and complete verification/signing. The [creation contract](../../cloudbuild/online-shop/README.md#source-revision-activation)
defines supporting-artifact reuse and review boundaries. Prior acceptance records
remain historical; they do not establish a release of the updated source.

The [catalog expectations](catalog-expectations-v1.json) are derived from the pinned
`products.json`; `acceptance.py catalog` checks all nine IDs and their source data,
including prices. The complete journey checks the updated product, quantity,
confirmation and empty-cart interfaces. Cart/session protobuf compatibility does
not preserve product meaning or prices: the same IDs resolve against the selected
catalog after update or rollback. Use new isolated sessions and exact owned-key
Redis cleanup; do not reuse persisted carts as acceptance evidence, flush shared
Redis or introduce a data migration.

## Updated complete artifact acceptance (#148)

The complete updated artifact set was produced using merged configuration
`2f472fe8cb10712c972d783fcfc918816cd204a9`, with the accepted catalog at its original
producing revision. See [the complete acceptance evidence](../../cloudbuild/online-shop/updated-complete-acceptance.json)
for all eleven immutable members, build/plan/config identities, protected candidate
generation and transport hash, separate signing build and exact signature readbacks.
Redis and the separately trusted Collector were verified and reused. The prior
release, recovery bindings and protected evidence remain unchanged. This record
was merged for artifact acceptance in PR #149. The separately authorized Dev
runtime execution is recorded below; this does not authorize other environments.

Catalog and frontend automatic scans completed for exactly two digests. Native
SPDX 2.3 SBOM subjects, generation-pinned bytes and hashes were verified (57 and
48 packages). Catalog findings were 16 Critical / 60 High / 39 Medium / 3 Low;
frontend findings were 14 Critical / 60 High / 39 Medium / 2 Low. These are provider
occurrence counts, not deduplicated CVEs. Important affected versions and available
fixes are recorded in the evidence. Missing `os-release` limits OS coverage for
these scratch images. No blanket risk exception is approved: owner review and a
separate dependency/source update are proposed before runtime promotion.

The Container Scanning API and inherited repository scanning state were restored
to disabled; the explicit repository override remained absent. On-Demand Scanning
was not enabled. The expected scanning charge is USD 0.52 plus build/storage;
actual billing is unavailable. The service-generated regional SBOM bucket is
retained with uniform bucket-level access; no existing retention policy changed.
Native build metadata resolved the SDP Git revisions, but image provenance queries
exposed no native SLSA attestation. SDP verification and Binary Authorization
signatures do not substitute for that provenance. SBOM envelope signatures were
retained without an independent cryptographic verification claim.

## Updated Dev runtime acceptance (#150)

The owner explicitly accepted the documented residual vulnerability risk for
release-set `sha256:47e32630757d416227fc8359981c65a5529b5a830af4276823fbb19c4b8a5ca3`
in public demonstration **Dev with synthetic data only**. This is an
environment-specific decision, not a blanket exception or production security
approval. See the [risk assessment and owner decision](updated-dev-risk-assessment.md).

Execution used merged deployment/validator
`a0ddcd21157561b313f474cd0fac08a94ab9ac12` and retained the original producing
SHA, candidate generation/hash and all eleven artifact identities. A fresh full
Terraform plan resumed only the two existing pool counts; two Ready nodes and
automatic recovery passed, followed by a No changes control plan. No application
or supporting image was rebuilt, republished or re-signed.

Cloud Deploy release `trail-supply-dev-150-47e32630` was created with immutable
source/inventory annotations and no initial rollout. Source, rendered and resolved
Skaffold generations/bytes/retention passed verification. Canonical enforcement
preflight returned READY; the single `dev-150-001` rollout succeeded. Runtime
acceptance passed exact digests, attribution and health for all eleven members,
two Collector agents and the singleton Redis metrics collector: 14 Ready Pods,
zero restarts, Ready endpoints and internal DNS.

TLS 1.3, HTTP-to-HTTPS redirect, healthy frontend backend and current Gateway/
route/policy reconciliation passed. Three clean GETs returned 200; the two
previously reviewed inert SQLi/XSS probes returned 403 with exact native enforced
WAF verdicts. Armor rules, admission enforcement and project IAM bindings remained
unchanged. No load test, temporary throttle rule or new negative admission test
was introduced; actual throttle-429 verification remains deferred.

All nine source-derived products, names and prices matched. One canonical public
checkout passed in 14 HTTP requests with EUR, quantity two, updated Trail Supply
confirmation and empty cart. Exact owned Redis-key cleanup passed and its forward
closed. Canonical signals passed for 445 spans, 470 native linked logs, all ten
applications, Redis metrics and 14 cross-service edges; duplicate stdout entries
were zero in that bounded window. Six dashboard queries matched their reviewed
definitions and exposed updated-release data, while retaining older series in
their fifteen-minute windows.

The previously deployed synthetic source accepted only the old empty-cart text.
The already merged compatible source was deployed through a focused full
Terraform plan: source ZIP replacement and function source/version update only.
The previous ZIP was preserved with exact-byte readback and a temporary hold;
schedules, checks, policies and identities were unchanged. Natural HTTPS/synthetic
checks passed. The normal scheduled diagnostic confirmed three GETs, native W3C
function/client/frontend/downstream correlation, unique edge matches and enforced
Armor, with the exact synthetic session key absent and the owned forward closed.

**Observed telemetry limitation:** two Collector log-export timeouts reported ten
dropped records (eight before checkout, two later). Required checkout and scheduled
correlation passed; loss-free delivery and a root cause are not established. The
existing five-second exporter timeout was not changed through an unreviewed
configuration. A focused resilience investigation remains follow-up work.

See [sanitized runtime evidence](updated-dev-acceptance.json) for exact resource,
generation/hash, rollout and validation references. Previous held candidates,
eleven manifests/signatures and fixed rollback compatibility remain preserved;
no live rollback or stage/prod promotion occurred. Both worker groups remain
running for subsequent Dev work. This runtime record is proposed for review.

## Controlled failed-build retries

The normal complete-release submit path keeps returning matching executions and
never blindly resubmits them. After inspecting a confirmed terminal failure, use
[retry.py](../../cloudbuild/online-shop/retry.py) for an explicit native regional
Cloud Build retry of the latest failed component execution:

```text
python cloudbuild/online-shop/retry.py --configuration-revision <ORIGINAL_MERGED_PRODUCING_SHA> --component <COMPONENT> --failed-build <LATEST_FAILED_BUILD_ID>
```

The client verifies the original canonical-main producing files and exact request
through the existing matcher. A successful or active replacement is reused. A
stale failure, changed request, cancelled build, ambiguous replacement or exhausted
four-execution component budget blocks another POST. Each retry requires a
fifteen-minute cooldown after the latest failure. An exclusive durable local
intent is written before the retry; an uncertain response triggers lookup only.
Do not erase an intent to retry an uncertain operation. Coordinate a single
operator for a component, as with ordinary submission; the local intent is not a
distributed lock.

The service clones the original immutable Git source and reviewed request. This
operational client changes no producer, verifier or signer trust file, remote
executable, source pin, build arguments, artifact tag/digest rules, timeout, IAM or
worker pool. The retry's new build ID must still pass normal independent build and
registry verification. Previous successful components and the accepted catalog
must be reused; a retry is not release acceptance.

## Previous release compatibility

The active toolchain deliberately rejects prior source/profile combinations.
[previous-release.py](../../cloudbuild/online-shop/previous-release.py) is the
separate entry point for the retained complete release
`sha256:f8b585b4334eddb2a7e4962ca54bfbdbc7fb96e7751083c57d3d3924f7459f25`,
produced by SDP `66b636f074ac9270a5b2617d27d3261ce0ec1872` from AML
`67b6cd85ae01c698bbf86904d953d5145b7b5820` / `workloads/online-shop`.

The dispatcher first verifies that exact candidate identity and its own executing
files at the supplied immutable current canonical-main review revision. It then
verifies main ancestry of the fixed pre-adoption snapshot
`d0478f38680c869bf05a5401b3dd1bc602ececd2` and materializes only the
[closed, hash-pinned file set](../../cloudbuild/online-shop/previous-release-v1.json)
from Git objects with regular-file mode checks. Environment, release binding and
previous policy/recovery bindings must still match. The selected program runs in
an isolated temporary directory with Python isolation and the original candidate
bytes; no working-tree source or caller-selected contract is executable.

The original source, configuration, build/digest/release-set identities, catalog
records, signatures and recovery bindings remain unchanged. Original independent
verification, producing/deployment compatibility, main review, admission, protected
source/render and preflight controls still run. There is no shared-file exception
for adoption; later incompatible changes fail closed. A snapshot/binding change
requires another explicit reviewed compatibility update.

The closed action set supports `verify`, read-only `inspect`, `prepare`, `preflight`
and `capacity`, `runtime`, `signals`, `verify-release`, plus guarded `journey` /
`endpoint-journey` acceptance. Journeys retain the original fresh independent guard,
approved origin, request budget, isolated session and scoped cleanup. It excludes
builds, signing, publication and rollout actions. For example, after review/merge:

```text
python cloudbuild/online-shop/previous-release.py verify --review-revision <CURRENT_MERGED_SHA> --candidate <RETAINED_CANDIDATE_JSON>
python cloudbuild/online-shop/previous-release.py prepare --review-revision <CURRENT_MERGED_SHA> --candidate <RETAINED_CANDIDATE_JSON> --clouddeploy-release <REVIEWED_RELEASE_RESOURCE> --output-dir <NEW_OUTPUT_DIRECTORY>
```

The historical snapshot is the default deployment revision for compatibility
preparation; a different immutable deployment revision must pass the original
byte-compatibility guards. Fresh cloud evidence, protection, authority, target
approval and separate execution authorization are still required. Offline
compatibility does not establish live rollback eligibility, implement the later
failed-update/rollback exercise or authorize any cloud operation.

## Workload placement and manual resume

All ten application Deployments, Redis and the singleton metrics Collector select
`delivery-capacity=complete-shop-dev`, the existing label on the application pool
in [complete-shop.tf](../../terraform/foundation/complete-shop.tf). The Collector agent
DaemonSet keeps its Linux/amd64/metadata-server selector across both pools and its
**300m CPU / 512Mi memory** request. No pool size, machine type, resource request,
PriorityClass or application image changes. Inventory remains 45 resources with the
endpoint enabled (39 with it disabled).

This is a hard [node selector](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/#nodeselector),
not a scheduling preference. Equal-priority application Pods can otherwise fill the
smaller node before its agent. Applications now wait for the application pool instead
of consuming the smaller node's Collector budget, regardless of resume ordering.
Pinning only two small services would free 200m in the observed placement but leave
just 14m after the missing 300m agent; that does not provide a robust local margin.
A uniform workload-pool contract avoids service-specific placement exceptions.

[PriorityClass](https://kubernetes.io/docs/concepts/scheduling-eviction/pod-priority-preemption/)
was considered but is not added. `preemptionPolicy: Never` orders pending Pods but
cannot recover CPU already allocated before an agent enters the queue.
`PreemptLowerPriority` could displace singleton applications or Redis; scheduler
preemption is not a controlled application recovery or an availability guarantee.
DaemonSet affinity to its individual node is expected; removing it would hide missing
per-node log coverage. This change introduces no new preemption policy.

The capacity guard honors selectors and rejects unsupported scheduling constraints.
Old replicas remain charged to their real nodes; new application replicas obey the
workload-pool selector. Every before/after placement combination of singleton Redis
and metrics is checked, without inventing concurrent Redis replicas. Agent requests
are reserved on each eligible node. The existing 800m operational/probe budget remains,
with an additional **100m CPU / 128Mi per-node headroom**. These are feasibility budgets,
not live reservations or guarantees against future system growth. Pending Pods still
block readiness; missing pool labels or local shortages cannot be covered by spare
CPU on an ineligible node. Runtime checks require the selected actual application
node and agent coverage on every eligible node.

Read-only sizing and projected overlap results are in
[scheduling-validation.json](scheduling-validation.json). Existing capacity fits the
measured bounds without resize. The measured CPU envelopes below include all simultaneous application overlap,
singleton Redis/metrics and a 300m agent on each node. Values are projected free
request CPU before the unchanged 800m operational budget and new 100m/node reserve:

| System placement bound | System CPU small / big | Free CPU small / big |
| --- | --- | --- |
| Observed system placement | 846m / 424m | 784m / 626m |
| All movable system Pods on big node | 409m / 861m | 1221m / 189m |
| All movable system Pods on small node | 861m / 409m | 769m / 641m |

Across both nodes: 5850m allocatable minus 1270m system, 2570m application overlap,
600m agents and 1000m headroom/operational budgets leaves 410m. Memory and Pod slots
also passed in the saved-readback projections; this is not a load/performance test.

A fresh real preflight remains mandatory. The single
application node is not HA: loss or delayed startup of that pool leaves applications
Pending; no spillover to the small node is intended. Redis remains ephemeral and its
existing Recreate policy is unchanged.

### First adoption from an already blocked placement

Merging this code neither moves existing Pods nor resolves a pending agent. Do not
waive the pending-Pod gate or substitute an offline projection for live evidence.
Before the endpoint release, separately authorize a bounded placement recovery with
fresh UID/template, PDB, capacity and collateral-health checks, explicit time limits
and recovery ownership. Preserve Redis and system Pods. In the observed baseline,
three 100m stateless application moves would leave 114m after the 300m agent; two leave
only 14m and fail the local headroom gate. This is a calculation, not authorization
to evict, cordon or modify live workloads.

After recovery, require both agents and the whole Shop Ready, then create the reviewed
protected endpoint release with original producing references and a fresh full
preflight. Apply these persistent templates only through the separately authorized
Cloud Deploy rollout after merge. Repeat a real stop/resume acceptance later; local
feasibility does not prove a live scheduling cycle.

## Bounded complete-release execution

The complete producer requests use a 1200-second timeout per non-catalog application;
the separate complete-set signing request uses 900 seconds. Independent verification
requires those exact reviewed request values. Matching builds with a different timeout
fail closed, including terminal builds; an uncertain or failed operation does not authorize
resubmission. These executable changes require merge before any corresponding live run.

The active policy records the independently verified Collector supporting-image occurrence.
Its separate build `6bc46145-3530-4d38-89b7-76ab62263689` completed successfully and stock
inspection verified the exact mirror content and occurrence signature. Additional build-ID
Cloud Logging queries returned no entries; signer trusted-output logs are not claimed.
The accepted catalog retains its original producing configuration, candidate generation and
signature. This acceptance is not a complete application release or deployment decision.
See [bounded execution validation](../../cloudbuild/online-shop/complete-execution-validation.json).

After merge, repeat reviewed-main, active binding, catalog and Collector verification,
then verify the pinned Redis upstream/canonical/destination chain. Only then proceed with
missing component builds, a fully verified eleven-member candidate, create-only publication,
generation/hash readback and a generation-specific temporary hold before separate signing.
All eleven occurrence/signature readbacks remain mandatory. No complete candidate, build ID,
generation or digest may be inferred from the accepted catalog or supporting image.

## Membership and trust

[complete-shop-v1](../../cloudbuild/online-shop/complete-v1.json) has exactly ten application members, sorted by ID: adservice, cartservice, checkoutservice, currencyservice, emailservice, frontend, paymentservice, productcatalogservice, recommendationservice and shippingservice; plus the required `redis-cart` dependency. Collector is a separately trusted supporting image. Loadgenerator is excluded; any future load Job needs its own bounded, reviewed and trusted image. Assistant and packaging backends are disabled.

[Candidate wire version 2](../../cloudbuild/online-shop/complete-candidate-v1.schema.json) gives each application its own immutable AML source, SDP build configuration, single-component input-plan hash, build ID/producer, registry manifest/config digest and linux/amd64 platform. The profile binds AML build, runtime, telemetry and Redis contracts by hash. Identity is the canonical JSON SHA-256 excluding only `release_set_id`; exact integer version, closed reconstructed records, order and membership are checked before evidence calls. Schema validation alone is insufficient (JSON Schema considers integral floats integers); the Python guard rejects float and boolean versions explicitly.

The [complete release CLI](../../cloudbuild/online-shop/complete.py) runs the pinned AML planner and materializes only enumerated immutable Git inputs, checking bytes, file modes, context boundaries and Docker arguments. Nine separate bounded builds use the existing producer only after catalog acceptance. `productcatalogservice` cannot be rebuilt through this path: it must reuse the exact separately accepted catalog at the active AML revision. Historical catalog IDs in prior evidence are not operational defaults for the new source.

Independent verification reconstructs every component, compares authoritative successful Build API source/provenance/steps/options/results against the reviewed request, then reads actual registry manifest/config bytes, digests, platform and revision label. A coherent caller-supplied digest with a newly computed identity does not bypass these checks. All eleven members must verify before the separate attestation identity can sign anything. The signer repeats verification and checks occurrence/signature readback for every exact artifact. Existing valid occurrences are reused; partial outcomes never produce `trusted`. Paginated build/occurrence recovery prevents blind resubmission after an uncertain response. Executing trust files must match an immutable canonical-main configuration; unmerged fixes cannot execute under the signer.

## Redis dependency

[redis-policy-v2.json](../../cloudbuild/online-shop/redis-policy-v2.json) selects official `docker.io/library/redis:7.4.12-alpine3.21`, exact index/platform/config and source/provenance references. Read-only inspection verified all seven layers and the source association. The trust basis is Docker Official Images plus digest-pinned `library/redis` publication; index-bound BuildKit provenance is unsigned and no verified publisher signature is claimed.

The canonical Docker Hub and approved Artifact Registry copies preserve the selected platform digest. The upstream, both mirrors, merged immutable AML dependency contract and existing complete-set occurrence/signature were independently reverified before deployment. See [Redis adoption](../../cloudbuild/online-shop/redis-adoption.md) for exact references and verification rules. No new mirror, signing or admission exception was needed in this deployment attempt; existing images are retained.

Redis remains an ephemeral single instance with `Recreate`, UID/GID 1000, read-only root, bounded emptyDir, 15-second termination grace and disabled snapshot/AOF persistence. These are AML semantics, not durable storage or an HA claim. Runtime acceptance checks singleton behavior. Synthetic cart cleanup deletes only the exact test session key after checkout; it never flushes Redis.

## Rendering, admission and runtime

[complete.py](complete.py) prepares all eleven workloads, their Services and dedicated application service accounts together with Collector support: 39 exact resources. [Frozen runtime contracts](complete-runtime-v1.json) preserve AML ports, addresses, probes, resources and security settings. Email Service 5000 maps to listener 8080; cart uses Redis 6379; all application images are digest-pinned. Services stay ClusterIP, service-account token automount is false, seccomp is RuntimeDefault, containers drop capabilities and use read-only roots. Writable application `/tmp` is bounded to 64Mi; application termination grace is 30 seconds for SDK flushing, Java startup has a longer startup probe. No public ingress, new secrets or telemetry infrastructure is introduced.

[complete-skaffold.yaml](complete-skaffold.yaml) renders raw manifests using the existing dev-only `catalog-dev` pipeline and target `dev`; it has no build hooks or image overrides. Prepared inventory differs explicitly from Cloud Deploy rendered inventory: only documented automatic labels, on supported resource kinds and Pod templates, are added. Expected values come from independently reviewed project/location/pipeline/release/target resources, never the labels under test. Unknown metadata, wrong labels, image/config/container/annotation/bypass substitutions and extra/missing objects fail exact comparison.

Preflight requires fresh bound readbacks (at most five minutes), complete artifact/signature proof, exact required admission policy, per-node overlap capacity, WIF/metadata readiness, no conflicting rollout, complete stdout exclusion/sink review and preserved sample baseline. Source archive, rendered and resolved Skaffold artifacts must have actual byte hashes, generation-pinned approved-bucket URIs and at least 75 minutes of protection remaining. Source SHA and canonical rendered inventory commitment must already exist in immutable release annotations. Snapshot assertions alone do not approve Redis; CLI preflight independently verifies the candidate first. Rendering tests are offline fixtures, not a Cloud Deploy render acceptance claim.

## Telemetry ownership

Currency/payment metrics pipelines add a narrow [OTTL transform](https://github.com/open-telemetry/opentelemetry-collector-contrib/blob/v0.164.0/processor/transformprocessor/README.md) after source attribution filtering. Only monotonic sums named `online_shop.transport.requests`, `online_shop.transport.errors` and `online_shop.business.operations` are normalized to INT64 when the DOUBLE value is nonnegative, integral and representable. Existing INT64 values (including zero and large integers), fractional/out-of-range values, attributes, exemplars, flags, timestamps and aggregation temporality are preserved. Duration histograms and gauges are unchanged; no metric descriptor deletion is required. Native Collector 0.164.0 OTLP round-trip tests cover both delta and cumulative sums, error/zero counters and controls outside the two component pipelines.

The signals validator uses `request.completed` for the seven corresponding components and exact `operation.completed` RPC completions for cart/email/recommendation. These require `category=application`, the component's pinned RPC operation, and native trace/span association. Python completions must refer to their own matching RPC_SERVER span. Cart logs while its exact `cart.<method>` interceptor child is active, so that child must have a matching same-component RPC_SERVER parent. Dependency calls, arbitrary internal/business operations, wrong span kind/operation and missing component completion cannot satisfy acceptance. All ten services and the existing source/version/environment/release/digest, metric and no-duplicate checks remain required.

The accepted Collector image and `catalog-telemetry` GSA/`catalog-collector` KSA binding are retained. A DaemonSet on each eligible node reads only the eleven named dev container stdout paths; the existing catalog exclusion remains. The Terraform proposal adds a narrowly scoped stdout exclusion for the other nine applications and Redis. Other namespaces, samples and stderr remain with managed logging. Review all sinks before rollout; do not run overlapping legacy and full collectors.

Ten separate OTLP pipelines filter on the SDK's exact service name, source version and environment **before** adding component digest/release-set attribution. File-log pipelines filter by component path and JSON service/version, parse trace IDs into native Cloud Logging linkage, and attach the corresponding resource identity. Cloud/Kubernetes context is preserved. No pipeline stamps all services as catalog; no OTLP logs receiver duplicates stdout ingestion. Existing exporter log name `online-shop/catalog` remains for compatibility, distinguished by resource labels.

Redis has native operational logs and INFO metrics, not invented server spans or correlated application completion logs. A separate **singleton Recreate** `shop-redis-metrics` Collector Deployment scrapes INFO once, using the same trusted image/KSA. DaemonSet agents do not scrape Redis, so adding a node cannot duplicate its series. No MONITOR, SLOWLOG, keys, payloads or credentials are collected. Application cache client spans retain their application attribution. Agent requests are 300m/512Mi per node; metrics singleton requests are 100m/192Mi. Native validation passed for both configurations. Rotation, restart loss, throughput, exporter behavior and real cross-language telemetry still need live acceptance; emptyDir cursors/queues are not durable storage.

## Capacity and applied infrastructure

The separately reviewed [complete-shop.tf](../../terraform/foundation/complete-shop.tf) saved plan was applied before deployment: 2 creates, 0 updates/deletes/replacements. It added `shop-dev-capacity` (one e2-standard-4, 50Gi pd-standard, existing node identity, GKE_METADATA, auto repair/upgrade) and the scoped non-catalog/Redis stdout exclusion. The existing default pool and IAM bindings were preserved. Total VM capacity is six vCPUs across two nodes, with recurring VM/disk cost; this is dev capacity, not application HA.

Fresh observed allocatable CPU was 1930m on default-pool and 3920m on shop-dev-capacity. Per-node bin packing included all unrelated workloads and managed agents, two old/new replicas per application, singleton Redis/metrics Collector, a 300m/512Mi full Collector on each node, sample allowances, a negative-test slot and headroom. It passed before rollout and after cleanup, with 329m residual CPU on default-pool and 21m on shop-dev-capacity. The narrow CPU margin is not a performance guarantee. Both nodes were Ready without pressure; metadata-server and managed agents were healthy.

The existing catalog exclusion and new scoped exclusion matched reviewed configuration. Collector agents cover both nodes; only the eleven named dev stdout paths are collected. Original managed stdout queries returned zero entries during the bounded journey window, and project sink review found only the expected default/required sinks. This is a window-bound observation, not a long-running no-loss/no-duplication claim.

## Existing workloads after a manual node resume

Inspect the existing release, controllers and Pods before considering another rollout.
Redis uses emptyDir and starts empty after node removal. Node readiness alone is not
application acceptance. Follow the [baseline recovery gates](../../docs/platform-baseline-recovery.md).

The runtime validator permits only the observed GKE diagnostic pair
`cloud.google.com/cluster_autoscaler_unhelpable_since` and
`cloud.google.com/cluster_autoscaler_unhelpable_until` on live Pods, with a valid
UTC `YYYY-MM-DDTHH:MM:SS+0000` timestamp and the exact sentinel `Inf`. Both fields
must have a single `cluster-autoscaler` Update owner in v1 managedFields. Ownership
metadata corroborates the readback; it does not authenticate a caller or define
release identity. Collect live Pod managed fields explicitly (for example,
`kubectl --context=<reviewed-context> -n dev get pods -o json --show-managed-fields=true`).
Missing ownership, partial pairs, other values and unknown annotations fail closed. Every release annotation remains exact. Source templates
and prepared/server-rendered inventory retain their exact comparisons; this is
not a metadata-stripping rule for manifests.

A validator-only fix requires merge before live acceptance. Retain the candidate's
producing SHA and actual deployment SHA; supply the actual merged validator SHA
via `--validator-revision`. The reviewed-main and deployed/shared-trust-file gates
still run. This change requires no artifact rebuild, re-signing or workload rollout.
See [resume validation](resume-validation.json) for current observations and pending live gates.

## Reusing an existing trusted candidate

Producing and deployment revisions have separate meanings. `--configuration-revision` on the acceptance CLI is the candidate's immutable producing SHA; `--deployment-revision` is the newly merged configuration containing the executing deployment/acceptance code. Pass both to runtime, signals, journey and capacity. Prepare/preflight take the candidate and explicit deployment revision. For the historical recorded candidate, producing SHA remains `00e925e724808ac80f1313fb85da1c6b3ec19f3f`; use merged `0c12993dccb802b47270ca2730a4e0c2005a98a6` as the deployment revision for the recorded repeat. Legacy same-revision acceptance calls retain their default; omitting the new deployment SHA after a deployment-code change still fails review.

Every executing trust file must match the reviewed canonical-main deployment revision. The producing SHA must also be a canonical-main ancestor, and all shared trust files must exactly match that producing revision. Only `deploy/online-shop/complete.py` and `complete-acceptance.py` may differ there; they are still checked against the deployment revision. Shared verification/build/signing code, profiles, Redis/Collector policy and frozen runtime/Skaffold contracts remain pinned to both revisions. Candidate identity and component source/build/digest/occurrence verification continue to use the original producing SHA. There is no unmerged-code bypass and no need to rebuild, republish, upload or re-sign this candidate for the merged deployment-only fixes. Incompatible shared trust changes fail closed.

## Reviewed-main execution and acceptance procedure

The commands below preserve the historical controlled repeat procedure; for the retained release use the compatibility entry point above. The recorded run reused the existing trusted candidate; steps 2 through 4 require separate authorization only when producing a new release. Resolve the remaining time-window blocker through review before another live acceptance attempt. Use immutable merged configuration, private output paths and checked exit status; never treat failure output as a candidate. Preserve the original catalog identity.

1. Reverify the merged dependency chain and existing trusted artifacts. Infrastructure changes require their own reviewed saved plan and apply authorization; the recorded capacity/exclusion plan is already applied. Reconfirm explicit project and number from the reviewed binding, us-central1, registry `<APPROVED_REGISTRY>`, existing execution accounts/permissions, required attestor/note and enabled KMS version. Do not add impersonation or broaden IAM. Fresh-read baseline samples, nodes, GKE operations, capacity and logging ownership.
2. Run `python cloudbuild/online-shop/complete.py plan --configuration-revision <merged-sha>`; review all ten plans. For each of the nine non-catalog applications generate `request --component <id> --configuration-revision <merged-sha>`, inspect immutable source, context/arguments, producer, timeout and exact output repository. `submit` first checks matching builds; record its returned operation/build and poll the existing build to a terminal state. Never blindly retry uncertain/failed submissions. Do not build catalog. Keep a private JSON map of exactly the nine component IDs to successful build UUIDs.
3. Run `candidate --configuration-revision <merged-sha> --build-ids <private-map.json>` and write valid UTF-8 JSON only on exit 0. Run `verify --configuration-revision <merged-sha> --candidate <private-candidate.json>`. All source/configuration/build/plan/manifest/config/platform relationships must pass. Unmerged dependency contracts or missing/unverified canonical/approved-registry copies prevent this success.
4. Only after complete verification, upload the exact candidate bytes to the existing attestation bucket using create-only generation precondition. Record transport SHA-256 and actual generation; apply and read back the generation-specific temporary hold described in the [candidate protection procedure](../../cloudbuild/online-shop/README.md#protect-candidate-evidence-before-signing), then generate `signing-request --configuration-revision <merged-sha> --candidate-object gs://<CANDIDATE_BUCKET>/complete-shop-v1/<reviewed-run>/candidate.json#<generation> --candidate-sha256 sha256:<exact-bytes>`. Inspect the immutable source and separate attestation account/verification step. `submit-signing` reuses matching builds. Poll once to terminal, then run independent `inspect --configuration-revision <merged-sha> --candidate <private-candidate.json>`. Require all eleven exact artifact occurrences and valid signatures; a successful build alone is insufficient. Recover existing builds/occurrences read-only before another mutation.
5. Choose a unique full release resource under `projects/<PROJECT_ID>/locations/us-central1/deliveryPipelines/catalog-dev/releases/`. Run `python deploy/online-shop/complete.py prepare --candidate <private-candidate.json> --deployment-revision <merged-sha> --clouddeploy-release <full-resource> --output-dir <new-private-bundle>`. Record source archive byte SHA before staging with create-only precondition; retain its generation. Supply source SHA, `rendered_inventory_sha256` from preparation, release-set and configuration annotations **at release creation**. Follow the established [artifact protection and source staging procedure](README.md), with the complete bundle instead of the catalog bundle. Release creation must include `--gcs-source-staging-dir=gs://<CLOUDDEPLOY_BUCKET>/source --disable-initial-rollout`, never an automatic rollout. Do not alter immutable annotations after render.
6. Read real source/rendered/resolved-Skaffold objects, generations, hashes and retention. Build a fresh private preflight snapshot with request, release/admission/target/caller/review sections, independent Cloud Deploy context, exact rendered documents, immutable annotations and protected artifacts. Required fields are explicit in `complete.py:evaluate`; use actual API readbacks/evidence refs, never fixture booleans. Run `preflight --candidate ... --deployment-revision ... --clouddeploy-release ... --snapshot <private-snapshot.json> --armor-mode preview`. Only READY plus separate live authorization permits one dev rollout of **all eleven** workloads and supporting Collector configuration.
7. After rollout, collect real Pods, Deployments and DaemonSets and run `python deploy/online-shop/complete-acceptance.py runtime --candidate ... --configuration-revision <producing-sha> --deployment-revision <deployment-sha> --snapshot <private-runtime.json>`. Require all ten apps, Redis and both Collector roles Ready with exact running digests/metadata, no extra members, singleton Redis/metrics and agent coverage on every application node. Inspect Deployment availability, restarts, node pressure and samples separately.
8. Port-forward only frontend Service to `127.0.0.1:8080`. Run `journey --candidate ... --configuration-revision <producing-sha> --deployment-revision <deployment-sha> --frontend http://127.0.0.1:8080 --output-dir <new-private-journey>`. It uses an isolated `issue100-<random>` session and synthetic checkout data, samples one trace context across bounded HTTP requests, and checks browse, product details, EUR selection, two cart additions, quantity, checkout/order UUID/tracking confirmation and empty post-checkout cart. HTTP redirects stay on the same loopback origin; all requests, redirects and final cart clear share a hard ceiling of 20. No live payment/email system is involved in AML dummy services. Keep HTML, synthetic session and response bodies private.
9. Query actual Trace, Monitoring and Cloud Logging readbacks in the returned UTC window/trace ID. `signals --candidate ... --configuration-revision <producing-sha> --deployment-revision <deployment-sha> --since <UTC-Z> --snapshot <private-signals.json>` requires all ten source-versioned components in a distributed trace, cross-component parent edges, nonzero per-component server request metrics, native trace/span-linked completion logs and release/digest/environment attribution, plus native Redis metrics. Query original stdout streams and all applicable sinks to prove no duplicate ingestion; record actual evidence, not a hardcoded zero. If evidence is incomplete, record failure and diagnose without changing SDKs, inventing spans or adding traffic beyond the separately authorized bound.
10. Frontend ClearCart writes an empty protobuf, not DEL. Verify the scoped target using the explicit GKE context `gke_<PROJECT_ID>_us-central1-a_secure-delivery-platform`, namespace `dev`, Service `redis-cart` and port 6379; do not rely on the current kubectl context or an unidentified existing listener. Establish that scoped port-forward bound only to `127.0.0.1:16379`. Run `cleanup --session-record <private-journey-dir>/session.private.json --session <exact-private-issue100-session> --redis 127.0.0.1:16379 --redis-target projects/<PROJECT_ID>/locations/us-central1-a/clusters/secure-delivery-platform/namespaces/dev/services/redis-cart`. Cleanup validates the local journey record, exact matching session and fixed dev Redis target/endpoint before connecting. Only `DEL <that-one-key>` and `EXISTS <that-one-key>` are sent; EXISTS must return zero, including an already-absent key. Remove local port forwards and verify other Redis data/workloads remain intact.
11. Repeat the established [bounded negative admission procedure](README.md) only under separate live authorization: independently verify an available, untrusted distinct digest and fully paginate required-note occurrences. Submit one temporary dev Pod derived from the **catalog** template with only name/image changed. Capture explicit Binary Authorization missing-attestation denial. If unexpectedly admitted, delete only that Pod by UID; confirm absence and healthy full shop, Collector, Redis and all three samples. Never repurpose a trusted digest under a different URI as the negative fixture.
12. Publish only sanitized references/results in focused evidence: configuration/AML/profile and per-component source/build/artifact identities, candidate generation/hash, signer build/status, every occurrence/signature, release/rollout/protected artifact references, runtime digests, journey/telemetry/admission outcomes, exact cleanup and sample health. Keep #100 open pending review. None of these live acceptance stages is marked completed by the offline tests.

Cleanup is a separate recovery operation: it dispatches before remote-main review, candidate reads, AML fetch/planning, cloud credentials and release/admission verification. A verification outage after journey therefore cannot block the exact-key DEL. Runtime, signals and journey retain their full independent guard, and cleanup cannot approve or bypass the Redis source/mirror/admission chain. Journey writes its private ownership/scope record **before the first HTTP request** and retains it on failure; cleanup accepts failed/incomplete journeys as well as completed ones. Preserve this local record and the independently checked port-forward scope. The record binds the approved target; it does not discover or authenticate an arbitrary process listening on localhost. Missing or mismatched records, another issue100 session, another project/namespace/Service or another endpoint fail before any Redis connection. No candidate, configuration revision, token, renewed attestation proof or provenance override is needed for cleanup.

## Dev acceptance on 2026-11-02

Release `shop-100-00e925e-20261102-0e0721a5` and rollout `dev-full-001` in `catalog-dev` both succeeded. Release-set identity is `sha256:d3ddfc09ec0f0195d38fadfba8a2c31ce290b41bf4211ac4631a5b20039d3891`. Release creation disabled initial rollout and used the explicit approved staging directory; all 39 actual rendered objects, generated labels and immutable inventory commitment matched. Actual source, manifest and resolved Skaffold hashes/generations/retention passed fresh preflight (READY). Sanitized validation retains exact references.

Runtime acceptance passed for ten applications, Redis, two Collector agents and one Redis metrics Collector, with exact running digests/metadata. The isolated shopping journey passed browse, details, EUR selection, cart addition/quantity, checkout/order confirmation and empty post-checkout cart in 14 HTTP requests (limit 20). Exact-key DEL/EXISTS cleanup passed. Both owned forwards, including their Windows shim children, were stopped and ports 8080/16379 verified closed. On Windows, verify listener ownership and child termination rather than assuming launcher exit closes a forward.

The historical, unchanged-code telemetry attempt returned a 326-span trace spanning all ten services with 13 cross-service edges, 444 native trace-linked log entries across all ten components, request metrics from eight application components and native Redis metrics. Original managed stdout duplicate entries were zero. **The unchanged signals CLI returned exit 3; telemetry acceptance did not pass.** Currency/payment DOUBLE request/business counters conflict with shared INT64 descriptors, causing permanent export failures. Cart/email/recommendation emit `operation.completed`; the validator used in that attempt required `request.completed`, which only seven components supplied. The merged fixes were deployed in the repeat below; this historical failure has not been replaced by successful signals acceptance. No checks were bypassed or patched live.

The historical linux/amd64 fixture `online-shop-productcatalogservice@sha256:f2519a4464d4fb6a2667bbdc26ef1fc83c084d658c295ea5c536876707d1f58f` was reverified against build `faa7c48b-58dd-4d33-9e92-e9cab810f3ca`. A complete required-note occurrence scan (14 occurrences, no URI filter) found no matching attestation. One Pod copied from the current catalog template, changing only name/image, received explicit Binary Authorization HTTP 400 missing-attestation denial. No temporary Pod was created; final GET returned 404. Catalog, Collector and sample-service remained healthy; sample-service dev/stage/prod retained UIDs/templates and returned HTTP 200. No additional traffic, application build/signing, IAM or infrastructure mutation was used to address telemetry failures. Keep #100 open for review.

## Local validation

Run `python -m unittest discover -s scripts/tests` with `SDP_AML_REPOSITORY` pointing at the read-only AML checkout and `SDP_COLLECTOR_EXECUTABLE` pointing at the exact accepted Collector binary. Tests cover membership/order/version/identity, independently mismatched build/digest/source, catalog reuse, official Redis source/content and pending mirror chain, signing transport/recovery/partial results, full rendering/generated labels/security, per-component telemetry, no duplicate Redis scraper, capacity overlap, guard-before-evidence, bounded local HTTP journey and exact synthetic cleanup. Verified-chain API fixtures patch the chain **only inside offline tests**; there is no runtime bypass and they are not publication/admission evidence. Separate tests validate actual downloaded upstream/source bytes and negative source/content/mirror cases. The real AML planner/materializer and native Collector configuration validator are also exercised. Terraform fmt-check, validate, full plan and diff/link checks are recorded separately in validation.

The initial implementation-review Skaffold timeout is historical. Isolated local and Cloud Deploy server render passed for configuration `00e925e724808ac80f1313fb85da1c6b3ec19f3f`; the merged deployment repeat below also passed local render, actual server render and fresh preflight. Current native Collector and offline regression results are recorded separately; application source/images are unchanged.

## Telemetry fix review

Focused regressions cover prepare/preflight and all non-cleanup acceptance entry points with different producing/deployment SHAs, shared-trust mismatches and unreviewed revisions, plus dependency/internal completion negatives and retained native correlation. The official Windows Collector 0.164.0 binary was checked against its published release archive SHA-256. Local OTLP/HTTP input and native file-export output compare 192 sum datapoints, six gauges and six duration histograms; 24 eligible DOUBLE counter points become INT64 with all other data preserved. Historical native-linked log replay recognizes valid completions for all ten components and ignores dependency/internal events. These are local tests and historical replay, not fresh Cloud Monitoring acceptance.

The merged repeat below reused the same trusted candidate/images without descriptor deletion. Historical local regressions do not replace the failed live signals result. Any execution-code change requires review before another live attempt.


## Dev telemetry acceptance repeat (2026-11-03)

Deployment SHA `0c12993dccb802b47270ca2730a4e0c2005a98a6` and producing SHA `00e925e724808ac80f1313fb85da1c6b3ec19f3f` were reviewed separately. Existing release set `sha256:d3ddfc09ec0f0195d38fadfba8a2c31ce290b41bf4211ac4631a5b20039d3891`, candidate generation/transport hash, eleven artifact occurrences/signatures and supporting Collector proof were reverified. No application build, mirror upload or signing was performed.

Protected Cloud Deploy release `shop-100-0c12993-20261103-6c84e807` was created with initial rollout disabled and immutable source/inventory commitments. Local and server render passed for all 39 resources, including exact generated labels and corrected Collector configuration. Actual source/rendered/resolved artifacts had verified hashes/generations and retention through 2026-11-04. Fresh preflight returned READY; the single `dev-full-001` rollout SUCCEEDED. Initial and final runtime acceptance passed for all eleven members, two Collector agents and the Redis-metrics singleton. Redis and its metrics singleton briefly had no Ready replica during Recreate, then recovered.

One bounded journey passed with 14 HTTP requests through checkout/order confirmation. Real readbacks contain 326 spans across all ten services with 13 cross-service edges, 443 native trace-linked logs with valid component-specific completion events for every service, request metrics for all ten applications, and 13 native Redis metric types. Currency/payment request and business counters were read back as INT64; the error-counter descriptor remains INT64, but this successful journey generated no currency/payment error-counter datapoints. Three new Collector Pod logs contain zero former INT64/DOUBLE conflicts and zero export failures during the observed journey window. Two startup export failures before traffic reported write ordering and Duplicate TimeSeries (50 dropped items); these remain a limitation. Managed stdout duplicates, duplicate insert IDs and identical native event payloads were zero in the bounded observation; sink review found only expected sinks. This is not a loss-free or sustained no-duplication claim.

**Signals acceptance failed (CLI exit 3).** The exact guarded function raised `trace_outside_traffic_window`: eleven spans begin before operator-local `journey.since`, with minimum offset -0.872361 seconds. A cross-clock offset is suspected; its cause has not been independently established. Component/source/release/digest and native completion correlation readbacks do not override this fail-closed result. No window adjustment, trace filtering, second journey, second rollout or execution-code patch was used. Review the time-window blocker before another attempt.

Exact owned session DEL/EXISTS cleanup passed; other Redis keys were untouched. Both owned port-forwards stopped and loopback ports closed. Sample-service dev/stage/prod remained Ready/Available with HTTP 200 and preserved UIDs/templates; both nodes were Ready without pressure. Final overlap capacity still passed with 350m CPU after reservations. The successful historical negative admission test was not repeated. Raw readbacks and diagnostics remain private; sanitized results are in `dev_acceptance_20261103`, separate from unchanged `dev_acceptance_20261102`. Keep #100 open for review.


## Bounded trace clock allowance

The merged validator uses a fixed, non-configurable two-second allowance for span start timestamps only, with a future-time upper bound. The recorded journey starts on Windows immediately before its first HTTP request. UTC parsing preserves timezone; nanoseconds truncated to microseconds cannot explain the observed 0.872361-second lead. Three read-only Google API Date measurements had RTT 0.282-0.372 seconds and quantization-aware offset intervals [-1.302, 0.071], [-1.583, -0.302], [-1.871, -0.583] seconds (server minus Windows). HTTP Date has one-second precision and may be cached; these are indicative bounds, not a precise node-clock synchronization claim. Node CPU stats timestamps were 2.2-8.0 seconds behind the surrounding Windows observations, including unknown cache age. Direct instantaneous node UTC offset was not established; no exec or diagnostic workload was created.

Two seconds is a conservative fixed acceptance budget covering the observed sub-second span lead and indicative API bounds, not an inferred exact node offset. Larger deviations fail and require investigation. Logs and metric windows are unchanged. Signals snapshots must now include `journey`, copied verbatim from the private `session.private.json`: exact integer version, completed owned issue100 session, kind, trace ID and exact since must match. Independent release guard, component versions/digests, release attribution and native correlation remain mandatory. Merely widening since or supplying another trace cannot satisfy the binding.

The original immutable journey record and preserved evidence can be re-evaluated with the merged validator, adding only that original journey record to the snapshot. No new deployment or traffic is needed to assess the recorded bounded journey; this does not prove current runtime health or sustained telemetry. If preserved evidence fails another check, retain failure and review before authorizing any new journey. Historical CLI exit 3 remains unchanged; no post-fix live success is claimed here.


## Preserved journey signals recheck (2026-11-03)

The normal merged signals CLI returned **exit 0 / signals=passed** using validator `55e6706edffc1b05bfb2104be20232ceb4f1ff18`. Its independent guard reverified source/build/content/digest relationships, all eleven member occurrences/signatures and separate supporting Collector proof. The CLI deployment-revision argument selects reviewed executing validator code; actual runtime deployment remains `0c12993dccb802b47270ca2730a4e0c2005a98a6`. The original producing SHA, trusted candidate and images are unchanged.

The original snapshot, candidate and `journey/session.private.json` match the historical private hash manifest. A separate snapshot adds only that exact journey record. Trace, timestamps, since, logs and metrics were not modified, filtered or refetched. The original trace and since are bound to the completed owned session. All ten application components passed trace/release/source/digest attribution and native component completion correlation, with 13 cross-service edges, application metrics, native Redis metrics and the recorded no-duplicate ingestion checks.

Together with the retained full release/runtime, 14-request checkout journey, negative admission, cleanup and sample-service evidence, this supplies the recorded-run acceptance criteria for review in #100. No new runtime/health/capacity or admission measurements were made. Both historical failed CLI outcomes remain unchanged in their original records; the success is stored separately in `recorded_signals_recheck_20261103`.

Remaining limits include two historical startup export failures and 50 dropped items before the journey, no live error-counter datapoints from the successful journey, bounded two-second skew policy with no exact instantaneous node offset proof, narrow historical capacity, ephemeral Redis/Collector storage, and no sustained/load/HA/recovery validation. Private raw evidence stays local. Keep #100 open until review.


## Protected endpoint proposal (#106)

The reviewed full-workload baseline above remains historical. The proposed [protected HTTPS endpoint](endpoint-README.md) adds six exact dev resources (45 total) and endpoint-specific preflight readbacks, retaining accepted application/Collector images and source/build/signature guards. Terraform/DNS/rollout and live endpoint acceptance require separately reviewed plans and authorization. See [endpoint validation](endpoint-validation.json).


Endpoint-on preflight requires an explicit reviewed `--armor-mode preview|enforcement`.
Use the approved Terraform input, not log-based auto-detection. Enforcement snapshots use
`armor_enforcement_policy_ready` instead of `armor_preview_policy_ready`, with matching raw
rules; supplying both is rejected. See [bounded Armor acceptance](armor-acceptance.md).
New deployment executables still require merged revision/trust-file review and a matching
protected release for future deployment; do not relabel an existing release to bypass that gate.

# Native Cloud Deploy rollback acceptance

Recorded on **9 December 2026** for [Issue #162](https://github.com/DimitryZH/secure-delivery-platform/issues/162).
The unified `complete-shop` pipeline completed a real failed Stage deployment followed by a
successful native rollback to the eligible trusted release `trail-supply-157-47e32630`.
This demonstrates release recovery in an engineering lab. It does not establish production
readiness, continuous availability, or complete satisfaction of every original issue criterion.

## Demonstrated recovery

| Attempt | Release | Authoritative outcome |
| --- | --- | --- |
| `stage-162-fail-002` | `trail-supply-162-stage-readiness-failure` | `FAILED`, deploy job `EXECUTION_FAILED` |
| `stage-162-rollback-002` | `trail-supply-157-47e32630` | `CANCELLED` before approval or deployment; excluded from recovery proof |
| `stage-162-rollback-003` | `trail-supply-157-47e32630` | `SUCCEEDED`, including stable phase and deploy job |

The successful rollout's native `rollbackOfRollout` references `stage-162-fail-002`.
The failed rollout's `rolledBackByRollouts` contains `stage-162-rollback-003`. These API
fields, the new successful deploy job, and restored runtime form the recovery proof;
the historical success of `stage-001` alone is not proof of this recovery.

| Event | Native timestamp, UTC on 2026-12-09 |
| --- | --- |
| Fault rollout approved manually | `17:05:53.470526Z` |
| Fault deploy started | `17:05:54.345304335Z` |
| Fault deploy completed FAILED | `17:09:26.088810Z` |
| Valid rollback003 created | `17:14:03.356724499Z` |
| Rollback003 approved under explicit operator authorization | `17:14:05.182860Z` |
| Rollback deploy started | `17:14:06.022439719Z` |
| Rollback deploy completed SUCCEEDED | `17:14:54.513373Z` |

Toronto time was UTC−05:00. Recovery deployment took **48.49 seconds**.
Failed-deploy completion to recovery completion took **328.42 seconds, approximately 5m28s**.
Neither interval is measured application downtime: the previous healthy frontend remained
Ready while the new frontend failed probes. Request-level outage duration was not measured.

## Scope and safeguards

Stage was the sole deployment target. Dev's eleven application Deployments were intentionally
suspended under separate operator authorization; its Collector DaemonSet and monitoring
Deployment remained. Prod was healthy and unchanged across the experiment. Pipeline status
for Dev records historical deployment success, not current Dev availability.

Before execution, actual placement passed the canonical forward guard's four Recreate
scenarios and all twelve conservative recovery placement sets, each checking four Recreate
scenarios. Checks charged existing/residual Pods, Collector overhead and operational reserves.
The three existing nodes were `e2-standard-4`; the separately authorized default-pool resize
had already completed. Aggregate free CPU was not substituted for scheduling feasibility.

The trusted candidate had a successful previous Stage rollout, a rendered, non-abandoned
release, matching target configuration, immutable image digests and retained protected artifacts.
Retained verification covered the original 37 protected objects and seven fault execution
objects, including generation, hash and hold checks. Eligibility evidence is distributed
across these checks and capacity results; there is no single retained deterministic `READY`
decision proving every element of the original eligibility contract.

The operator authorized the fault, personally approved its Stage rollout, and separately
authorized the remaining native rollback and approvals after failure. Rollback003's approval
was executed under that later authorization. Approval requirements were preserved.
No Pod restart or manual manifest replacement was substituted for Cloud Deploy rollback.

## Failure scope and execution deviations

The intended fault changed frontend readiness port `8080 → 65535` and progress deadline
`600 → 180` seconds. The actual immutable manifest also changed **startupProbe** to port
65535; liveness remained on 8080. A shallow copy in the renderer retained a shared nested
`httpGet` object between startup and readiness probes. The fault helper's deep copy retained
that alias, and its readiness-port mutation changed both probes. The validation helper used
the same construction and missed the extra mutation.

The new frontend failed startup with connection refusal, never became Ready, and restarted
with exit code 0. Kubernetes reported `ProgressDeadlineExceeded`; Cloud Deploy recorded an
actual terminal failure. This proves failed-update/native recovery behavior, **not an isolated
readiness-only failure test**. Independent probe-delta validation requires correction before
repeating that narrower test; no corrective source change is included here.

The first CLI-created recovery attempt, rollback002, lacked the required native relationship
to the failed rollout. It was cancelled before approval and deploy start. A native
`rollbackTarget` request with explicit `rolloutToRollBack`, first validated without execution,
created rollback003 with the verified relationship. Only rollback003 counts as recovery.
The December 8 cancelled `stage-162-fail-001` was never deployed and is not failure evidence.

## Recorded final acceptance

Stage and Prod each returned to **15/15 Ready**, with Collectors **3/3** in all three
environments. Exact trusted runtime identity, image digests and security configuration passed.
Both environments passed fresh browse, currency, cart, checkout and order confirmation;
exact synthetic Redis-key cleanup and closure of owned local forwards were verified.
Prod and suspended Dev identities, specs, configuration and container statuses matched the
immediate pre-fault snapshot. No Dev restoration occurred.

Binary Authorization remained enforced with the required attestor. Existing Cloud Armor
attachment remained active and its negative probe returned 403. The public Dev health endpoint
returned 503 because Dev frontend was suspended. Stage/Prod acceptance used their existing
internal routes; no separate public Stage HTTPS success is claimed. The complete post-recovery
Terraform control plan had zero resource and output actions; no pending Cloud Deploy execution
remained. Existing releases and security evidence were retained.

Journey/session records carry environment and trace IDs, and runtime metadata binds the
trusted release. However, a complete fresh post-rollback backend Logs/Metrics/Traces correlation
acceptance was **not demonstrated**. Collected Collector process logs from the experiment
contained no matching export-error lines; this is bounded observation, not proof of loss-free
delivery or a 30-minute clean window. Historical currencyservice/paymentservice OOM instability
remained unresolved and was explicitly accepted for this limited exercise.

## Issue #162 acceptance reconciliation

PASS means retained native/runtime evidence supports the criterion. Qualified means only
the stated portion passes or operator-approved scope differs. Outstanding means the full
original criterion is not demonstrated; this table does not close the issue or change its checkboxes.

| Original acceptance criterion | Assessment | Evidence and remaining boundary |
| --- | --- | --- |
| Failure scenario and eligible target reviewed before execution | Qualified | Reviewed Stage plan and trusted candidate; actual coupled startup/readiness fault deviated from the readiness-only design. |
| Live capacity and placement pass existing guards | PASS | Actual forward four scenarios and conservative recovery twelve sets passed before fault and recovery. |
| Genuine failed update observed in Cloud Deploy/Kubernetes | PASS | Fault002 and deploy job FAILED; new frontend NotReady and deployment deadline exceeded. |
| Failure detection supported by deployment/runtime evidence | PASS | Native job failure, refused startup probe and deployment conditions agree. |
| Rollback eligibility returns READY before mutation | Qualified | Candidate identity, trust/artifact retention, target, history and capacity checked; consolidated deterministic READY result not retained. |
| Required rollback authorization independently recorded | PASS | Explicit post-failure operator authorization retained separately from rollout/approval API evidence. |
| Native rollback completes successfully | PASS | Rollback003 and job SUCCEEDED with both native lineage fields. |
| Restored identity, digests, checkout, health and telemetry pass | Qualified | Runtime/checkout/security PASS; complete fresh backend telemetry attribution and public Dev HTTPS health not demonstrated. |
| Dev and Prod remain unaffected | Deviated | Prod continuity PASS; Dev intentionally suspended under separate authorization. Full original criterion is unmet. |
| Scoped synthetic data and temporary resources cleaned up | PASS | Exact owned Redis keys removed, forwards closed; unused rollback002 cancelled before execution. |
| Historical releases, signatures, evidence and security preserved | PASS with limitation | No rebuild/retag/signature or security-policy weakening; retained immutable artifact checks and enforced admission. Historical OOM risk remains. |
| Sanitized execution evidence and limitations documented | Qualified | This document and five selected images provide public evidence; troubleshooting and README stages are complete. Final issue acceptance remains separate. |

Deliverables covered here are native failure/recovery evidence, eligibility/authorization
summary and runtime/checkout acceptance. Operator recovery instructions remain in the
[Operator Runbook](operator-runbook.md); operational lessons are documented in
[Platform troubleshooting](troubleshooting.md), with the completed platform overview in the
[README](../README.md). Full telemetry acceptance and the original healthy-Dev
condition remain explicit gaps. Release publication and final issue acceptance require operator review.

## Selected Console evidence

These are five curated December 9 images, copied without changing their bytes; checksums
are in [SHA256SUMS](images/controlled-promotion/native-rollback/SHA256SUMS).
Private originals and independent native API evidence remain retained. Screenshots illustrate
specific states; API timestamps are authoritative, not image filesystem modification times.

### 1. Approval requested

![Stage approval screen](images/controlled-promotion/native-rollback/2026-12-09-01-stage-approval-request.png)

Operator-supplied approval-screen capture. It shows the request and historical trusted baseline;
the image alone does not prove approval was granted. Native `approveTime` supplies that proof.

### 2. Terminal failure and deploy job

![Failed Stage rollout and deploy job](images/controlled-promotion/native-rollback/2026-12-09-03-faulty-rollout-failed-details.png)

Fault002 is terminal FAILED; job logs identify startup-probe failure. Long UI log lines are
truncated; the retained native job/runtime records provide the detailed failure evidence.

### 3. Native rollback relationship

![Rollback003 in progress with failed rollout reference](images/controlled-promotion/native-rollback/2026-12-09-06-rollback003-lineage-in-progress.png)

The Console explicitly identifies fault002 as the rollout being rolled back.

### 4. Successful recovery

![Rollback003 successful](images/controlled-promotion/native-rollback/2026-12-09-07-rollback003-succeeded-details.png)

Rollback003 and its deploy phase are successful. The native job record independently confirms
the new deploy attempt succeeded; this is not a screenshot of historical Stage acceptance.

### 5. Final history

![Final rollout history](images/controlled-promotion/native-rollback/2026-12-09-08-final-rollout-history-overview.png)

History distinguishes fault002 FAILED, unused rollback002 CANCELLED and valid rollback003
SUCCEEDED. Aggregate deployment-frequency/failure-rate widgets are stale UI statistics and
are not evidence for this experiment. These captures describe recorded execution, not live
Dev health or current platform availability.

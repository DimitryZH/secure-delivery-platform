# Platform troubleshooting

Recorded engineering findings from building and operating Secure Delivery Platform.
Outcomes describe the retained tests, not current availability or permission to repeat
disruptive actions. **Resolved** applies to the demonstrated problem; **mitigated locally**
does not mean released; **open** means the required reliability evidence is incomplete.

## 1. Pending Pods despite aggregate cluster capacity

**Symptoms.** Pods remained Pending while another node had spare CPU and memory.
After a cold resume, three environment Collector agents could not fit on the default node.

**Investigation.** Scheduler events reported insufficient CPU on the eligible node and
node-affinity mismatch elsewhere. Reservations, system overhead and existing placement
left only 14m CPU on the default node; each missing Collector requested 300m. DaemonSet
agents were pinned to their respective nodes. Freeing Dev application reservations on
another node did not make CPU available on the default node.

**Resolution — verified for the recorded placement.** A reviewed full Terraform plan
changed only the managed default-pool machine type from `e2-standard-2` to `e2-standard-4`.
GKE replaced its node with surge capacity, preserving the cluster and other pools. Collector
coverage reached 3/3 in every environment; actual Stage forward capacity passed and all
12 conservative recovery placement sets passed. Dev applications were intentionally
suspended under separate authorization for the scoped rollback exercise.

**Lessons learned.** Diagnose requests and eligibility per node before using aggregate
headroom. Charge DaemonSets, system overhead, old and residual Pods, and operational reserves.
Quota must cover replacement surge as well as steady state. Re-run guards after actual
placement converges; a projected fit is not an observed scheduling result.

See [baseline recovery gates](platform-baseline-recovery.md),
[manual GKE lifecycle](gke-pause-resume.md) and the
[recorded rollback capacity acceptance](native-rollback-acceptance.md#scope-and-safeguards).

## 2. Recurring Node.js gRPC container OOM

**Symptoms.** Currencyservice and paymentservice repeatedly reached their 128Mi memory
limits across environments. Native termination was OOMKilled, exit 137. Recorded memory
grew by about 22MiB/hour, reaching the limit after roughly 4h49; restart reset usage.

**Investigation.** Kernel cgroup OOM evidence and container metrics supported exhaustion
of the container limit, not node-wide memory pressure. Minute samples did not identify
the allocation source or capture the instantaneous peak. Similar growth on different
nodes and at different business-traffic volumes did not support placement or traffic
spikes as the established cause. Both Node.js services used gRPC health checks.

**Current status — open; local mitigation reported.** The operator reports that a separate
Application Modernization Lab investigation reproduced HTTP/2 session accumulation with
Go-style gRPC health checks, and a 10-second connection idle timeout mitigated the reproduced
behavior in local tests. This documentation review did not independently inspect that
local test report. The mitigation has not been released to SDP and the six-hour soak is
incomplete. Local reproduction does not establish that every GKE OOM had the same cause.

**Lessons learned.** Separate container-limit enforcement from the initiating retention
defect. Inspect heap/native memory and connection/session counts under the actual health-check
cadence. Increasing memory alone can postpone recurrence. Require bounded-memory stability
and checkout correctness beyond the observed failure cycle before declaring remediation.

See the [accepted experiment limitation](native-rollback-acceptance.md#recorded-final-acceptance).

## 3. Intermittent Collector export failures

**Symptoms.** Collector logs intermittently reported exporter deadlines and final dropped
metric items, log records or spans, even while applications and later telemetry appeared healthy.

**Investigation.** Retained logs showed recurrence across environments and both DaemonSet
agents and Redis metrics Collectors. Reviewed runtime configuration used a finite export
timeout and an in-memory sending queue; log cursor storage was not durable export replay.
Version-specific source review did not establish the assumed exporterhelper retry/replay path.
A request deadline and final local discard were confirmed; the initiating API/network delay
was not. Stack frames from one error were not counted as separate export failures.

**Current status — open.** An optional log-based Cloud Monitoring alert was implemented in
[PR #166](https://github.com/DimitryZH/secure-delivery-platform/pull/166), but its explicit
`shop_collector_export_alerting_enabled` opt-in remains false. It is not provisioned for the
recorded environment. This adds detection capability, not delivery reliability or replay.
The underlying export issue is not proven resolved.

**Lessons learned.** Inspect the exact Collector version, timeout, queue and retry semantics.
A quiet interval or recovered metric stream does not prove earlier records arrived.
Collector-reported dropped items are not lost business transactions or independently audited
backend loss: acknowledgement after a timeout can be uncertain. Separate signals and error
classes, and retain timestamps rather than combining incompatible loss counts.

See the [Collector export failure runbook](../monitoring/online-shop/incident-runbook.md#collector-export-failures)
and [alert implementation](../terraform/foundation/shop-observability.tf).

## 4. Native rollback without the required failed-rollout relationship

**Symptoms.** An initial rollback rollout targeted the trusted release but lacked the
required native reference to the failed rollout. Its name alone did not prove recovery lineage.

**Investigation.** Readback did not supply the expected `rollbackOfRollout` and corresponding
`rolledBackByRollouts` relationship. The initial CLI-selected source was not the intended
failed attempt. The pending rollout had neither approval nor deploy start.

**Resolution — verified.** The unused attempt was cancelled before deployment. A native
`rollbackTarget` request with explicit `rolloutToRollBack`, validated before execution,
created the correctly linked rollback. Both native lineage directions, successful deploy
job and restored trusted runtime were independently verified.

**Lessons learned.** Bind recovery to exact release, target and rollout identities; use
server-generated lineage rather than names or descriptions. Confirm the new job succeeded;
historical success is not recovery proof. Recheck eligibility, capacity and operator authority
before mutation, and preserve approval requirements.

See [native rollback acceptance](native-rollback-acceptance.md) for the execution evidence,
timings, cancelled attempt and valid recovery. This section does not repeat that narrative.

## 5. Fault injection changed two probes through a shared nested object

**Symptoms.** A fault intended to change only readiness also changed startupProbe. The new
frontend failed startup and restarted, rather than demonstrating an isolated readiness failure.

**Investigation.** The renderer built startupProbe using a shallow dictionary copy of
readinessProbe. Both retained the same nested `httpGet` object. A later deep copy preserved
that shared reference, so mutating the readiness port changed both probes. The delta guard
used the same construction and reproduced the mistake instead of detecting it.

**Current status — cause confirmed; source correction outstanding.** Native rollback restored
the trusted frontend specification. The recorded experiment verifies failed-deployment recovery,
but does not satisfy the narrower readiness-only fault contract. No helper correction or repeat
test is claimed by the acceptance record.

**Lessons learned.** Build independent nested probe structures and validate each probe against
an independently specified expected delta. A check that mirrors the mutation implementation
can certify the same bug. Inspect rendered manifests as well as in-memory Python equality.

See [failure scope and deviations](native-rollback-acceptance.md#failure-scope-and-execution-deviations).

## 6. Historical PromQL returned NO_DATA despite a nonzero error counter

**Symptoms.** Replaying a historical frontend error-rate alert query returned an empty vector,
although retained raw counter samples contained an error.

**Investigation.** Removing the final `> 0` filter exposed a reconstructed rate of zero.
The retained cumulative series was constant at 1 and lacked the preceding observed 0→1
transition. A cumulative start timestamp did not create that missing sample.

**Current status — replay behavior explained; historical reconstruction limited.** The
retained-series explanation is verified. The original positive alert evaluation cannot be
reconstructed from those samples; the historical query check remains unproven. Independent
incident, notification and recovery evidence was retained.

**Lessons learned.** Inspect the unfiltered expression and raw samples before interpreting
NO_DATA. Preserve attribution and sampling windows. An empty vector is neither numerical
zero-error evidence nor proof that an alert never fired; do not manufacture a zero baseline.

See the [historical PromQL analysis](../monitoring/online-shop/promql-incident-limit.md)
and [incident acceptance](../monitoring/online-shop/incident-acceptance.md).

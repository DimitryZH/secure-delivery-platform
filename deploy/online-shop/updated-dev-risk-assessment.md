# Updated dev release: deployment risk decision (#150)

Assessment date: 2026-12-01. Owner decision: **explicitly accepted for public
demonstration Dev only**, with synthetic data and existing controls preserved.

Reviewed main: `a0ddcd21157561b313f474cd0fac08a94ab9ac12`.
Release-set: `sha256:47e32630757d416227fc8359981c65a5529b5a830af4276823fbb19c4b8a5ca3`.
Application source: AML `12ca7759918d5ceb1f6afb89ce200f4b3a434fa6`,
`workloads/trail-supply`, linux/amd64. Artifact identities and the accepted
[production evidence](../../cloudbuild/online-shop/updated-complete-acceptance.json)
remain unchanged.

## Evidence and exposure

The retained completed scans contain 16 Critical / 60 High catalog occurrences
and 14 Critical / 60 High frontend occurrences. All 76 distinct recorded
Critical/High advisory aliases were matched to official Go vulnerability records.
This is contextual triage, not a binary call-graph proof, exploit test, fresh scan
or blanket false-positive determination. The other eight application images and
supporting images were not scanned by the two-artifact inspection.

Immutable source review covers frontend routes, handlers and middleware, catalog
loading/server code, module versions, and the frozen runtime contract plus the
canonical renderer. Frontend exposes unauthenticated browsing, cart and checkout
HTTP paths and static files. Catalog is an internal ClusterIP gRPC service; the
configured deployment reads local `products.json`, with no AlloyDB variables.
The assistant upstream is fixed to loopback port 1; no external assistant service
is part of this release. That does not establish that the `/bot` route is absent.

Fresh read-only cloud evidence confirms an HTTP frontend backend with the existing
Cloud Armor policy attached. SQLi/XSS sensitivity-1 rules and the 1200 requests per
60 seconds per IP throttle are enforced, with a default allow rule. There is no
source-IP allowlist on that policy. Binary Authorization project-policy
enforcement remains enabled. Prior WAF probes passed, but an actual rate-limit
429 was not established in the retained acceptance. Current runtime/HTTPS health
must be checked after resume and deployment.

## Contextual findings

| Finding family | Application context | Decision |
| --- | --- | --- |
| [Form/query memory exhaustion, CVE-2025-61726](https://pkg.go.dev/vuln/GO-2026-4341) | Checkout/cart handlers call `FormValue`, reaching form parsing. A sufficiently large, high-cardinality form may exhaust memory. Edge normalization/body limits can constrain inputs, but no effective end-to-end exclusion was demonstrated. | Material residual availability risk; owner acceptance required. |
| [Range-header CPU exhaustion, CVE-2026-78667](https://pkg.go.dev/vuln/GO-2026-6609) | Frontend registers `http.FileServer` on `/static/`. Malformed/high-cardinality ranges are relevant to that code path. | Material residual availability risk; owner acceptance required. |
| [SSH/agent constraint vulnerabilities](https://pkg.go.dev/vuln/GO-2026-5006) in x/crypto 0.36.0 | No application SSH listener, agent, key forwarding or direct SSH API use was found in the reviewed frontend/catalog code. Module presence does not establish use of those symbols. | Lower contextual exposure; retain findings, do not issue a blanket not-affected declaration. |
| [gRPC path authorization bypass, CVE-2026-33186](https://github.com/grpc/grpc-go/security/advisories/GHSA-p77j-4mvh-x3m3) | The advisory requires path-based deny rules with a fallback allow. Reviewed service interceptors provide telemetry rather than that authorization configuration; public traffic reaches an HTTP backend, not a public gRPC endpoint. | Specific exploit preconditions were not identified. Internal gRPC remains a separate attack surface; no east-west isolation claim. |
| [pgx memory safety, CVE-2026-33815](https://pkg.go.dev/vuln/GO-2026-4771) and CVE-2026-33816 | The affected catalog database path is selected only when `ALLOYDB_CLUSTER_NAME` is set; it is absent from the canonical deployment environment. | Inactive in the reviewed configuration; reassess if database mode changes. |
| [HTTP/2 flow control, CVE-2026-78663](https://pkg.go.dev/vuln/GO-2026-6612), TLS and other standard-library findings | Frontend uses plain `ListenAndServe` behind the managed TLS edge with an HTTP backend. Raw client TLS/HTTP2 frames do not directly terminate in that frontend Go server. Internal gRPC and outbound clients remain distinct paths. | Reduced direct public exposure, not a general HTTP/2/TLS exemption. |
| [Go compiler bounds-check issue, CVE-2026-27143](https://pkg.go.dev/vuln/GO-2026-4868) | A compiler defect can affect generated runtime code if vulnerable induction/indexing patterns and attacker-controlled overflow conditions exist. Those conditions have not been exhaustively ruled out. | Residual uncertainty retained; no claim that all Critical findings are unreachable. |
| [Link-time .syso injection, CVE-2026-97040](https://pkg.go.dev/vuln/GO-2026-6851), Windows-only filesystem findings | These require building crafted input or a Windows filesystem path. The accepted linux/amd64 runtime is not a build service; no rebuild occurs in #150. | No corresponding runtime feature identified; historical build risk is not retroactively disproved. |

## Mitigations and their limits

The canonical workload uses digest-pinned signed images, separate service
identities, disabled automatic Kubernetes token mounting, seccomp, dropped
capabilities, no privilege escalation, read-only application filesystems and
resource limits. These constrain provenance, privileges and blast radius; they do
not repair vulnerable parsers. Frontend has one replica with a 128 MiB memory
limit and 200m CPU limit, so resource exhaustion can cause visible dev downtime.
SQLi/XSS WAF rules and per-IP throttling do not establish coverage of a costly
single request, distributed traffic or internal gRPC attacks. No verified
deny-by-default east-west network boundary is asserted.

The two scans also reported missing `os-release`; OS inventory coverage is
limited. Native SLSA provenance was unavailable for these builds. Existing
signatures and independent verification establish the recorded artifact trust
relationships, not absence of exploitable vulnerabilities.

## Recorded owner decision

The owner explicitly approved the documented residual vulnerability risk for this
exact release-set in public demonstration Dev with synthetic data only, and
authorized all remaining #150 execution. This is an environment-specific owner
risk acceptance, not a blanket security exception or production security approval.
**GO for Dev execution, subject to all canonical trust and deployment gates.**

The accepted scope is dev validation and subsequent dev promotion work using
synthetic test data only, preserving the current public endpoint, enforced
Armor/admission controls and immutable release. The acceptance covers possible
publicly triggered resource exhaustion/dev unavailability and unresolved
Critical/High applicability, including the compiler issue. This is not approval
for production use, real payment/personal data, stage/prod promotion, live rollback
or a general vulnerability exception.

Under that explicit decision, #150 may resume the established lifecycle, trust,
protected-release, preflight, deployment and acceptance procedures. A successful
dev environment may remain running as requested. Any failed trust/security gate
still blocks deployment; risk acceptance does not override it. Broad remediation
and a new source/image release remain separate follow-up work. The owner decision
is recorded above; actual execution results and remaining limitations are in the
[Dev runtime evidence](updated-dev-acceptance.json).

# Secure Delivery Platform

A delivery platform that connects immutable artifacts, independent verification, separate signing and controlled deployment to Kubernetes. Implemented on **Google Cloud**, it keeps build, signing and deployment authority separate and uses **Binary Authorization** to enforce digest-bound trust at admission.

The platform combines **Cloud Build, Artifact Registry, Cloud KMS, Cloud Deploy, GKE and Terraform**, with OpenTelemetry and Cloud Monitoring for operational visibility. Workloads exercise the platform: a small sample service established controlled promotion, and Online Shop extends the implementation to a microservices application.

## Explore the platform

| Documentation | What it covers |
| --- | --- |
| [Architecture overview](docs/architecture/overview.md) · [Diagrams](docs/diagrams/README.md) | Platform components and boundaries |
| [Release model](docs/architecture/release-model.md) · [Trusted delivery](docs/trusted-delivery.md) | Immutable artifacts, verification, signing and admission |
| [IAM model](docs/iam-model.md) · [Environment policies](docs/architecture/environment-policies.md) | Identities, permissions and target contracts |
| [Operator runbook](docs/operator-runbook.md) | Deployment and operational procedures |
| [Observability](docs/observability.md) · [Incident runbook](monitoring/online-shop/incident-runbook.md) | Signals, monitoring and recovery |
| [Integration acceptance](docs/online-shop-acceptance.md) · [Roadmap](docs/roadmap.md) | Recorded results, limitations and future scope |

## Platform capabilities

- **Immutable delivery:** pinned source revisions and image digests identify what is built and deployed; promotion reuses existing artifacts.
- **Independent trust checks:** verification and a separate KMS-backed signer establish digest-bound attestations before deployment.
- **Enforced admission:** Binary Authorization checks the required attestor before admitting application images.
- **Controlled deployment:** Cloud Deploy orchestrates releases with protected source/render artifacts and explicit preflight checks.
- **Infrastructure as code:** Terraform execution roots separate bootstrap, cloud foundation and Kubernetes state ownership.
- **Operational visibility:** attributed traces, metrics and correlated logs connect application behavior to a workload release; scheduled checks and alerts support incident response.

## Trusted delivery

```mermaid
%%{init: {"theme": "neutral", "flowchart": {"htmlLabels": false, "nodeSpacing": 18, "rankSpacing": 24, "padding": 12, "useMaxWidth": true}, "themeVariables": {"fontSize": "14px"}}}%%
flowchart TB
    subgraph Supply["Build and independent verification"]
        direction LR
        Source["Pinned source"] --> Build["Cloud Build"]
        Build --> Registry["Artifact Registry<br/>Immutable digest"]
        Registry --> Verify["Independent<br/>verifier"]
    end
    subgraph Delivery["Separate signing and controlled deployment"]
        direction LR
        Sign["Separate signer<br/>Cloud KMS"] --> Deploy["Cloud Deploy"]
        Deploy --> Admission{"Binary<br/>Authorization"}
        Admission -->|Trusted| GKE["GKE<br/>Trusted workloads"]
        Admission -->|Untrusted| Blocked["Admission<br/>rejected"]
    end
    Supply -->|Verified digest| Delivery
```

Build, verification, signing and deployment are distinct stages. Cloud Deploy consumes existing trusted artifacts; it does not rebuild them during promotion. Preflight establishes deployment eligibility, while action authorization and target approval remain separate controls.

## Release evolution

### v0.1.0 — Trusted Delivery Foundation

Immutable artifacts, independent verification, separate KMS-backed signing, admission
enforcement and controlled **Dev → Stage → Prod** promotion were demonstrated with the
initial sample service. That workload is now retired; its evidence remains part of the
platform's history.

[Published release](https://github.com/DimitryZH/secure-delivery-platform/releases/tag/v0.1.0) · [Historical validation](docs/historical/sample-service/README.md) · [Retirement scope](docs/sample-service-retirement.md)

### v0.2.0 — Microservices Integration

**Online Shop** brought ten application services, ephemeral Redis and a separately trusted
OpenTelemetry Collector to the delivery path. Recorded Dev acceptance covered HTTPS,
Cloud Armor, attributed telemetry, checkout, incident workflows and manual stop/resume.
The workload is adapted from [Google Online Boutique](https://github.com/GoogleCloudPlatform/microservices-demo)
through [Application Modernization Lab](https://github.com/DimitryZH/application-modernization-lab).

[Published release](https://github.com/DimitryZH/secure-delivery-platform/releases/tag/v0.2.0) · [Integration acceptance](docs/online-shop-acceptance.md) · [Service architecture](docs/architecture/online-shop.md) · [HTTPS endpoint](deploy/online-shop/endpoint-README.md)

### v0.3.0 — Verified Delivery & Recovery

One trusted Online Shop release completed **Dev → Stage → Prod** promotion with unchanged
image identities and controlled target approvals. A real failed Stage deployment was followed
by a successful native Cloud Deploy rollback, verified through native lineage, restored
trusted runtime and checkout acceptance. The recorded recovery deployment took **48.49 seconds**;
this is not a measured outage duration.

Technical execution is recorded; **v0.3.0 is not yet a published GitHub Release**.
Documentation review and merge precede formal release publication. The rollback acceptance
record identifies scope deviations, including intentional Dev suspension and the coupled
startup/readiness fault, rather than treating all original criteria as complete.

[Unified promotion acceptance](deploy/online-shop/unified-README.md) · [Native rollback acceptance](docs/native-rollback-acceptance.md) · [Deployment guide](deploy/online-shop/complete-README.md)

## Unified Online Shop delivery

![Recorded successful unified Online Shop promotion across Dev, Stage and Prod](docs/images/controlled-promotion/unified-online-shop-promotion.jpg)

Authentic Cloud Deploy baseline captured **8 December 2026**, showing the successful
`dev-001`, `stage-001` and `prod-001` rollouts of `trail-supply-157-47e32630` from
3 December. Open the image for full-size labels. This is historical deployment evidence,
not a live availability indicator. The December 9 experiment intentionally suspended Dev;
Stage and Prod recovery acceptance was verified separately.

## Operational engineering

Real operation exposed scheduling constraints, memory growth, telemetry delivery limits and
recovery-verification pitfalls. [Platform troubleshooting](docs/troubleshooting.md) explains
how those findings were investigated and distinguishes verified resolutions, local mitigations
and open reliability questions.

## Scope and operating boundaries

This is a portfolio engineering platform. Recorded acceptance describes bounded executions,
not continuous availability or production readiness. At the latest recorded December 9
checkpoint, Stage and Prod passed recovery acceptance; Dev application Deployments remained
intentionally suspended. Current availability requires fresh checks.

- Redis and Collector buffers are ephemeral; high availability and sustained-load reliability
  are not established.
- Recurring currency/payment OOM and intermittent Collector export reliability remain open.
  Historical PromQL reconstruction limits and other qualified criteria are documented in
  [integration acceptance](docs/online-shop-acceptance.md) and
  [rollback acceptance](docs/native-rollback-acceptance.md).
- Namespace routing is not strong IAM/RBAC isolation. [Retained-project cold recovery](docs/cold-recovery-and-teardown.md#verified-retained-project-recovery)
  passed as a manual procedure; broader infrastructure disaster recovery is outside the
  demonstrated application rollback scope.

## Repository structure

| Area | Responsibility |
| --- | --- |
| `cloudbuild/` | Image builds, verification and separate signing |
| `deploy/` | Release contracts, rendering, preflight and deployment acceptance |
| `terraform/` | Infrastructure and explicit state ownership |
| `monitoring/` | Collector, dashboards, scheduled checks, alerts and incident procedures |
| `docs/` | Architecture, access model, operations and recorded evidence |

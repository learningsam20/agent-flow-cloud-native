# GCP — Agent Flow

Provider-native implementation of Agent Flow on Google Cloud Platform. The shared UI and control plane live in `app/`; this folder owns GCP execution, infrastructure, and documentation.

## Best-fit services

| Capability | GCP service | Free/low-cost note |
|---|---|---|
| Agent runtime | Vertex AI Agent Engine / ADK / Gemini models | Usage-based; no always-free model tier |
| Orchestration | Cloud Workflows | Free tier/low per step; suited to lightweight orchestration |
| Tools | Cloud Functions / Cloud Run | Free allowances for Cloud Functions and Cloud Run |
| API edge | API Gateway / Apigee (optional) | API Gateway is pay-per-call; Apigee is higher cost |
| State | Firestore | Free quota in Spark/limited mode; pay-per-use at scale |
| Secrets | Secret Manager | Low cost per version and access |
| Identity | IAM, Workload Identity Federation, service accounts | Service accounts/WIF preferred; avoid key files |
| Observability | Cloud Logging/Trace/Monitoring | Free ingestion and allocation limits |

## Architecture

![GCP workflow](docs/images/gcp-flow.png)

## Docs

- [Tech stack](docs/tech.md)
- [BOM / free-tier checklist](docs/bom.md)
- [Deployment architecture](docs/deployment.md)
- [Security architecture](docs/security.md)
- [Setup](docs/setup.md)
- [Deploy commands](docs/deploy.md)
- [Project spec (Azure-first)](../../docs/spec.md)
- [Requirements](../../docs/requirements.md)

## Assets

- [Scripts](scripts/) — validation and deployment guidance.
- [Infrastructure](infra/) — GCP infrastructure scaffold notes.
- [Workflows](workflows/) — Cloud Workflows definitions.
- [Tools](docs/deployment.md) — Cloud Functions/Cloud Run tool endpoints documented in Deployment.
- [Docs](docs/) — provider documentation and images.

## See also

- [Cloud index](../README.md)
- [Root README](../../README.md)

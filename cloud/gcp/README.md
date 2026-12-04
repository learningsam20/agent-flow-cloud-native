# GCP - Agent Flow

Provider-native implementation for Agent Flow on GCP.

## Best-fit services

| Capability | GCP service | Free/low-cost note |
|---|---|---|
| Agent runtime | Vertex AI Agent Engine / ADK / Gemini models | Usage-based; no always-free LLM |
| Orchestration | Cloud Workflows | Free tier/low per step; good for lightweight orchestration |
| Tools | Cloud Functions / Cloud Run | Cloud Functions/Run have free allowances |
| API edge | API Gateway / Apigee (optional) | API Gateway pay-per-call; Apigee expensive |
| State | Firestore | Free quota (Spark/limited) / pay-per-use |
| Secrets | Secret Manager | low-cost per version/access |
| Identity | IAM, Workload Identity Federation, service accounts | Prefer SA/WIF; avoid key files |
| Observability | Cloud Logging/Trace/Monitoring | free ingestion/allocation limits |

## Architecture diagram (from docs/images)

![GCP Workflow](docs/images/gcp-flow.png)

## Docs

- [Tech stack](docs/tech.md)
- [BOM / free-tier checklist](docs/bom.md)
- [Deployment architecture](docs/deployment.md)
- [Security architecture](docs/security.md)
- [Setup](docs/setup.md)
- [Deploy commands](docs/deploy.md)

## Assets

- [Scripts](scripts/) - validation and deployment guidance.
- [Infrastructure](infra/) - GCP infra scaffold notes.
- [Docs](docs/) - images and provider docs.

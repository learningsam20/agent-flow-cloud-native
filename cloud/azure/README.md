# Azure - Agent Flow

Provider-native implementation for Agent Flow on Azure.

## Best-fit services

| Capability | Azure service | Notes / free tier |
|---|---|---|
| Agent runtime | Microsoft Foundry Prompt Agents / Agent Service | Usage-based tokens; no always-free LLM |
| Orchestration | Logic Apps Consumption | Pay-per-action; low dev cost |
| Edge/gateway | API Management Consumption | 1M calls/month free tier (subscription limits apply) |
| Tools | Azure Functions Consumption (Y1) | 1M executions + 400k GB-s/month free |
| MCP/tools hosting | Functions / Container Apps | Container Apps has monthly free grant; Functions cheaper for simple tools |
| History/state | Cosmos DB Free Tier | 1000 RU/s + 25 GB lifetime free per subscription |
| Secrets | Key Vault Standard | Low-cost per operation |
| Identity | Entra ID + Managed Identity + Keycloak broker | Entra free tier; MI preferred |
| Observability | Application Insights + Log Analytics | Basic ingestion/retention costs; cap retention in dev |

## Screenshots

| Landing | Chat |
|:---:|:---:|
| ![Landing page](docs/images/azure-landing.png) | ![Direct agent chat](docs/images/azure-chat.png) |

| Workflow canvas | Human-in-the-loop approval |
|:---:|:---:|
| ![Workflow page](docs/images/azure-workflow.png) | ![HITL approval](docs/images/azure-hitl.png) |

## Architecture diagram (from docs/images)

![Azure Workflow](docs/images/azure-flow.png)

## Docs

- [Tech stack](docs/tech.md)
- [BOM / free-tier checklist](docs/bom.md)
- [Deployment architecture](docs/deployment.md)
- [Security architecture](docs/security.md)
- [Setup](docs/setup.md)
- [Detailed spec](docs/spec.md)
- [Requirements](docs/requirements.md)

## Assets

- [Scripts](scripts/) - provision, install, start, stop, bootstrap, RBAC, decommission.
- [Infrastructure](infra/) - Terraform, APIM policies, Helm, Keycloak.
- [Tools](tools/) - Azure Functions and MCP server sources.
- [Docs](docs/) - spec, requirements, and images.

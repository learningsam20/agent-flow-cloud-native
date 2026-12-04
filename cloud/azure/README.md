# Azure — Agent Flow

Provider-native implementation of Agent Flow on Microsoft Azure. The shared UI and control plane live in `app/`; this folder owns Azure execution, infrastructure, and documentation.

## Best-fit services

| Capability | Azure service | Notes / free tier |
|---|---|---|
| Agent runtime | Microsoft Foundry Prompt Agents / Agent Service | Usage-based; no always-free model tier |
| Orchestration | Logic Apps Consumption | Pay-per-action; low cost for development |
| Edge/gateway | API Management Consumption | 1M calls/month free tier, subject to subscription limits |
| Tools | Azure Functions Consumption (Y1) | 1M executions and 400k GB-s/month free |
| MCP/tools hosting | Functions / Container Apps | Container Apps includes a monthly free grant; Functions is lower cost for simple tools |
| History/state | Cosmos DB Free Tier | 1000 RU/s and 25 GB lifetime free per subscription |
| Secrets | Key Vault Standard | Low cost per operation |
| Identity | Entra ID + Managed Identity + Keycloak broker | Entra free tier; managed identity preferred |
| Observability | Application Insights + Log Analytics | Basic ingestion and retention costs; cap retention outside production |

## Architecture

![Azure workflow](docs/images/azure-flow.png)

### Screenshots

| Landing | Chat |
|:---:|:---:|
| ![Landing page](docs/images/azure-landing.png) | ![Direct agent chat](docs/images/azure-chat.png) |

| Workflow canvas | Human-in-the-loop approval |
|:---:|:---:|
| ![Workflow page](docs/images/azure-workflow.png) | ![HITL approval](docs/images/azure-hitl.png) |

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

- [Scripts](scripts/) — provision, install, start, stop, bootstrap, RBAC, and decommission.
- [Infrastructure](infra/) — Terraform, APIM policies, Helm, and Keycloak.
- [Workflows](workflows/) — Logic Apps Consumption definitions.
- [Tools](tools/) — Azure Functions and MCP server sources.
- [Docs](docs/) — provider documentation and images.

## See also

- [Cloud index](../README.md)
- [Root README](../../README.md)

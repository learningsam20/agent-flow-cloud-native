# Agentic Workflows with HITL - Playground App

Multi-cloud, declarative agentic workflow platform with a **single shared UI/control plane** and **provider-native execution** on **Azure, AWS, and GCP**.

The same workflow semantics, run model, HITL controls, and web app are used across clouds. Cloud-specific services are isolated behind provider adapters and cloud-specific deployment/IaC/docs.

## What this repo provides

- **Same app UI** for chat, workflow runs, HITL approvals, history, learning, and traces.
- **Canonical workflow contract**: triage → specialist agents (parallel/conditional) → HITL → synthesis.
- **Provider-native execution**:
  - **Azure**: Microsoft Foundry + Logic Apps Consumption + APIM + Azure Functions (Y1) + Cosmos DB Free Tier + Key Vault Standard + App Insights Basic.
  - **AWS**: Amazon Bedrock Converse + Step Functions Standard + Lambda (on-demand) + API Gateway HTTP API + DynamoDB on-demand with TTL + CloudWatch.
  - **GCP**: Vertex AI + Cloud Workflows + Cloud Functions/Run + API Gateway + Firestore (Spark) + Cloud Logging/Trace.
- **Strict env config**: all endpoints, IDs, secrets, and deployment selectors come from `.env`.
- **Provider-native execution**: providers call real cloud APIs/SDKs; missing configuration fails with explicit errors.
- **Free-tier-first**: all provider stacks default to consumption/always-free tiers where available; BOM docs call out paid-risk components.

## Repository layout

```text
.
├── README.md
├── .env.example
├── app/                        # Shared application
│   ├── backend/                # FastAPI control plane + provider adapters
│   ├── frontend/               # React UI
│   └── tests/                  # Contract/smoke checks
├── agents/                     # Shared agent definitions/skills
├── workflows/                  # Canonical cross-cloud catalog only
│   └── catalog.json
├── scripts/                    # Common scripts only (cloud scripts live per cloud)
│   └── common/
├── cloud/                      # Self-contained cloud folders
│   ├── README.md               # Index: which cloud owns which scripts/docs
│   ├── azure/                  # README + scripts/ + docs/ + infra/ + tools/ + workflows/
│   ├── aws/                    # README + scripts/ + docs/ + infra/ + lambda/ + workflows/
│   └── gcp/                    # README + scripts/ + docs/ + infra/ + workflows/
└── docs/                       # Generic platform docs + project spec
```

Each cloud folder is self-contained. Refer to [cloud/README.md](cloud/README.md)
and the README inside the relevant `cloud/<provider>/` folder for that cloud's
scripts, docs, and infrastructure.

## Quick start (local control plane/UI)

1. Copy config and set provider credentials/resources:

```bash
cp .env.example .env
# edit .env: set CLOUD_PROVIDER and provider-specific values
```

2. Start backend:

```bash
cd app/backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
set -a; source ../../.env; set +a
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port ${WEBAPP_BACKEND_PORT:-5749} --reload
```

3. Start frontend:

```bash
cd app/frontend
npm install
npm run dev -- --port ${WEBAPP_FRONTEND_PORT:-5748}
```

4. Open UI: `http://localhost:5748` (API docs: `http://localhost:5749/docs`).

## Configuration model

- `.env` is the only runtime config source.
- Common keys use `COMMON` semantics (no prefix) like `CLOUD_PROVIDER`, auth, ports.
- Provider keys are namespaced: `AZURE_*`, `AWS_*`, `GCP_*`.
- Workflow deployment IDs/trigger URLs/ARNs/resource names are passed as env JSON maps where needed.
- Secrets must never be committed; `.env.example` contains names only.

## Cloud documentation

Each cloud is self-contained. Start with that cloud's landing README, which follows the same sections: best-fit services, architecture, docs, and assets.

| Cloud | README | Tech | BOM | Deployment | Security | Setup |
|---|---|---|---|---|---|---|
| Azure | [README](cloud/azure/README.md) | [tech](cloud/azure/docs/tech.md) | [bom](cloud/azure/docs/bom.md) | [deployment](cloud/azure/docs/deployment.md) | [security](cloud/azure/docs/security.md) | [setup](cloud/azure/docs/setup.md) |
| AWS | [README](cloud/aws/README.md) | [tech](cloud/aws/docs/tech.md) | [bom](cloud/aws/docs/bom.md) | [deployment](cloud/aws/docs/deployment.md) | [security](cloud/aws/docs/security.md) | [setup](cloud/aws/docs/setup.md) |
| GCP | [README](cloud/gcp/README.md) | [tech](cloud/gcp/docs/tech.md) | [bom](cloud/gcp/docs/bom.md) | [deployment](cloud/gcp/docs/deployment.md) | [security](cloud/gcp/docs/security.md) | [setup](cloud/gcp/docs/setup.md) |

Comparative summary of how each provider implements the core capabilities:

| Capability | Azure | AWS | GCP |
|---|---|---|---|
| **Agent runtime** | Foundry Prompt Agents / Agent Service | Bedrock Converse / AgentCore | Vertex AI / Agent Engine |
| **Models** | Usage-based; no always-free model tier | `nvidia.nemotron-nano-9b-v2` / Haiku-class | Gemini models / usage-based |
| **Orchestration** | Logic Apps Consumption | **Step Functions Standard** (Lambda task states + `waitForTaskToken` HITL) | Cloud Workflows |
| **Tool execution** | Azure Functions (Y1) / MCP | Lambda (Bedrock Converse tool handler) / MCP | Cloud Functions / Cloud Run / MCP |
| **History/state store** | Cosmos DB Free Tier (1000 RU/s, 25 GB) | **DynamoDB on-demand** (25 GB + TTL on `expiresAt`) | Firestore (Spark quota) |
| **Secrets** | Key Vault Standard | Secrets Manager / SSM Parameter Store | Secret Manager |
| **Identity** | Entra ID + Managed Identity + Keycloak | IAM roles + `AWS_PROFILE=<profile>` | IAM + gcloud CLI/ADC (prefer SA/WIF) |
| **Observability** | App Insights + Log Analytics | CloudWatch Logs/Metrics/X-Ray | Cloud Logging/Trace/Monitoring |
| **API edge** | API Management Consumption (1M calls/mo free) | API Gateway HTTP API | API Gateway / Apigee (optional) |

Logical architecture (provider-neutral). Each provider implements the execution layer with its native services; cloud-specific diagrams are in the cloud landing READMEs.

```mermaid
flowchart TB
    subgraph Client["Client"]
        Browser["Browser UI<br/>localhost:5748"]
    end

    subgraph Control["Shared control plane (app/)"]
        API["FastAPI<br/>localhost:5749"]
        Auth["Keycloak OIDC<br/>JWT + role ACL"]
        Adapter["Provider adapter<br/>CLOUD_PROVIDER"]
        Catalog["Canonical catalog<br/>workflows/catalog.json"]
    end

    subgraph Provider["Provider-native execution (cloud/<provider>)"]
        Orchestrator["Managed orchestrator<br/>Logic Apps / Step Functions / Cloud Workflows"]
        ToolHandler["Tool compute<br/>Functions / Lambda / Cloud Functions"]
        Model["Managed model<br/>Foundry / Bedrock / Vertex AI"]
        State["Durable state<br/>Cosmos DB / DynamoDB / Firestore"]
        HITL["HITL approval<br/>manual task / callback"]
    end

    subgraph Platform["Cross-cutting"]
        Secrets["Secret manager<br/>Key Vault / Secrets Manager / Secret Manager"]
        Observability["Observability<br/>App Insights / CloudWatch / Cloud Logging"]
    end

    Browser -->|HTTPS| API
    API -->|validate token| Auth
    API -->|select provider| Adapter
    Adapter -->|read catalog| Catalog
    Adapter -->|delegate execution| Orchestrator
    Orchestrator -->|invoke tool| ToolHandler
    ToolHandler -->|inference| Model
    ToolHandler -->|read/write| State
    Orchestrator -->|pause / resume / approve| HITL
    ToolHandler -.->|credentials| Secrets
    API -.->|telemetry| Observability
    ToolHandler -.->|telemetry| Observability
    style Client fill:#f9f9f9,stroke:#333,stroke-width:1px
    style Control fill:#e3f2fd,stroke:#333,stroke-width:1px
    style Provider fill:#e8f5e9,stroke:#333,stroke-width:1px
    style Platform fill:#fff3e0,stroke:#333,stroke-width:1px
    style Adapter fill:#bbdefb,stroke:#333,stroke-width:1px
```

Project docs: [spec](docs/spec.md), [requirements](docs/requirements.md), [architecture](docs/architecture.md), [workflow spec](docs/workflow-spec.md), [security](docs/security.md).

## Free-tier-first policy

The platform defaults to free/low-cost tiers where available and calls out unavoidable paid usage.

- **Azure**: Functions Y1, Logic Apps Consumption, Cosmos Free Tier, APIM Consumption, Key Vault Standard, App Insights/LAW basic retention; Foundry/model tokens are usage-based.
- **AWS**: Lambda/DynamoDB/CloudWatch always-free allowances, Step Functions free tier/low-cost transitions, and Bedrock pay-per-use (no always-free model tier); use the lowest-cost suitable model for development.
- **GCP**: Cloud Functions/Firestore/Cloud Logging/Cloud Build free allowances, Workflows free tier/low-cost steps, Vertex AI/Agent Engine usage-based; use small Gemini/low quota dev settings.

See cloud BOM docs for exact limits and paid-risk controls.

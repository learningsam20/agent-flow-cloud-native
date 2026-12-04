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
- **No simulation**: providers call real cloud APIs/SDKs; missing config fails clearly.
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

## Cloud docs

| Cloud | Tech | BOM/Free tier | Deployment | Security | Setup |
|---|---|---|---|---|---|
| Azure | [tech](cloud/azure/docs/tech.md) | [bom](cloud/azure/docs/bom.md) | [deployment](cloud/azure/docs/deployment.md) | [security](cloud/azure/docs/security.md) | [setup](cloud/azure/docs/setup.md) |
| AWS | [tech](cloud/aws/docs/tech.md) | [bom](cloud/aws/docs/bom.md) | [deployment](cloud/aws/docs/deployment.md) | [security](cloud/aws/docs/security.md) | [setup](cloud/aws/docs/setup.md) |
| GCP | [tech](cloud/gcp/docs/tech.md) | [bom](cloud/gcp/docs/bom.md) | [deployment](cloud/gcp/docs/deployment.md) | [security](cloud/gcp/docs/security.md) | [setup](cloud/gcp/docs/setup.md) |

Comparative summary of how each provider implements the core capabilities:

| Capability | Azure | AWS | GCP |
|---|---|---|---|
| **Agent runtime** | Foundry Prompt Agents / Agent Service | Bedrock Converse / AgentCore | Vertex AI / Agent Engine |
| **Models** | usage-based tokens; no always-free LLM | `nvidia.nemotron-nano-9b-v2` / Haiku-class | Gemini models / usage-based |
| **Orchestration** | Logic Apps Consumption | **Step Functions Standard** (Lambda task states + `waitForTaskToken` HITL) | Cloud Workflows |
| **Tool execution** | Azure Functions (Y1) / MCP | Lambda (Bedrock Converse tool handler) / MCP | Cloud Functions / Cloud Run / MCP |
| **History/state store** | Cosmos DB Free Tier (1000 RU/s, 25 GB) | **DynamoDB on-demand** (25 GB + TTL on `expiresAt`) | Firestore (Spark quota) |
| **Secrets** | Key Vault Standard | Secrets Manager / SSM Parameter Store | Secret Manager |
| **Identity** | Entra ID + Managed Identity + Keycloak | IAM roles + `AWS_PROFILE=<profile>` | IAM + gcloud CLI/ADC (prefer SA/WIF) |
| **Observability** | App Insights + Log Analytics | CloudWatch Logs/Metrics/X-Ray | Cloud Logging/Trace/Monitoring |
| **API edge** | API Management Consumption (1M calls/mo free) | API Gateway HTTP API | API Gateway / Apigee (optional) |

Local architecture diagrams (Mermaid - visualize workflow in each cloud):

```mermaid
flowchart TD
    subgraph UI["UI Layer\nhttp://localhost:5748"]
        direction TB
        UI -->|API calls| AP["FastAPI Control Plane\nhttp://localhost:5749"]
    end
    subgraph AWS["AWS Stack\n<aws-region>, account <aws-account-id>"]
        direction TB
        AP -->|trigger_workflow()| SFN["Step Functions\n3 Standard state machines"]
        SFN -->|Lambda task states| LAMBDA["Lambda\nagent-flow-agent-tools-dev"]
        LAMBDA -->|Bedrock Converse| BEDROCK["Bedrock Runtime\nnvidia.nemotron-nano-9b-v2"]
        LAMBDA -->|DynamoDB r/w| DD["DynamoDB\nagentflow-runs / checkpoints / learnings"]
        SFN -->|HITL task token| TF["Task Token\n$.Task.Token"]
    end
    style UI fill:#f9f9f9,stroke:#333,stroke-width:1px
    style AWS fill:#e8f5e9,stroke:#333,stroke-width:1px
    style LAMBDA fill:#bbdefb,stroke:#333,stroke-width:1px
```

```mermaid
flowchart TD
    subgraph UI["UI Layer\nhttp://localhost:5748"]
        direction TB
        UI -->|API calls| AP["FastAPI Control Plane\nhttp://localhost:5749"]
    end
    subgraph AZ["Azure Stack"]
        direction TB
        AP -->|trigger_workflow()| LA["Logic Apps\n3 canonical workflows"]
        LA -->|Function calls| AZF["Azure Functions\n(Y1 Consumption)"]
        AZF -->|managed identity| CKV["Cosmos DB\nruns/checkpoints/learnings"]
        LA -->|HITL task| TM["Manual task approval\nKeycloak / email"]
    end
    style UI fill:#f9f9f9,stroke:#333,stroke-width:1px
    style AZ fill:#e8f5e9,stroke:#333,stroke-width:1px
    style AZF fill:#bbdefb,stroke:#333,stroke-width:1px
```

```mermaid
flowchart TD
    subgraph UI["UI Layer\nhttp://localhost:5748"]
        direction TB
        UI -->|API calls| AP["FastAPI Control Plane\nhttp://localhost:5749"]
    end
    subgraph GC["GCP Stack\nproject <gcp-project-id>, <gcp-location>"]
        direction TB
        AP -->|trigger_workflow()| CW["Cloud Workflows\n3 canonical workflows"]
        CW -->|HTTP call| CF["Cloud Functions/Run\ntool handler"]
        CF -->|Vertex AI| VI["Vertex AI\nmodel endpoint"]
        CF -->|Firestore r/w| FS["Firestore\nruns/checkpoints/learnings"]
        CW -->|task token| MT["Manual task\ncallback"]
    end
    style UI fill:#f9f9f9,stroke:#333,stroke-width:1px
    style GC fill:#e8f5e9,stroke:#333,stroke-width:1px
    style CF fill:#bbdefb,stroke:#333,stroke-width:1px
```

Generic docs: [spec](docs/spec.md), [architecture](docs/architecture.md), [workflow spec](docs/workflow-spec.md), [security](docs/security.md).

## Free-tier-first policy

The platform defaults to free/low-cost tiers where available and calls out unavoidable paid usage.

- **Azure**: Functions Y1, Logic Apps Consumption, Cosmos Free Tier, APIM Consumption, Key Vault Standard, App Insights/LAW basic retention; Foundry/model tokens are usage-based.
- **AWS**: Lambda/DynamoDB/CloudWatch always-free allowances, Step Functions free tier/low-cost transitions, Bedrock pay-per-use (no always-free LLM); use smallest/cheapest model for dev.
- **GCP**: Cloud Functions/Firestore/Cloud Logging/Cloud Build free allowances, Workflows free tier/low-cost steps, Vertex AI/Agent Engine usage-based; use small Gemini/low quota dev settings.

See cloud BOM docs for exact limits and paid-risk controls.

## Current status

This repo contains the shared control plane/UI plus provider-native Azure, AWS, and GCP implementations, with each cloud's assets isolated under `cloud/<provider>/`. Runtime execution requires real cloud resources and credentials configured in `.env`; the code paths are real SDK/API integrations, not simulations. For GCP, prefer gcloud CLI/ADC (`gcloud auth application-default login`); `GCP_CREDENTIALS_FILE` is optional. Start with [cloud/README.md](cloud/README.md) to find the right cloud folder.

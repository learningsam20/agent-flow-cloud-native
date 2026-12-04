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

| Cloud | Landing README | Tech | BOM | Deployment | Security | Setup |
|---|---|---|---|---|---|---|
| Azure | [cloud/azure/README.md](cloud/azure/README.md) | [tech](cloud/azure/docs/tech.md) | [bom](cloud/azure/docs/bom.md) | [deployment](cloud/azure/docs/deployment.md) | [security](cloud/azure/docs/security.md) | [setup](cloud/azure/docs/setup.md) |
| AWS | [cloud/aws/README.md](cloud/aws/README.md) | [tech](cloud/aws/docs/tech.md) | [bom](cloud/aws/docs/bom.md) | [deployment](cloud/aws/docs/deployment.md) | [security](cloud/aws/docs/security.md) | [setup](cloud/aws/docs/setup.md) |
| GCP | [cloud/gcp/README.md](cloud/gcp/README.md) | [tech](cloud/gcp/docs/tech.md) | [bom](cloud/gcp/docs/bom.md) | [deployment](cloud/gcp/docs/deployment.md) | [security](cloud/gcp/docs/security.md) | [setup](cloud/gcp/docs/setup.md) |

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

Local architecture diagrams (Mermaid - visualize workflow in each cloud):

```mermaid
flowchart TD
    subgraph Client["Client"]
        Browser["Browser UI<br/>localhost:5748"]
    end
    subgraph Control["Shared control plane"]
        API["FastAPI<br/>localhost:5749"]
    end
    subgraph AWS["AWS"]
        SFN["Step Functions<br/>Standard state machines"]
        Lambda["Lambda<br/>agent tool handler"]
        Bedrock["Bedrock Converse<br/>Nemotron"]
        DDB["DynamoDB<br/>runs / checkpoints / learnings"]
        Token["HITL task token"]
    end
    Browser -->|API calls| API
    API -->|trigger workflow| SFN
    SFN -->|invoke| Lambda
    Lambda -->|Converse| Bedrock
    Lambda -->|read/write| DDB
    SFN -->|wait for callback| Token
    style Client fill:#f9f9f9,stroke:#333,stroke-width:1px
    style Control fill:#f9f9f9,stroke:#333,stroke-width:1px
    style AWS fill:#e8f5e9,stroke:#333,stroke-width:1px
    style Lambda fill:#bbdefb,stroke:#333,stroke-width:1px
```

```mermaid
flowchart TD
    subgraph Client["Client"]
        Browser["Browser UI<br/>localhost:5748"]
    end
    subgraph Control["Shared control plane"]
        API["FastAPI<br/>localhost:5749"]
    end
    subgraph AZ["Azure"]
        LA["Logic Apps Consumption<br/>canonical workflows"]
        Func["Azure Functions<br/>Y1 Consumption"]
        Cosmos["Cosmos DB<br/>runs / checkpoints / learnings"]
        Approval["Manual approval<br/>Keycloak / email"]
    end
    Browser -->|API calls| API
    API -->|trigger workflow| LA
    LA -->|invoke| Func
    Func -->|managed identity| Cosmos
    LA -->|wait for approval| Approval
    style Client fill:#f9f9f9,stroke:#333,stroke-width:1px
    style Control fill:#f9f9f9,stroke:#333,stroke-width:1px
    style AZ fill:#e8f5e9,stroke:#333,stroke-width:1px
    style Func fill:#bbdefb,stroke:#333,stroke-width:1px
```

```mermaid
flowchart TD
    subgraph Client["Client"]
        Browser["Browser UI<br/>localhost:5748"]
    end
    subgraph Control["Shared control plane"]
        API["FastAPI<br/>localhost:5749"]
    end
    subgraph GC["GCP"]
        CW["Cloud Workflows<br/>canonical workflows"]
        Func["Cloud Functions / Run<br/>tool handler"]
        Vertex["Vertex AI<br/>model endpoint"]
        Firestore["Firestore<br/>runs / checkpoints / learnings"]
        Callback["Manual approval callback"]
    end
    Browser -->|API calls| API
    API -->|trigger workflow| CW
    CW -->|HTTP call| Func
    Func -->|generate content| Vertex
    Func -->|read/write| Firestore
    CW -->|wait for callback| Callback
    style Client fill:#f9f9f9,stroke:#333,stroke-width:1px
    style Control fill:#f9f9f9,stroke:#333,stroke-width:1px
    style GC fill:#e8f5e9,stroke:#333,stroke-width:1px
    style Func fill:#bbdefb,stroke:#333,stroke-width:1px
```

Project docs: [spec](docs/spec.md), [requirements](docs/requirements.md), [architecture](docs/architecture.md), [workflow spec](docs/workflow-spec.md), [security](docs/security.md).

## Free-tier-first policy

The platform defaults to free/low-cost tiers where available and calls out unavoidable paid usage.

- **Azure**: Functions Y1, Logic Apps Consumption, Cosmos Free Tier, APIM Consumption, Key Vault Standard, App Insights/LAW basic retention; Foundry/model tokens are usage-based.
- **AWS**: Lambda/DynamoDB/CloudWatch always-free allowances, Step Functions free tier/low-cost transitions, and Bedrock pay-per-use (no always-free model tier); use the lowest-cost suitable model for development.
- **GCP**: Cloud Functions/Firestore/Cloud Logging/Cloud Build free allowances, Workflows free tier/low-cost steps, Vertex AI/Agent Engine usage-based; use small Gemini/low quota dev settings.

See cloud BOM docs for exact limits and paid-risk controls.

## Current status

This repo contains the shared control plane/UI plus provider-native Azure, AWS, and GCP implementations, with each cloud's assets isolated under `cloud/<provider>/`. Runtime execution requires real cloud resources and credentials configured in `.env`; the code paths are real SDK/API integrations, not simulations. For GCP, prefer gcloud CLI/ADC (`gcloud auth application-default login`); `GCP_CREDENTIALS_FILE` is optional. Start with [cloud/README.md](cloud/README.md) to find the right cloud folder.

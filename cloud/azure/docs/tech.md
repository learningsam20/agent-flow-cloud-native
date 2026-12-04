# Azure Tech Stack

## Control plane mapping

- **UI**: shared React app in `app/frontend`.
- **API/control plane**: shared FastAPI in `app/backend`, `CLOUD_PROVIDER=azure`.
- **Agent runtime**: Microsoft Foundry Prompt Agents (Copilot/managed harness) via `AZURE_FOUNDRY_PROJECT_ENDPOINT`.
- **Orchestration**: Logic Apps Consumption workflows in `cloud/azure/workflows/logic-app-standard`. **Consumption pay-per-action**; low dev cost; HITL via manual task approvals.
- **Tools/MCP**: Azure Functions Consumption (Y1), APIM-routed tools, MCP servers.
- **State**: Cosmos DB containers for runs/checkpoints/learnings. Free tier: 1000 RU/s + 25 GB lifetime per subscription.
- **Secrets**: Key Vault + Managed Identity. Standard tier per operation; cache config, not secrets, in logs.
- **Observability**: Application Insights + Log Analytics. Basic ingestion/retention costs; cap retention in dev.

## Architecture diagram (Mermaid)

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

## Runtime flow (numbered)

1. **UI** sends request to shared FastAPI control plane (`http://localhost:5749`).
2. **FastAPI** validates Keycloak JWT + agent ACL, determines provider from `.env CLOUD_PROVIDER`.
3. **Azure adapter** (`aws_adapter.trigger_workflow()` analog):
   - Reads `AZURE_LOGIC_APP_TRIGGER_URLS` from env.
   - If ARNs exist → starts Logic App execution; local orchestrator is skipped.
   - If no ARNs → returns `None`; UI falls back to in-app orchestrator.
4. **Logic App** executes workflow steps via **Azure Functions (Y1 Consumption)**.
5. **Functions** read/write **Cosmos DB** (runs/checkpoints/learnings).
6. **HITL**: Logic Apps uses manual task approvals; human decision via Keycloak/email flow.
7. **UI polls** `/api/flows/runs/{run_id}`; for delegated runs it re-reads the Cosmos DB state.

## Azure-specific env

`AZURE_SUBSCRIPTION_ID`, `AZURE_TENANT_ID`, `AZURE_RESOURCE_GROUP`, `AZURE_FOUNDRY_PROJECT_ENDPOINT`, `AZURE_APIM_GATEWAY_URL`, `AZURE_LOGIC_APP_TRIGGER_URLS` JSON map with flow IDs to trigger URLs, `AZURE_COSMOS_ENDPOINT`, `AZURE_FUNCTION_APP_URL`, `AZURE_APPLICATIONINSIGHTS_CONNECTION_STRING`.

# Azure Tech Stack

## Control plane mapping

- **UI**: shared React app in `app/frontend`.
- **API/control plane**: shared FastAPI in `app/backend` with `CLOUD_PROVIDER=azure`.
- **Agent runtime**: Microsoft Foundry Prompt Agents (managed Copilot harness) via `AZURE_FOUNDRY_PROJECT_ENDPOINT`.
- **Orchestration**: Logic Apps Consumption workflows in `cloud/azure/workflows/logic-app-standard`; pay-per-action, with HITL through manual task approvals.
- **Tools/MCP**: Azure Functions Consumption (Y1), APIM-routed tools, and MCP servers.
- **State**: Cosmos DB containers for runs, checkpoints, and learnings. Free tier: 1000 RU/s and 25 GB lifetime per subscription.
- **Secrets**: Key Vault with Managed Identity. Cache configuration, never secrets, in logs.
- **Observability**: Application Insights and Log Analytics. Cap retention and sampling in non-production.

## Architecture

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

## Runtime flow

1. The UI calls the shared FastAPI control plane at `http://localhost:5749`.
2. FastAPI validates the Keycloak JWT and agent ACL, then selects the provider from `CLOUD_PROVIDER`.
3. The Azure adapter (`trigger_workflow()`):
   - Reads `AZURE_LOGIC_APP_TRIGGER_URLS` from the environment.
   - Starts the Logic App execution when trigger URLs are configured; the local orchestrator is skipped.
   - Returns `None` when no trigger URLs are configured; the UI falls back to the in-app orchestrator.
4. Logic Apps executes workflow steps through Azure Functions (Y1 Consumption).
5. Functions read and write run, checkpoint, and learning state in Cosmos DB.
6. HITL uses Logic Apps manual task approvals; the decision is recorded through Keycloak or email.
7. The UI polls `/api/flows/runs/{run_id}` and, for delegated runs, reads the Cosmos DB state.

## Required env

- `AZURE_SUBSCRIPTION_ID`, `AZURE_TENANT_ID`
- `AZURE_RESOURCE_GROUP`
- `AZURE_FOUNDRY_PROJECT_ENDPOINT`
- `AZURE_APIM_GATEWAY_URL`
- `AZURE_LOGIC_APP_TRIGGER_URLS` (JSON map of flow ID to trigger URL)
- `AZURE_COSMOS_ENDPOINT`
- `AZURE_FUNCTION_APP_URL`
- `AZURE_APPLICATIONINSIGHTS_CONNECTION_STRING`

# Azure Deployment

## Deployment units

- **Shared**: `app/frontend`, `app/backend`, `agents`, `workflows/catalog.json`.
- **Azure infra**: `cloud/azure/infra/terraform` (migrated) + APIM policies + Keycloak.
- **Azure workflows**: `cloud/azure/workflows/logic-app-standard/*`.

## Recommended dev deployment (low cost)

1. Provision infra with Terraform in `cloud/azure/infra/terraform`.
2. Deploy Functions/tools and register Foundry agents/catalog.
3. Deploy Logic Apps workflows and capture trigger URLs into `.env` as `AZURE_LOGIC_APP_TRIGGER_URLS`.
4. Run control plane with `CLOUD_PROVIDER=azure` and Azure env values.
5. Run webapp pointing to control plane.

## Diagram

```mermaid
flowchart LR
  U[User Browser] --> W[Shared Web App]
  W --> A[Shared FastAPI Control Plane]
  A --> KC[Keycloak OIDC]
  A --> APIM[APIM / AI Gateway]
  APIM --> F[Microsoft Foundry Agents]
  A --> LA[Logic Apps Consumption]
  LA --> APIM
  APIM --> FN[Azure Functions Tools/MCP]
  A --> C[(Cosmos DB)]
  A --> AI[App Insights]
  FN --> KV[Key Vault]
```

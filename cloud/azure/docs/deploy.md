# Azure Deploy

Real resources only. The scripts create Azure resources in the subscription selected by `.env`.

## Commands

```bash
cloud/azure/scripts/provision.sh        # Terraform init/plan/apply + Entra app roles
cloud/azure/scripts/install.sh          # Functions, Foundry registration, Logic Apps
cloud/azure/scripts/verify_rbac.sh      # Keycloak token -> backend ACL probe
cloud/azure/scripts/start.sh            # Local Keycloak + API + UI
cloud/azure/scripts/stop.sh             # Stop local processes and billable compute
cloud/azure/scripts/decommission.sh     # Tear down Helm, Terraform, Key Vault, APIM
```

## What gets deployed

- Terraform: resource group, Foundry project, APIM gateway, Cosmos DB, Key Vault, Functions, Logic Apps, App Insights, and Log Analytics.
- Azure Functions (Y1 Consumption) for tools and MCP triggers.
- Logic Apps Consumption workflows for the canonical flows; trigger URLs are written to `.env` as `AZURE_LOGIC_APP_TRIGGER_URLS`.
- Keycloak realm for local OIDC authentication and role-based access.

## Runtime contract

- `POST /api/flows/{flow_id}/run` starts the matching Logic App when `AZURE_LOGIC_APP_TRIGGER_URLS` is configured.
- `providerRun.delegated=true` means Logic Apps owns execution and the local orchestrator is skipped.
- The UI polls `/api/flows/runs/{run_id}`; delegated runs read state from Cosmos DB.
- Without trigger URLs, local in-app orchestration remains the fallback.

## Notes

- All configuration is read from `.env`; no resource identifiers or secrets are embedded in scripts.
- Foundry model usage is pay-per-use. See [BOM](bom.md) for cost controls.

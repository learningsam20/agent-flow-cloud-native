# Azure Setup

## Prerequisites

- Azure subscription, Tenant ID, rights to create Foundry/APIM/Logic Apps/Functions/Cosmos/Key Vault.
- Azure CLI logged in: `az login`.
- Python 3.11+, Node 20+, Docker (for local Keycloak).

## Configure `.env`

Set `CLOUD_PROVIDER=azure` and fill `AZURE_*` keys in root `.env.example` copy.

Minimum for real agent chat:
- `AZURE_FOUNDRY_PROJECT_ENDPOINT`
- Azure auth available to SDK (`az login`, MI, or supported env credentials)

For workflow trigger:
- `AZURE_LOGIC_APP_TRIGGER_URLS` JSON map with flow IDs to trigger URLs.

For durable history:
- `AZURE_COSMOS_ENDPOINT` and Cosmos RBAC.

## Run

```bash
# API
cd app/backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 5749

# UI
cd app/frontend && npm install && npm run dev -- --port 5748
```

## Azure lifecycle assets

- Lifecycle/deployment scripts: `cloud/azure/scripts/`
- Terraform, Helm, Keycloak, and APIM IaC: `cloud/azure/infra/`
- Azure Functions and MCP tool sources: `cloud/azure/tools/`
- Detailed legacy design notes: `cloud/azure/docs/`

The shared control plane/UI runs from `app/backend` and `app/frontend`. The
Azure lifecycle scripts predate the `AZURE_*` namespace; `_common.sh` maps the
new `AZURE_*` names to the legacy variables where they exist. Review remaining
provider variables before running a full provision/install cycle.

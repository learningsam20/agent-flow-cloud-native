# Azure BOM - Free/Low-Cost First

| Component | Recommended dev SKU | Free/low-cost note | Paid risk | Control |
|---|---:|---|---|---|
| Azure Functions | Consumption Y1 | 1M executions + 400k GB-s/mo free | Over free grant | Keep tools small and timeouts short |
| Logic Apps | Consumption | Pay per action | High action count | Minimize loops and polling |
| Cosmos DB | Free tier | 1000 RU/s, 25 GB | Extra RU and storage | One free-tier account per subscription |
| APIM | Consumption | Free grant depends on tier | Premium features | Use only required policies |
| Key Vault | Standard | Billed per operation | High secret churn | Cache configuration, never secrets in logs |
| Storage | Standard LRS | Low per-GB cost | Egress and operations | Lifecycle cleanup |
| App Insights/LAW | Basic | Ingestion and retention billed | Verbose logs | Sample and cap retention at 30 days |
| Microsoft Foundry/OpenAI | Pay-per-token | **No free model tier** | Token spend | Small models, token caps, and HITL before expensive runs |

## Required env

- `CLOUD_PROVIDER=azure`
- `AZURE_SUBSCRIPTION_ID`, `AZURE_TENANT_ID`, `AZURE_RESOURCE_GROUP`
- `AZURE_FOUNDRY_PROJECT_ENDPOINT`
- `AZURE_APIM_GATEWAY_URL`
- `AZURE_LOGIC_APP_TRIGGER_URLS`
- `AZURE_COSMOS_ENDPOINT`
- `AZURE_KEY_VAULT_URI`
- `AZURE_FUNCTION_APP_URL`

See root `.env.example` and [setup](setup.md) for the full schema.

## Deployed assets

- **Logic Apps**: 3 canonical workflows (`multi-agent-flow`, `security-incident-flow`, `finops-approval-flow`)
- **Azure Functions**: Y1 Consumption, tool handler pattern
- **Cosmos DB**: Free tier containers for runs/checkpoints/learnings
- **APIM**: Consumption gateway for API edge
- **Key Vault**: Standard for secret storage
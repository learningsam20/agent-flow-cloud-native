# Azure BOM - Free/Low-Cost First

| Component | Recommended dev SKU | Free/low-cost note | Paid risk | Control |
|---|---:|---|---|---|
| Azure Functions | Consumption Y1 | 1M executions + 400k GB-s/mo free | over free grant | keep tools small, timeouts short |
| Logic Apps | Consumption | pay per action | high action count | minimize loops/polling |
| Cosmos DB | Free tier | 1000 RU/s, 25GB | extra RU/storage | one free account per sub |
| APIM | Consumption | free grant tier-dependent | premium features | use policies only needed |
| Key Vault | Standard | per operation | high secret churn | cache config, not secrets in logs |
| Storage | Standard LRS | pennies/GB | egress/ops | lifecycle cleanup |
| App Insights/LAW | Basic | ingest/retention billed | verbose logs | sample, 30-day retention |
| Microsoft Foundry/OpenAI | Pay-per-token | **no free LLM tier** | token spend | small models, caps, HITL before expensive runs |

## Required env

See root `.env.example` `AZURE_*` section and [setup](setup.md).

## Deployed assets (from Azure migration)

- **Logic Apps**: 3 canonical workflows (`multi-agent-flow`, `security-incident-flow`, `finops-approval-flow`)
- **Azure Functions**: Y1 Consumption, tool handler pattern
- **Cosmos DB**: Free tier containers for runs/checkpoints/learnings
- **APIM**: Consumption gateway for API edge
- **Key Vault**: Standard for secret storage
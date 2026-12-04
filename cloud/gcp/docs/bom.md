# GCP BOM - Free/Low-Cost First

| Component | Dev choice | Free/low-cost note | Paid risk | Control |
|---|---|---|---|---|
| Cloud Functions gen2 / Cloud Run | small min instances 0 | free allowances | always-on instances | min instances 0, concurrency limits |
| Cloud Workflows | standard | free tier/low per step | many steps/invocations | keep workflows coarse |
| Firestore | Native mode | free quota | reads/writes at scale | cache, small docs, TTL cleanup |
| Secret Manager | only needed secrets | low per access/version | secret sprawl | consolidate config |
| Cloud Logging/Trace | basic | free allotment | verbose logs | retention limits, sampling |
| Vertex AI / Agent Engine | pay-per-use | **no always-free LLM** | token/runtime spend | small Gemini model, quotas |

## Guardrails

- Set Cloud Billing budgets/alerts.
- Use small dev model (`GCP_VERTEX_MODEL=gemini-2.0-flash-001` or cheaper available).
- Restrict service account roles to least privilege.

## Deployed assets (from agent-flow-GCP migration)

- **Cloud Workflows**: 3 canonical workflows (`multi-agent-flow`, `security-incident-flow`, `finops-approval-flow`)
- **Cloud Functions/Run**: tool handler pattern, ADC authentication
- **Firestore**: Native mode collections for runs/checkpoints/learnings
- **Secret Manager**: for config secrets
- **Cloud Logging/Trace**: basic ingestion
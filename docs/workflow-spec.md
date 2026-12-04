# Canonical Workflow Spec

## Normalized flow catalog

`workflows/catalog.json` is provider-neutral. Provider-specific deployment IDs live in env or provider sync metadata, not hardcoded in shared UI code.

Each flow:

- `id`: stable slug
- `name`, `description`, `demoPrompt`
- `features`: `parallel`, `hitl`, `tools`, `reroute`, and related flags.
- `defaultPath`
- `hitlReviewerRoles`
- `workflowArtifacts`: per-provider artifact path/name

## Node statuses

`Pending | Running | Waiting_HITL | Succeeded | Failed | Skipped | Cancelled | Paused`

## HITL contract

HITL decision payload:

```json
{
  "decision": "approve|reject|reroute",
  "notes": "string",
  "pathOverride": "A|B",
  "restartFromNode": "nodeId",
  "input": {"key":"value"}
}
```

Decision must be audited with user oid, roles, timestamp, correlation/run ID.

## Provider mapping

| Canonical | Azure | AWS | GCP |
|---|---|---|---|
| Agent chat/invoke | Foundry Prompt Agent / Responses | Bedrock Agent InvokeAgent or Bedrock model/AgentCore runtime | Vertex Agent Engine/ADK runtime or Vertex model endpoint |
| Workflow orchestration | Logic Apps Consumption | Step Functions **Standard** (Lambda task states, task-token HITL) | Cloud Workflows |
| Tool execution | Azure Functions / MCP | Lambda (Bedrock Converse tool handler) / MCP | Cloud Functions / Cloud Run / MCP |
| Run/checkpoint store | Cosmos DB | DynamoDB | Firestore |
| Secrets | Key Vault | Secrets Manager/SSM | Secret Manager |
| Telemetry | App Insights/Log Analytics | CloudWatch/X-Ray | Cloud Logging/Trace |

## Free-tier-first defaults

- Prefer consumption/serverless/always-free tiers for control components.
- Use smallest capable model in dev; make model IDs env-configurable.
- Keep HITL/manual approval before expensive runs where possible.

# Agent Flow Platform Architecture

## Goal

Provide the same agentic workflow experience across Azure, AWS, and GCP with a shared UI and control-plane contract, while using cloud-native execution services in each provider.

## Design principles

1. **Shared UX, native runtime**. UI, run schema, HITL semantics, history, and RBAC are shared. Agent/runtime/orchestration/storage services are provider-native.
2. **Provider-native execution.** Provider adapters perform real SDK/API calls. Missing configuration returns explicit errors.
3. **Strict env config**. All provider selection, endpoints, IDs, ARNs, secrets, and feature flags come from `.env`.
4. **Free-tier-first**. Default to free/always-free/consumption tiers for dev; document paid components and guardrails.
5. **Canonical workflow contract**. Workflow definitions have provider artifacts, but normalized run/graph/HITL state is common.

## Control plane

Shared FastAPI service (`app/backend`) exposes provider-neutral endpoints:

- `GET /api/config/public` - UI config, active provider, flows, agents.
- `GET /api/flows` / `GET /api/flows/{id}/graph` - canonical catalog and graph.
- `POST /api/agents/{id}/chat` - direct agent chat through active provider adapter.
- `POST /api/flows/{id}/run` - start workflow run.
- `GET /api/flows/runs`, `GET /api/flows/runs/{id}` - history and run detail.
- `POST /api/flows/runs/{id}/hitl` - HITL approve/reject/reroute.
- `POST /api/catalog/sync` - sync agents/workflows from active provider (legacy `/api/sync/azure` alias kept).
- `GET /api/me`, ACL/admin endpoints - Keycloak-backed app roles + agent ACL.

## Provider adapter contract

`app/backend/providers/base.py` defines:

- `name`: `azure|aws|gcp`
- `validate_config()`: required env keys.
- `list_agents()` / `sync_catalog()`: discover agents/workflows.
- `invoke_agent(...)`: real agent execution; returns normalized response/trace/tools/usage/guardrails.
- `trigger_workflow(...)`: starts provider-native orchestration (Logic Apps/Step Functions/Cloud Workflows).
- `get_run_status(...)`: optional provider run status enrichment.
- `tool_health()` / capabilities metadata.

## Canonical run model

A run contains:

- identity: `id`, `flowId`, `provider`, `correlationId`, `userOid`
- input: `message`, path hint, HITL reviewer policy
- status: `Running|Waiting_HITL|Succeeded|Failed|Cancelled|Paused`
- graph: `nodes[]`, `edges[]`, node statuses/timestamps/input/output/tools/trace/guardrails
- HITL: callback/decision/audit fields
- provider refs: execution ARN/id/trigger response

## Workflow semantics

Canonical flows:

1. **multi-agent-flow** - triage, parallel repo+sec or finops path, HITL, synthesize.
2. **security-incident-flow** - triage, parallel sec+repo, HITL, remediation synthesis.
3. **finops-approval-flow** - triage, finops estimate, HITL budget approval, synthesis.

Provider artifacts:

- Azure: `cloud/azure/workflows/logic-app-standard/*/workflow.json`
- AWS: `cloud/aws/workflows/step-functions/*.asl.json`
- GCP: `cloud/gcp/workflows/cloud-workflows/*.yaml`

## State & telemetry

- Control plane stores normalized run/checkpoint/learning history in configured provider store (Cosmos/DynamoDB/Firestore) or local `.data` fallback for dev.
- Provider traces/logs remain in native systems (App Insights/CloudWatch/Cloud Logging) and are linked by correlation/run IDs.

## Security

- User auth: Keycloak OIDC JWT; app roles `App.Admin`/`App.User`.
- Agent ACL: in-app role matrix, enforced before provider invocation.
- Service auth: managed/workload identity preferred; API keys/secrets only from env/secret stores.
- Gateway/policy: APIM / API Gateway / GCP API Gateway+IAM policies enforce JWT/rate/authz at edge where deployed.

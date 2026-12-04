# AWS BOM - Free/Low-Cost First

| Component | Dev choice | Free/low-cost note | Paid risk | Control |
|---|---:|---|---|---|
| Bedrock Converse / Agents | `nvidia.nemotron-nano-9b-v2`, low token limits | Pay-per-use; no always-free model tier | Token spend | Set budgets and small `maxTokens`; use Bedrock guardrails |
| Step Functions | **Standard** workflows for HITL/callback patterns (not Express) | **4,000 state transitions/month free tier** in eligible accounts; deployed state machines own execution and skip the local orchestrator | High transition counts | Keep flows small and avoid tight polling loops; local runs stay in-app |
| Lambda / tool adapters | On-demand (`agent-flow-agent-tools-<env>`) | **Free tier**: 1M invocations + 400k GB-s/mo | Invocation + duration + retention | Timeouts, memory caps (256 MB default); enable X-Ray only in dev |
| DynamoDB | On-demand tables, PK `id`, TTL on `expiresAt` (default 30 days via `AWS_DYNAMODB_TTL_DAYS`) | **Free-tier eligible**: 25 GB storage, 200 RCU/WCU/day; on-demand avoids idle capacity | Read/write spikes / long retention | TTL, on-demand, budget alarms; purge `expiresAt` after use |
| Secrets Manager / SSM | SSM Parameter Store standard where possible | SSM standard params free; Secrets Manager per secret/month | Secret sprawl | Consolidate secrets, prefer SSM for simple values; avoid committing plaintext |
| CloudWatch Logs | Short retention (default 30 days) | Basic ingestion/storage costs | Log volume | Retention, log levels, sampling; use structured logging, avoid PII in logs |

## Cost controls

- Use Bedrock model with lowest suitable cost; cap `maxTokens` (adapter defaults to 1024).
- Without `AWS_SFN_STATE_MACHINE_ARNS`, local in-app orchestration is used; with ARNs configured, **Standard Step Functions own execution and the local orchestrator is skipped** (no duplicate agent calls).
- Use DynamoDB on-demand and set CloudWatch log retention.
- TTL default 30 days; adjust `AWS_DYNAMODB_TTL_DAYS` to balance cost vs. history retention.

## Deployed resources (from `cloud/aws/scripts/deploy-lambda-sfn.sh`)

- **Lambda**: `agent-flow-agent-tools-<env>`, Python 3.12, 256 MB, 180s timeout
- **Step Functions**: 3 Standard state machines (`multi-agent-flow`, `security-incident-flow`, `finops-approval-flow`)
- **IAM roles**: `agent-flow-lambda-<env>`, `agent-flow-stepfunctions-<env>`
- **DynamoDB tables**: `agentflow-runs`, `agentflow-checkpoints`, `agentflow-learnings` (on-demand + TTL)

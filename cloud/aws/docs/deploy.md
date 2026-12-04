# AWS Deploy (real resources)

No simulation. The scripts create real AWS resources in the account selected by `.env` (`AWS_PROFILE=<profile>` locally).

## Commands

```bash
cloud/aws/scripts/provision-free-tier.sh   # DynamoDB on-demand tables + TTL
cloud/aws/scripts/deploy-lambda-sfn.sh     # IAM roles + Lambda + 3 Standard state machines
cloud/aws/scripts/validate.sh              # env + structural checks
```

## What gets deployed

- IAM roles `agent-flow-lambda-<env>` and `agent-flow-stepfunctions-<env>`.
- Lambda `agent-flow-agent-tools-<env>` with packaged agent definitions, Bedrock model from `.env`, and DynamoDB table names from `.env`.
- Three Standard state machines:
  - `agent-flow-multi-agent-flow-<env>`
  - `agent-flow-security-incident-flow-<env>`
  - `agent-flow-finops-approval-flow-<env>`

The deploy script validates each ASL with `stepfunctions:ValidateStateMachineDefinition`, then creates or updates the state machine, and writes the ARNs back to `.env` / `.env.example`.

## Runtime contract

- `POST /api/flows/{flow_id}/run` starts the matching state machine when `AWS_SFN_STATE_MACHINE_ARNS` is configured.
- `providerRun.delegated=true` means the AWS step function owns execution; local agent orchestration is skipped.
- Lambda writes canonical node IDs/status to `agentflow-runs` / `agentflow-checkpoints`.
- HITL stores a Step Functions task token in DynamoDB; `POST /api/flows/{run_id}/approve` calls `SendTaskSuccess` or `SendTaskFailure`.
- No public HTTPS `CONTROL_PLANE_URL` or EventBridge connection is required for AWS workflows.

## Free-tier posture

- DynamoDB: on-demand + TTL (`AWS_DYNAMODB_TTL_DAYS`, default 30).
- Step Functions: Standard only (HITL callbacks unsupported by Express).
- Lambda: on-demand, 256 MB, 180s timeout.
- Bedrock: pay-per-use Nemotron; quota throttling may require a wait or increase.

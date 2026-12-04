# AWS Deployment

## Deployment units

- Shared UI/API/agents/catalog in the repo root. The FastAPI control plane can run locally or on ECS/Fargate, App Runner, EC2, or another container runtime.
- `cloud/aws/lambda/agent-tools/handler.py`: one real tool Lambda that calls Bedrock Converse and writes run/node state to DynamoDB.
- `cloud/aws/workflows/step-functions/*.asl.json`: three Standard state machines that invoke the Lambda (including `waitForTaskToken` for HITL).

## One-command AWS deploy

With `CLOUD_PROVIDER=aws`, `AWS_PROFILE=<profile>`, and `.env` configured:

```bash
cloud/aws/scripts/provision-free-tier.sh   # DynamoDB tables + TTL
cloud/aws/scripts/deploy-lambda-sfn.sh     # IAM roles + Lambda + 3 Standard state machines
python scripts/common/validate-env.py
```

`deploy-lambda-sfn.sh` is idempotent and writes the resulting state machine ARNs and Lambda function name/ARN back to `.env` and `.env.example`.

## What the deploy creates

1. **IAM roles**
   - `agent-flow-lambda-<env>`: CloudWatch Logs, Bedrock `InvokeModel`, DynamoDB read/write.
   - `agent-flow-stepfunctions-<env>`: `lambda:InvokeFunction` and Step Functions log delivery.
2. **Lambda**
   - `agent-flow-agent-tools-<env>`, Python 3.12, 256 MB, 180s timeout.
   - Loads agent instructions from the packaged `agents/definitions/*.yaml`.
   - Calls Bedrock Converse with `BEDROCK_MODEL_ID` from `.env`.
   - Writes run/checkpoint state to the DynamoDB tables from `.env` with TTL.
3. **Step Functions**
   - Three **Standard** state machines (not Express): `agent-flow-<flow-id>-<env>`.
   - Lambda task states mirror the canonical Azure Logic Apps node IDs and branches.
   - HITL uses `arn:aws:states:::lambda:invoke.waitForTaskToken`; the Lambda stores the token in DynamoDB, and `POST /api/flows/{run_id}/approve` calls `SendTaskSuccess`/`SendTaskFailure`.

## Running behavior

- With `AWS_SFN_STATE_MACHINE_ARNS` populated, `POST /api/flows/{flow_id}/run` starts a Step Functions execution and returns `providerRun.delegated=true`.
- The local in-app orchestrator is skipped for delegated runs, so agents are not invoked twice.
- The UI polls `/api/flows/runs/{run_id}`; for delegated runs it re-reads the Lambda-written DynamoDB state.
- Without configured ARNs, local execution remains the free fallback.

## Console visibility

Deployments are visible in the AWS console:

- Lambda → `agent-flow-agent-tools-<env>`
- Step Functions → State machines → `agent-flow-multi-agent-flow-<env>`, `agent-flow-security-incident-flow-<env>`, `agent-flow-finops-approval-flow-<env>`
- Step Functions → Executions for each state machine
- DynamoDB → `agentflow-runs`, `agentflow-checkpoints`, `agentflow-learnings`

## Notes

- `CONTROL_PLANE_URL` is no longer required for AWS Step Functions. The Lambdas call Bedrock directly and persist state to DynamoDB.
- `/internal/*` endpoints are retained for compatibility/other providers and still need authz/network controls before public exposure.
- Bedrock is pay-per-use. Current dev model: `nvidia.nemotron-nano-9b-v2`; throttling may require quota wait/increase.

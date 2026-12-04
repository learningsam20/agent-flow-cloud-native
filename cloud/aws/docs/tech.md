# AWS Tech Stack

## Mapping

- **Agent runtime**: Amazon Bedrock Converse fallback (`AWS_BEDROCK_MODEL_ID`, e.g. `nvidia.nemotron-nano-9b-v2`). Also supports `AWS_BEDROCK_AGENT_ID` + `AWS_BEDROCK_AGENT_ALIAS_ID` for Agent pathway.
- **Orchestration**: Three **Standard** Step Functions state machines mapped by `AWS_SFN_STATE_MACHINE_ARNS`. They invoke the deployed tool Lambda via optimized Lambda integrations; HITL uses `.waitForTaskToken`.
- **Tools**: `cloud/aws/lambda/agent-tools/handler.py` is deployed as `agent-flow-agent-tools-<env>`. It calls Bedrock Converse, reads agent instructions from packaged `agents/definitions/*.yaml`, and writes run/node/checkpoint state to DynamoDB. No public control-plane URL or EventBridge connection is required.
- **State**: DynamoDB tables for runs/checkpoints/learnings (`AWS_DYNAMODB_TABLE_*`), created on-demand with TTL on `expiresAt` via `cloud/aws/scripts/provision-free-tier.sh`. This is durable run/history state, not model memory; local runs use the local JSON file when DynamoDB is unavailable. The API uses the AWS default credential chain (IRSA/ECS task role/instance profile, `aws configure`, or `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY`).
- **Secrets**: Secrets Manager/SSM Parameter Store. Any env value prefixed with `secretsmanager://`, `aws-sm://` (optional `#jsonKey`) or `ssm://`, `aws-ssm://` is resolved at runtime by the API.
- **Observability**: CloudWatch Logs/X-Ray.

## Architecture diagram (Mermaid)

```mermaid
flowchart TD
    subgraph UI["UI Layer\nhttp://localhost:5748"]
        direction TB
        UI -->|API calls| AP["FastAPI Control Plane\nhttp://localhost:5749"]
    end
    subgraph AWS["AWS Stack\n<aws-region>, account <aws-account-id>"]
        direction TB
        AP -->|trigger_workflow()| SFN["Step Functions\n3 Standard state machines"]
        SFN -->|Lambda task states| LAMBDA["Lambda\nagent-flow-agent-tools-dev"]
        LAMBDA -->|Bedrock Converse| BEDROCK["Bedrock Runtime\nnvidia.nemotron-nano-9b-v2"]
        LAMBDA -->|DynamoDB r/w| DD["DynamoDB\nagentflow-runs / checkpoints / learnings"]
        SFN -->|HITL task token| TF["Task Token\n$.Task.Token"]
    end
    style UI fill:#f9f9f9,stroke:#333,stroke-width:1px
    style AWS fill:#e8f5e9,stroke:#333,stroke-width:1px
    style LAMBDA fill:#bbdefb,stroke:#333,stroke-width:1px
```

## Runtime flow (numbered)

1. **Shared UI** calls shared FastAPI control plane (`http://localhost:5749`).
2. **Control plane** validates Keycloak JWT + ACL, determines provider from `.env CLOUD_PROVIDER`.
3. **AWS adapter** (`aws_adapter.trigger_workflow()`):
   - Reads `AWS_SFN_STATE_MACHINE_ARNS` from env.
   - If ARNs exist → `StepFunctions.start_execution()` → state machine owns execution; local orchestrator is skipped.
   - If no ARNs → returns `None`; UI falls back to in-app orchestrator.
4. **Step Functions** invoke the **Lambda** via `arn:aws:states:::lambda:include` (optimized task state).
5. **Lambda** calls **Bedrock Converse** (`nvidia.nemotron-nano-9b-v2`) → returns agent reply.
6. **Lambda** writes **run/node/checkpoint state** to **DynamoDB** (on-demand, TTL `expiresAt`).
7. **HITL**: Step Functions uses `arn:aws:states:::lambda:invoke.waitForTaskToken`; human decision via `POST /api/flows/{run_id}/approve` → `SendTaskSuccess`/`SendTaskFailure`.
8. **UI polls** `/api/flows/runs/{run_id}`; for delegated runs it re-reads the Lambda-written DynamoDB state.

## Required env

`AWS_REGION`, Bedrock target (`AWS_BEDROCK_AGENT_ID` + `AWS_BEDROCK_AGENT_ALIAS_ID` or `AWS_BEDROCK_MODEL_ID`), DynamoDB table names, and optionally `AWS_SFN_STATE_MACHINE_ARNS` for deployed workflow triggers. `cloud/aws/scripts/deploy-lambda-sfn.sh` populates the Lambda and state machine ARNs.

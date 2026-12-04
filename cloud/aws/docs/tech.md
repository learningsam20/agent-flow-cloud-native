# AWS Tech Stack

## Mapping

- **Agent runtime**: Amazon Bedrock Converse (`AWS_BEDROCK_MODEL_ID`, for example `nvidia.nemotron-nano-9b-v2`). Bedrock Agents are supported through `AWS_BEDROCK_AGENT_ID` and `AWS_BEDROCK_AGENT_ALIAS_ID`.
- **Orchestration**: three Standard Step Functions state machines mapped by `AWS_SFN_STATE_MACHINE_ARNS`. They invoke the deployed tool Lambda through optimized Lambda integrations; HITL uses `waitForTaskToken`.
- **Tools**: `cloud/aws/lambda/agent-tools/handler.py` is deployed as `agent-flow-agent-tools-<env>`. It calls Bedrock Converse, loads agent instructions from the packaged `agents/definitions/*.yaml`, and writes run, node, and checkpoint state to DynamoDB. No public control-plane URL or EventBridge connection is required.
- **State**: DynamoDB tables for runs, checkpoints, and learnings (`AWS_DYNAMODB_TABLE_*`), provisioned on-demand with TTL on `expiresAt` by `cloud/aws/scripts/provision-free-tier.sh`. This is durable run history, not model memory; local runs use the local JSON store when DynamoDB is unavailable. The API uses the AWS default credential chain (IRSA, ECS task role, instance profile, `aws configure`, or `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`).
- **Secrets**: Secrets Manager or SSM Parameter Store. Values prefixed with `secretsmanager://`, `aws-sm://` (optional `#jsonKey`), `ssm://`, or `aws-ssm://` are resolved at runtime.
- **Observability**: CloudWatch Logs, Metrics, and X-Ray.

## Architecture

```mermaid
flowchart TD
    subgraph Client["Client"]
        Browser["Browser UI<br/>localhost:5748"]
    end
    subgraph Control["Shared control plane"]
        API["FastAPI<br/>localhost:5749"]
    end
    subgraph AWS["AWS"]
        SFN["Step Functions<br/>Standard state machines"]
        Lambda["Lambda<br/>agent tool handler"]
        Bedrock["Bedrock Converse<br/>Nemotron"]
        DDB["DynamoDB<br/>runs / checkpoints / learnings"]
        Token["HITL task token"]
    end
    Browser -->|API calls| API
    API -->|trigger workflow| SFN
    SFN -->|invoke| Lambda
    Lambda -->|Converse| Bedrock
    Lambda -->|read/write| DDB
    SFN -->|wait for callback| Token
    style Client fill:#f9f9f9,stroke:#333,stroke-width:1px
    style Control fill:#f9f9f9,stroke:#333,stroke-width:1px
    style AWS fill:#e8f5e9,stroke:#333,stroke-width:1px
    style Lambda fill:#bbdefb,stroke:#333,stroke-width:1px
```

## Runtime flow

1. The shared UI calls the FastAPI control plane at `http://localhost:5749`.
2. The control plane validates the Keycloak JWT and ACL, then selects the provider from `CLOUD_PROVIDER`.
3. The AWS adapter (`trigger_workflow()`):
   - Reads `AWS_SFN_STATE_MACHINE_ARNS` from the environment.
   - Calls `StepFunctions.start_execution()` when ARNs are configured; the state machine owns execution and the local orchestrator is skipped.
   - Returns `None` when no ARNs are configured; the UI falls back to the in-app orchestrator.
4. Step Functions invokes the Lambda through `arn:aws:states:::lambda:include`.
5. The Lambda calls Bedrock Converse (`nvidia.nemotron-nano-9b-v2`) and returns the agent reply.
6. The Lambda writes run, node, and checkpoint state to DynamoDB (on-demand, TTL `expiresAt`).
7. HITL uses `arn:aws:states:::lambda:invoke.waitForTaskToken`; `POST /api/flows/{run_id}/approve` calls `SendTaskSuccess` or `SendTaskFailure`.
8. The UI polls `/api/flows/runs/{run_id}` and, for delegated runs, reads the Lambda-written DynamoDB state.

## Required env

- `AWS_REGION`
- Bedrock target: `AWS_BEDROCK_MODEL_ID`, or `AWS_BEDROCK_AGENT_ID` with `AWS_BEDROCK_AGENT_ALIAS_ID`
- `AWS_DYNAMODB_TABLE_RUNS`, `AWS_DYNAMODB_TABLE_CHECKPOINTS`, `AWS_DYNAMODB_TABLE_LEARNINGS`
- `AWS_SFN_STATE_MACHINE_ARNS` (optional; required for delegated workflow execution)
- `AWS_LAMBDA_AGENT_FUNCTION` and `AWS_LAMBDA_AGENT_FUNCTION_ARN` (written by `cloud/aws/scripts/deploy-lambda-sfn.sh`)
- AWS credentials through the default credential chain or `AWS_PROFILE`

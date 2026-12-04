# AWS Infrastructure

The AWS stack is deployed by idempotent scripts from the repo root:

```bash
cloud/aws/scripts/provision-free-tier.sh
cloud/aws/scripts/deploy-lambda-sfn.sh
```

## Resources

- **DynamoDB**: three on-demand tables (`agentflow-runs`, `agentflow-checkpoints`, `agentflow-learnings`) with partition key `id` and TTL on `expiresAt`.
- **Lambda**: `agent-flow-agent-tools-<env>` calls Bedrock Converse and writes run/node state back to DynamoDB. Source: `cloud/aws/lambda/agent-tools/handler.py`; agent prompts: `agents/definitions/*.yaml`.
- **Step Functions**: three Standard state machines defined in `cloud/aws/workflows/step-functions/*.asl.json`. They invoke the Lambda, including a callback task token for HITL.
- **IAM**: least-privilege roles for the Lambda and Step Functions execution.

## Why no Terraform yet

The current scripts use boto3 with the same AWS profile as the app and are idempotent, so local dev and this account can deploy without Terraform state. For production, port the same resources to Terraform/CDK and keep the ASL/env contract unchanged.

## Env outputs

`deploy-lambda-sfn.sh` writes to root `.env` and `.env.example`:

- `AWS_SFN_STATE_MACHINE_ARNS`
- `AWS_LAMBDA_AGENT_FUNCTION`
- `AWS_LAMBDA_AGENT_FUNCTION_ARN`

Bedrock target and DynamoDB table names come from `.env` before deployment.

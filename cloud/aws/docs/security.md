# AWS Security

## Identity

- **Control plane to AWS**: use the AWS default credential chain. Prefer IAM roles (IRSA/ECS task role/instance profile) over long-lived access keys. Only set `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` for local development when role-based auth is unavailable.
- **Secrets**: store sensitive config in Secrets Manager or SSM Parameter Store and reference via `secretsmanager://...[#jsonKey]` or `ssm://...` in env. Do not commit secrets.

## Data / state

- DynamoDB tables hold run/checkpoint/learning records; enable encryption at rest (default) and least-privilege IAM.
- CloudWatch logs may contain operational metadata; configure retention and access controls.

## Network / deployed orchestration

- AWS Step Functions now invokes the tool Lambda directly; no public HTTPS control-plane endpoint or EventBridge connection is needed for workflow execution.
- `/internal/*` endpoints remain for compatibility/other providers. If the control plane is exposed publicly, secure them with authn/authz and network controls before production.
- The Lambda role is limited to Bedrock invoke, the three DynamoDB tables, and CloudWatch Logs; the Step Functions role is limited to invoking that Lambda and log delivery.

## Bedrock

- Limit IAM to only required `bedrock:InvokeModel`, `bedrock:InvokeAgent`, `bedrock:List*` actions and model/agent resources. Enable guardrails via `AWS_BEDROCK_GUARDRAIL_ID`/`AWS_BEDROCK_GUARDRAIL_VERSION` when needed.

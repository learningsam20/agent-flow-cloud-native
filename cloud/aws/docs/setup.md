# AWS Setup

## 1) Local prerequisites

- Python 3.11+
- AWS credentials via environment variables, shared config/profile (avoiding empty `AWS_PROFILE`), SSO, or an attached role.
- Optional: AWS CLI for provisioning.

## 2) Configure `.env`

Copy `.env.example` → `.env`, set:

- `CLOUD_PROVIDER=aws`
- `AWS_REGION` (and optionally `AWS_BEDROCK_REGION` if Bedrock is in another region)
- Bedrock: either `AWS_BEDROCK_MODEL_ID` for Converse, or `AWS_BEDROCK_AGENT_ID` + `AWS_BEDROCK_AGENT_ALIAS_ID`
- DynamoDB: `AWS_DYNAMODB_TABLE_RUNS`, `AWS_DYNAMODB_TABLE_CHECKPOINTS`, `AWS_DYNAMODB_TABLE_LEARNINGS` (provision free-tier-friendly tables with `cloud/aws/scripts/provision-free-tier.sh`; TTL defaults to 30 days via `AWS_DYNAMODB_TTL_DAYS`)
- Optional: `AWS_SFN_STATE_MACHINE_ARNS` (populated by `cloud/aws/scripts/deploy-lambda-sfn.sh`; use **Standard** state machines for free-tier transitions; local runs need none), `AWS_CLOUDWATCH_LOG_GROUP`
- Secrets: set any `AWS_*` / other secrets as `secretsmanager://...` or `ssm://...` if you prefer not to store plaintext in `.env`

Validate:

```bash
python scripts/common/validate-env.py
```

## 3) Smoke / parity checks

```bash
cd app/backend
python -c "from providers import get_provider; print(get_provider().name, get_provider().validate_config())"
```

With AWS credentials and DynamoDB tables available, the API will use DynamoDB for history when `CLOUD_PROVIDER=aws` (see `HistoryStore`).

## 4) Deployed workflows (Lambda + Step Functions)

```bash
cloud/aws/scripts/provision-free-tier.sh
cloud/aws/scripts/deploy-lambda-sfn.sh
```

This deploys the tool Lambda and three Standard state machines, then writes `AWS_SFN_STATE_MACHINE_ARNS`, `AWS_LAMBDA_AGENT_FUNCTION`, and `AWS_LAMBDA_AGENT_FUNCTION_ARN` into `.env`. The state machines call Bedrock through the Lambda and write node state to DynamoDB; no public HTTPS control plane or EventBridge connection is required for AWS runs. See [Deployment](deployment.md).

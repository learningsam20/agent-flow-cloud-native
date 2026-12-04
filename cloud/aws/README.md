# AWS - Agent Flow

Provider-native implementation for Agent Flow on AWS.

## Best-fit services

| Capability | AWS service | Free/low-cost note |
|---|---|---|
| Agent runtime | Bedrock Agents / AgentCore runtime / Converse | Bedrock is pay-per-use; no always-free LLM |
| Orchestration | Step Functions | 4,000 state transitions/month free tier (12 months historically) / low-cost Standard |
| Tools | Lambda | 1M requests + 400k GB-s always free |
| API edge | API Gateway HTTP API / REST | HTTP API low cost; free tier limited by account age |
| State | DynamoDB | 25 GB + 25 RCU/WCU always free |
| Secrets | Secrets Manager / SSM Parameter Store | SSM standard params free; Secrets Manager per secret/month |
| Identity | IAM roles, Cognito/Workforce IdP federation via Keycloak | Prefer IAM roles; avoid long-lived keys |
| Observability | CloudWatch Logs/Metrics/X-Ray | always-free/basic allowances; control retention |

## Architecture diagram (from docs/images)

![AWS Workflow](docs/images/aws-flow.png)

## Docs

- [Tech stack](docs/tech.md)
- [BOM / free-tier checklist](docs/bom.md)
- [Deployment architecture](docs/deployment.md)
- [Security architecture](docs/security.md)
- [Setup](docs/setup.md)
- [Deploy commands](docs/deploy.md)

## Assets

- [Scripts](scripts/) - DynamoDB provisioning, Lambda + Step Functions deploy, validation.
- [Infrastructure](infra/) - AWS infra notes and deployment resources.
- [Lambda source](lambda/agent-tools/handler.py) - packaged tool handler.
- [Docs](docs/) - images and provider docs.

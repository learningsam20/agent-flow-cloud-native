# AWS — Agent Flow

Provider-native implementation of Agent Flow on Amazon Web Services. The shared UI and control plane live in `app/`; this folder owns AWS execution, infrastructure, and documentation.

## Best-fit services

| Capability | AWS service | Free/low-cost note |
|---|---|---|
| Agent runtime | Bedrock Agents / AgentCore runtime / Converse | Pay-per-use; no always-free model tier |
| Orchestration | Step Functions | Standard workflows; 4,000 state transitions/month free tier where eligible |
| Tools | Lambda | 1M requests and 400k GB-s always free |
| API edge | API Gateway HTTP API / REST | HTTP API is low cost; free-tier eligibility depends on account age |
| State | DynamoDB | 25 GB storage and 25 RCU/WCU always free |
| Secrets | Secrets Manager / SSM Parameter Store | SSM standard parameters are free; Secrets Manager is billed per secret/month |
| Identity | IAM roles, Cognito/Workforce IdP federation via Keycloak | IAM roles preferred; avoid long-lived keys |
| Observability | CloudWatch Logs/Metrics/X-Ray | Always-free/basic allowances; control retention |

## Architecture

![AWS workflow](docs/images/aws-flow.png)

## Docs

- [Tech stack](docs/tech.md)
- [BOM / free-tier checklist](docs/bom.md)
- [Deployment architecture](docs/deployment.md)
- [Security architecture](docs/security.md)
- [Setup](docs/setup.md)
- [Deploy commands](docs/deploy.md)
- [Project spec (Azure-first)](../../docs/spec.md)
- [Requirements](../../docs/requirements.md)

## Assets

- [Scripts](scripts/) — DynamoDB provisioning, Lambda and Step Functions deployment, and validation.
- [Infrastructure](infra/) — AWS infrastructure notes and deployment resources.
- [Workflows](workflows/) — Step Functions ASL definitions.
- [Tools](lambda/agent-tools/handler.py) — packaged Lambda tool handler.
- [Docs](docs/) — provider documentation and images.

## See also

- [Cloud index](../README.md)
- [Root README](../../README.md)

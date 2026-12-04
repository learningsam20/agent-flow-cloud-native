# Shared Security Model

## Identity

- **User identity**: Keycloak OIDC. Realm roles `App.Admin`, `App.User` required for app access.
- **Agent ACL**: in-app `Agent.*` roles stored in configured history store; enforced by control plane before agent/workflow operations.
- **Service identity**: prefer cloud-native workload identity (Azure MI, AWS IAM role, GCP service account/WIF). No static keys in code.

## Secrets and config

- `.env` is local-only and gitignored. `.env.example` documents names only.
- Production secrets should be stored in Key Vault/Secrets Manager/Secret Manager and injected at runtime.
- Trigger URLs, SAS tokens, webhook URLs, API keys, and credentials must never be hardcoded.

## Request path

1. User authenticates via Keycloak and receives JWT.
2. UI calls control plane with Bearer token.
3. Control plane validates JWT, checks app role and agent ACL.
4. Control plane invokes provider adapter using provider-native auth.
5. Provider edge/gateway enforces authz/rate/guardrails where configured.
6. Normalized traces and audit events are stored with correlation IDs.

## HITL safety

- HITL actions require authenticated user + reviewer/admin role.
- Decisions are immutable audit records.
- Reroute/restart must reference valid node IDs and preserve upstream state.

## Logging

- Log correlation IDs, run IDs, provider request IDs.
- Never log raw secrets, bearer tokens, SAS signatures, or private keys.

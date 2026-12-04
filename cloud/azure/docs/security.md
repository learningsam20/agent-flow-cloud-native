# Azure Security

## Identity and access

- User auth: Keycloak JWT; optional federation to Entra.
- App roles: `App.Admin`, `App.User`; agent roles `Agent.*` enforced in control plane.
- Azure service-to-service: Managed Identity / Workload Identity. Avoid keys where possible.

## Edge controls

- APIM `validate-jwt` against Keycloak/Entra JWKS.
- APIM policy enforces RBAC mapping and rate limits before Foundry/tool invocation.
- Function endpoints require user context headers/JWT as configured.

## Data protection

- Secrets in Key Vault; `.env` local only.
- Cosmos stores run/checkpoint/learning records; use RBAC/data-plane auth.
- App Insights logs exclude secrets/tokens; use correlation IDs.

## HITL and audit

- HITL decisions require reviewer/admin role.
- Persist decision, notes, approver oid, timestamp, correlation ID.
- Logic App callback URLs/SAS are treated as secrets and stored only in env/secret store.

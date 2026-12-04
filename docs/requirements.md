# Requirements

## Objective

Build a cloud-native agentic workflow platform with a single shared application and provider-native execution.

## Scope

- Supported providers: Azure, AWS, and GCP behind a common provider contract.
- Use provider-native services for orchestration, compute, state, identity, secrets, and observability.
- Prefer free, consumption, or low-cost tiers where available; document paid-risk components.

## Agents and discovery

- Define agents declaratively through skills, a managed harness, and MCP tools; do not implement custom agent loops.
- Build agents from `SKILL.md`, Foundry Toolboxes, and MCP servers.
- Discover skills, tools, and MCP endpoints dynamically from the provider registry or catalog; do not hardcode endpoints.
- Support parallel, sequential, and conditional agent/tool execution.
- Use open-source harnesses and skills where practical.
- Expose selected tools as functions and make them discoverable to agents.

## Security and access control

- Authenticate and authorize through provider-native identity (Entra ID, IAM, or IAM with Workload Identity).
- Enforce role-based access at the gateway and policy layer, not only in the UI.
- Restrict specific agents, skills, and MCP tools to specific roles.
- Store secrets in the provider secret manager (Key Vault, Secrets Manager/SSM, or Secret Manager).
- Enable guardrails and policies for every agent, including RBAC.
- Drive all configuration from `.env`; no hardcoded credentials or resource identifiers.

## Workflow

- Provide a canonical workflow: triage, specialist agents, human-in-the-loop gate, synthesis.
- Support pause, resume, cancel, and retry.
- Support restart from a specific node after failure.
- Render workflow stages, status, and outputs in the UI.
- Persist run history, checkpoints, and learnings per provider.

## Application

- Provide a sample web app that runs locally.
- Support login with multiple users and roles.
- Support direct agent chat and full workflow execution.
- Allow or deny execution based on the signed-in user.
- Show user-specific execution history with drill-down details.
- Render agent and workflow output in the app, including HITL approval.

## Infrastructure and configuration

- Provision and tear down resources through Terraform (and Helm where containerized workloads are used).
- Provide idempotent `provision`, `install`, `start`, `stop`, and `decommission` scripts.
- Use a consistent naming convention and tags aligned to the Agent Flow platform.
- Keep all runtime configuration in `.env`; commit only `.env.example`.

## Documentation

- Maintain provider landing READMEs with consistent sections.
- Maintain deployment, security, BOM, tech-stack, and setup documentation per provider.
- Keep architecture, security, and data-flow diagrams current.
- Document paid-risk components and cost controls in the BOM.

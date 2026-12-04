# Cloud Folders

Each cloud is self-contained under `cloud/<provider>/`. Every landing README uses the same sections: best-fit services, architecture, docs, and assets. Use the provider README as the authoritative entry point for setup, scripts, docs, and infrastructure.

| Cloud | README | Scripts | Docs | Infrastructure |
|---|---|---|---|---|
| Azure | [cloud/azure/README.md](azure/README.md) | [cloud/azure/scripts](azure/scripts) | [cloud/azure/docs](azure/docs) | [cloud/azure/infra](azure/infra) |
| AWS | [cloud/aws/README.md](aws/README.md) | [cloud/aws/scripts](aws/scripts) | [cloud/aws/docs](aws/docs) | [cloud/aws/infra](aws/infra) |
| GCP | [cloud/gcp/README.md](gcp/README.md) | [cloud/gcp/scripts](gcp/scripts) | [cloud/gcp/docs](gcp/docs) | [cloud/gcp/infra](gcp/infra) |

## What lives where

- **`cloud/<provider>/README.md`**: entry point for that provider.
- **`cloud/<provider>/scripts/`**: provider lifecycle and deployment scripts.
- **`cloud/<provider>/docs/`**: provider-specific documentation and images.
- **`cloud/<provider>/infra/`**: Terraform, Helm, Keycloak, APIM, and other IaC.
- **`cloud/<provider>/workflows/`**: provider-native workflow definitions (Logic Apps, Step Functions, Cloud Workflows).
- **`cloud/aws/lambda/`**: AWS Lambda tool source packaged by the deploy script.

Shared, provider-neutral code lives at the repository root:

- **`app/backend/`**: shared FastAPI control plane and provider adapters.
- **`app/frontend/`**: shared React UI.
- **`app/tests/`**: shared contract and smoke checks.
- **`agents/`**: shared agent definitions, skills, and registry.
- **`workflows/catalog.json`**: canonical, provider-neutral workflow catalog.
- **`scripts/common/`**: shared local lifecycle and validation scripts.
- **`docs/`**: generic platform docs.

> Refer to the README inside each cloud folder for that cloud's scripts, docs,
> and deployment steps. Do not run a cloud script from another provider's folder.

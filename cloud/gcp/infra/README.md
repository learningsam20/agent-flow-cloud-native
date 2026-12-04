# GCP Infra Scaffold (Free-tier first)

Landing zone for GCP IaC (Terraform). Control plane uses real GCP APIs/SDKs configured via `.env`.

## Suggested minimal dev stack

- **Cloud Workflows** for 3 canonical flows
- **Cloud Functions/Cloud Run** for tools (min instances 0)
- **Firestore** for runs/checkpoints/learnings
- **Secret Manager** for external secrets
- **Service account + IAM** least privilege
- **Vertex AI** model access (pay-per-use; pick small dev model)

## Env outputs

Populate root `.env`:

- `GCP_WORKFLOWS`
- `GCP_FIRESTORE_*`
- `GCP_CLOUD_FUNCTIONS_TOOL_BASE_URL` (if used)
- Vertex model/location/project

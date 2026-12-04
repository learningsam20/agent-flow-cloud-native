# GCP Security

- **User auth**: Keycloak JWT in control plane; optional federation with Workforce Identity.
- **Service auth**: prefer gcloud CLI ADC locally (`gcloud auth application-default login`) and Workload Identity / attached service accounts in GCP. Avoid downloaded long-lived service-account keys. `GCP_CREDENTIALS_FILE` is optional only for explicit dev/CI cases and must be outside repo and gitignored.
- **Secrets**: Secret Manager; env only contains secret references/IDs where possible.
- **Network**: Private Service Connect/VPC-SC for production; public endpoints only for dev.
- **Audit**: Cloud Audit Logs, Cloud Logging correlation IDs, HITL decision audit records. Configure `GCP_CLOUD_LOGGING_PROJECT`/`GCP_CLOUD_LOGGING_URL` for observability links.

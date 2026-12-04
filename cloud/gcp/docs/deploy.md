# GCP Deploy (manual, real resources)

No simulation. Create real GCP resources and wire env vars:

1. **APIs**: enable Vertex AI, Workflows, Workflow Executions, Firestore, Secret Manager, Logging.
2. **Service account**: least privilege for Vertex predict, Workflows execute, Firestore read/write, logging.
3. **Firestore**: collections from `.env` (`GCP_FIRESTORE_*`), native mode.
4. **Cloud Workflows**: deploy YAML from `cloud/gcp/workflows/cloud-workflows/*.yaml`; set `GCP_WORKFLOWS` JSON map.
5. **Vertex**: set `GCP_PROJECT_ID`, `GCP_LOCATION`, `GCP_VERTEX_MODEL`.
6. **.env**: set `CLOUD_PROVIDER=gcp`; run `cloud/gcp/scripts/validate.sh`.

Use budget alerts and min-instances 0 for serverless components.

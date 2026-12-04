# GCP Deployment

## Deployment units

- Shared UI/API/agents/catalog.
- GCP artifacts: `cloud/gcp/workflows/cloud-workflows/*.yaml`, `cloud/gcp/infra` scaffold.

## Recommended dev deployment

1. Enable APIs: Vertex AI, Workflows, Workflow Executions, Firestore, Secret Manager, Cloud Functions/Run, Logging.
2. Authenticate locally with gcloud CLI/ADC: `gcloud auth login && gcloud auth application-default login`. For deployed runtimes, use attached service account / Workload Identity with least privilege.
3. Deploy tool functions and workflow definitions.
4. Create Firestore collections/indexes as needed.
5. Configure `.env` with `CLOUD_PROVIDER=gcp`, project/location/model, workflow map, and optional `GCP_CLOUD_LOGGING_PROJECT`/`GCP_CLOUD_LOGGING_URL`.
6. Run shared control plane and webapp.

## Diagram

```mermaid
flowchart LR
  U[User Browser] --> W[Shared Web App]
  W --> A[Shared FastAPI Control Plane]
  A --> KC[Keycloak OIDC]
  A --> V[Vertex AI / Agent Engine]
  A --> CWf[Cloud Workflows]
  CWf --> CF[Cloud Functions/Run Tools]
  A --> FS[(Firestore)]
  A --> CL[Cloud Logging/Trace]
  CF --> SM[Secret Manager]
```

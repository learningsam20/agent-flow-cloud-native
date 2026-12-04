# GCP Tech Stack

## Mapping

- **Agent runtime**: Vertex AI generateContent (real REST with ADC token) and Agent Engine/ADK extension points via env-configured IDs.
- **Orchestration**: Cloud Workflows definitions in `cloud/gcp/workflows/cloud-workflows`. Free tier/low per step; good for lightweight orchestration.
- **Tools**: Cloud Functions/Cloud Run endpoints or MCP servers.
- **State**: Firestore collections for runs/checkpoints/learnings. Spark/Quota mode free; pay-per-use at scale.
- **Secrets**: Secret Manager. Low cost per version/access; consolidate config.
- **Observability**: Cloud Logging, Cloud Trace, Cloud Monitoring. Free ingestion/allocation limits.

## Architecture diagram (Mermaid)

```mermaid
flowchart TD
    subgraph UI["UI Layer\nhttp://localhost:5748"]
        direction TB
        UI -->|API calls| AP["FastAPI Control Plane\nhttp://localhost:5749"]
    end
    subgraph GC["GCP Stack\nproject <gcp-project-id>, <gcp-location>"]
        direction TB
        AP -->|trigger_workflow()| CW["Cloud Workflows\n3 canonical workflows"]
        CW -->|HTTP call| CF["Cloud Functions/Run\ntool handler"]
        CF -->|Vertex AI| VI["Vertex AI\nmodel endpoint (Gemini/low-quota)"]
        CF -->|Firestore r/w| FS["Firestore\nruns/checkpoints/learnings"]
        CW -->|task token| MT["Manual task\napproval callback"]
    end
    style UI fill:#f9f9f9,stroke:#333,stroke-width:1px
    style GC fill:#e8f5e9,stroke:#333,stroke-width:1px
    style CF fill:#bbdefb,stroke:#333,stroke-width:1px
```

## Runtime flow (numbered)

1. **UI** sends request to shared FastAPI control plane (`http://localhost:5749`).
2. **FastAPI** validates Keycloak JWT + agent ACL, determines provider from `.env CLOUD_PROVIDER`.
3. **GCP adapter** (`trigger_workflow()`):
   - Reads `GCP_WORKFLOWS` JSON map from env.
   - If workflow names exist → starts Cloud Workflow execution; local orchestrator is skipped.
   - If no config → returns `None`; UI falls back to in-app orchestrator.
4. **Cloud Workflows** invoke **Cloud Functions/Run** (tool handler).
5. **Functions** call **Vertex AI** model endpoint via ADC (`google.auth.default()`).
6. **Functions** write **Firestore** (runs/checkpoints/learnings).
7. **HITL**: Cloud Workflows uses callback task token; human decision via approved endpoint.
8. **UI polls** `/api/flows/runs/{run_id}`; for delegated runs it re-reads the Firestore state.

## Required env

`GCP_PROJECT_ID`, `GCP_LOCATION`, `GCP_VERTEX_MODEL`. Auth uses gcloud CLI/ADC by default (`gcloud auth application-default login`); `GCP_CREDENTIALS_FILE` is optional. For workflow trigger: `GCP_WORKFLOWS` JSON map or workflow name convention. For observability links: `GCP_CLOUD_LOGGING_PROJECT`, optional `GCP_CLOUD_LOGGING_URL`.

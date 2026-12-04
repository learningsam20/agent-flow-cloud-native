# GCP Tech Stack

## Mapping

- **Agent runtime**: Vertex AI `generateContent` over REST with an ADC token, plus Agent Engine/ADK extension points configured through environment IDs.
- **Orchestration**: Cloud Workflows definitions in `cloud/gcp/workflows/cloud-workflows`; free tier or low per-step cost, suited to lightweight orchestration.
- **Tools**: Cloud Functions or Cloud Run endpoints, or MCP servers.
- **State**: Firestore collections for runs, checkpoints, and learnings. Free quota in Spark mode; pay-per-use at scale.
- **Secrets**: Secret Manager. Consolidate configuration to limit version and access costs.
- **Observability**: Cloud Logging, Cloud Trace, and Cloud Monitoring within free ingestion and allocation limits.

## Architecture

```mermaid
flowchart TD
    subgraph Client["Client"]
        Browser["Browser UI<br/>localhost:5748"]
    end
    subgraph Control["Shared control plane"]
        API["FastAPI<br/>localhost:5749"]
    end
    subgraph GC["GCP"]
        CW["Cloud Workflows<br/>canonical workflows"]
        Func["Cloud Functions / Run<br/>tool handler"]
        Vertex["Vertex AI<br/>model endpoint"]
        Firestore["Firestore<br/>runs / checkpoints / learnings"]
        Callback["Manual approval callback"]
    end
    Browser -->|API calls| API
    API -->|trigger workflow| CW
    CW -->|HTTP call| Func
    Func -->|generate content| Vertex
    Func -->|read/write| Firestore
    CW -->|wait for callback| Callback
    style Client fill:#f9f9f9,stroke:#333,stroke-width:1px
    style Control fill:#f9f9f9,stroke:#333,stroke-width:1px
    style GC fill:#e8f5e9,stroke:#333,stroke-width:1px
    style Func fill:#bbdefb,stroke:#333,stroke-width:1px
```

## Runtime flow

1. The UI calls the shared FastAPI control plane at `http://localhost:5749`.
2. FastAPI validates the Keycloak JWT and agent ACL, then selects the provider from `CLOUD_PROVIDER`.
3. The GCP adapter (`trigger_workflow()`):
   - Reads the `GCP_WORKFLOWS` JSON map from the environment.
   - Starts the Cloud Workflow execution when workflow names are configured; the local orchestrator is skipped.
   - Returns `None` when unconfigured; the UI falls back to the in-app orchestrator.
4. Cloud Workflows invokes Cloud Functions or Cloud Run (tool handler).
5. Functions call the Vertex AI model endpoint through ADC (`google.auth.default()`).
6. Functions write run, checkpoint, and learning state to Firestore.
7. HITL uses a Cloud Workflows callback task token; the decision is recorded through the approval endpoint.
8. The UI polls `/api/flows/runs/{run_id}` and, for delegated runs, reads the Firestore state.

## Required env

- `GCP_PROJECT_ID`
- `GCP_LOCATION`, `GCP_VERTEX_LOCATION`
- `GCP_VERTEX_MODEL`
- `GCP_WORKFLOWS` (JSON map; required for delegated workflow execution)
- `GCP_FIRESTORE_RUNS_COLLECTION`, `GCP_FIRESTORE_CHECKPOINTS_COLLECTION`, `GCP_FIRESTORE_LEARNINGS_COLLECTION`
- Authentication through gcloud CLI/ADC (`gcloud auth application-default login`); `GCP_CREDENTIALS_FILE` is optional
- `GCP_CLOUD_LOGGING_PROJECT` and `GCP_CLOUD_LOGGING_URL` (optional observability links)

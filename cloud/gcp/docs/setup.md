# GCP Setup

## Prerequisites

- GCP project with billing enabled for Vertex AI/Workflows usage as needed.
- gcloud CLI installed and authenticated.
- Vertex AI, Workflows, Workflow Executions, Firestore (if used), and Logging APIs enabled.

## Authentication (preferred: gcloud CLI / ADC)

Use your logged-in gcloud CLI credentials via Application Default Credentials:

```bash
gcloud auth login
gcloud auth application-default login
gcloud config set project <your-project-id>
```

The app uses `google.auth.default()` and ADC. **Do not set `GCP_CREDENTIALS_FILE`** unless you intentionally need a service-account key file for dev/CI. Workload Identity / attached service accounts are preferred in deployed environments.

## Configure `.env`

Set `CLOUD_PROVIDER=gcp` and provide:

- `GCP_PROJECT_ID`
- `GCP_LOCATION` / `GCP_VERTEX_LOCATION`
- `GCP_VERTEX_MODEL` (e.g. `gemini-2.0-flash-001`)
- `GCP_WORKFLOWS` JSON map if triggering Cloud Workflows (optional; name convention fallback exists)
- `GCP_CLOUD_LOGGING_PROJECT` (optional; defaults to `GCP_PROJECT_ID` for observability references)
- `GCP_CLOUD_LOGGING_URL` (optional; console/share URL for quick access, e.g. `https://cloudlogging.app.goo.gl/V5Xw4EN9nfEW2rDT6`)

## Run locally

Use shared API/UI startup from root README. The GCP adapter makes real Vertex/Workflows/Firestore calls using ADC/gcloud credentials; missing config/permissions returns explicit errors.

"""GCP provider adapter - real GCP SDK/API integrations, env-configured, no simulation."""
from __future__ import annotations

import json
import os
from typing import Any

from google.api_core.client_options import ClientOptions
from google.cloud import workflows_v1
from google.cloud.workflows import executions_v1
from google.oauth2 import service_account
import google.auth
import google.auth.transport.requests
import httpx


def _json_env(name: str, default: Any):
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


class GcpProviderAdapter:
    name = "gcp"

    def _credentials(self):
        """Prefer gcloud CLI / Application Default Credentials.

        Resolution order:
        1) GCP_CREDENTIALS_FILE (optional explicit service-account file for dev/CI)
        2) google.auth.default() which uses ADC, including `gcloud auth application-default login`
           and attached service identities in GCP runtimes.
        """
        scopes = ["https://www.googleapis.com/auth/cloud-platform"]
        creds_file = (os.getenv("GCP_CREDENTIALS_FILE") or "").strip()
        if creds_file:
            return service_account.Credentials.from_service_account_file(creds_file, scopes=scopes)
        creds, project = google.auth.default(scopes=scopes)
        # If project wasn't explicitly configured, capture ADC project for convenience.
        if project and not os.getenv("GCP_PROJECT_ID"):
            os.environ["GCP_PROJECT_ID"] = project
        return creds

    def _project(self) -> str:
        return os.getenv("GCP_PROJECT_ID") or ""

    def _location(self) -> str:
        return os.getenv("GCP_LOCATION") or "us-central1"

    def _vertex_location(self) -> str:
        return os.getenv("GCP_VERTEX_LOCATION") or os.getenv("GCP_LOCATION") or "global"

    def validate_config(self) -> list[str]:
        missing = []
        if not self._project():
            missing.append("GCP_PROJECT_ID")
        if not os.getenv("GCP_VERTEX_MODEL"):
            missing.append("GCP_VERTEX_MODEL")
        # GCP_CREDENTIALS_FILE is optional; ADC/gcloud CLI is preferred.
        return missing

    def capabilities(self) -> dict[str, Any]:
        return {
            "provider": "gcp",
            "agentRuntime": "Vertex AI / Agent Engine (ADK-compatible)",
            "orchestration": "Cloud Workflows",
            "tools": "Cloud Functions / Cloud Run / MCP",
            "historyStore": "Firestore",
            "secrets": "Secret Manager",
            "observability": "Cloud Logging/Trace",
            "cloudLoggingUrl": os.getenv("GCP_CLOUD_LOGGING_URL") or None,
            "cloudLoggingProject": os.getenv("GCP_CLOUD_LOGGING_PROJECT") or self._project() or None,
            "auth": "gcloud-cli-adc",
            "sync": True,
        }

    async def list_agents(self) -> list[dict[str, Any]]:
        # Agent Engine discovery can be added when project uses reasoning engines; fallback to local defs.
        from pathlib import Path
        root = Path(__file__).resolve().parents[3]
        defs = root / "agents" / "definitions"
        agents = []
        if defs.exists():
            for p in sorted(defs.glob("*.yaml")):
                agents.append({"id": p.stem, "name": p.stem, "source": "local-definition"})
        return agents

    async def sync_catalog(self) -> dict[str, Any]:
        errors = []
        flows = []
        try:
            creds = self._credentials()
            client = workflows_v1.WorkflowsClient(credentials=creds)
            parent = f"projects/{self._project()}/locations/{self._location()}"
            for wf in client.list_workflows(request={"parent": parent}):
                flow_id = wf.name.split("/")[-1]
                flows.append({"id": flow_id, "name": wf.name.split("/")[-1], "source": "gcp-cloud-workflows", "workflowName": wf.name, "state": wf.state.name})
        except Exception as exc:
            errors.append(str(exc))
        result = {"provider": "gcp", "agents": await self.list_agents(), "flows": flows, "errors": errors, "syncedAt": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()}
        try:
            from catalog_sync import save_sync_cache
            save_sync_cache(result)
        except Exception:
            pass
        return result

    async def invoke_agent(self, *, agent_id: str, message: str, user: Any, correlation_id: str, session_id: str | None = None, previous_response_id: str | None = None, history: list[dict[str, Any]] | None = None, request: Any = None) -> dict[str, Any]:
        # Real Vertex AI generateContent call via REST with ADC token. No simulation.
        creds = self._credentials()
        auth_req = google.auth.transport.requests.Request()
        creds.refresh(auth_req)
        token = creds.token
        project = self._project()
        location = self._vertex_location()
        model = os.getenv("GCP_VERTEX_MODEL")
        if not model:
            raise RuntimeError("GCP_VERTEX_MODEL is required")
        # Global endpoint uses aiplatform.googleapis.com with locations/global in path.
        if location == "global":
            url = f"https://aiplatform.googleapis.com/v1/projects/{project}/locations/global/publishers/google/models/{model}:generateContent"
        else:
            url = f"https://{location}-aiplatform.googleapis.com/v1/projects/{project}/locations/{location}/publishers/google/models/{model}:generateContent"
        contents = []
        for h in (history or []):
            role = h.get("role")
            text = h.get("content")
            if role in ("user", "assistant") and text:
                contents.append({"role": "user" if role == "user" else "model", "parts": [{"text": str(text)}]})
        contents.append({"role": "user", "parts": [{"text": message}]})
        payload = {
            "contents": contents,
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1024, "thinkingConfig": {"thinkingBudget": 0}},
        }
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(url, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, json=payload)
        if resp.status_code >= 400:
            raise RuntimeError(f"Vertex generateContent failed: {resp.status_code} {resp.text[:500]}")
        data = resp.json()
        candidates = data.get("candidates") or []
        parts = (((candidates[0] or {}).get("content") or {}).get("parts") or []) if candidates else []
        text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        usage = data.get("usageMetadata") or {}
        return {
            "reply": text,
            "output_markdown": text,
            "provider": "gcp",
            "agent": agent_id,
            "sessionId": session_id or correlation_id,
            "model": {"deployment": model, "provider": "vertex-ai", "location": location},
            "usage": {
                "promptTokens": usage.get("promptTokenCount"),
                "completionTokens": usage.get("candidatesTokenCount"),
                "totalTokens": usage.get("totalTokenCount"),
            },
            "trace": [{"step": "vertex_generate_content", "status": "ok", "model": model, "location": location, "url": url}],
            "tools": [],
            "mcps": [],
            "skills": [],
        }

    async def trigger_workflow(self, *, flow_id: str, run: dict[str, Any], user: Any) -> dict[str, Any] | None:
        # Cloud Workflows calls back into /internal/* and therefore requires a public
        # HTTPS control plane. Local development uses the in-app orchestrator only;
        # creating a doomed execution against http://127.0.0.1 would just add noise.
        control_plane = (os.getenv("CONTROL_PLANE_URL") or "").strip()
        if not control_plane.startswith("https://"):
            return {
                "provider": "gcp",
                "skipped": True,
                "reason": "CONTROL_PLANE_URL is not public HTTPS; using the in-app orchestrator",
            }
        mapping = _json_env("GCP_WORKFLOWS", {})
        workflow = mapping.get(flow_id) if isinstance(mapping, dict) else None
        if not workflow:
            # convention: projects/{p}/locations/{l}/workflows/{flow_id}
            workflow = f"projects/{self._project()}/locations/{self._location()}/workflows/{flow_id}"
        creds = self._credentials()
        client = executions_v1.ExecutionsClient(credentials=creds)
        arg = json.dumps({
            "runId": run["id"], "flowId": flow_id, "message": run.get("message"), "userOid": user.oid,
            "roles": list(user.roles), "correlationId": run.get("correlationId"),
        })
        execution = executions_v1.Execution(argument=arg)
        resp = client.create_execution(parent=workflow, execution=execution)
        return {"provider": "gcp", "executionName": resp.name, "state": resp.state.name}

    async def get_run_status(self, *, run: dict[str, Any]) -> dict[str, Any] | None:
        name = ((run.get("providerRun") or {}).get("executionName"))
        if not name:
            return None
        creds = self._credentials()
        client = executions_v1.ExecutionsClient(credentials=creds)
        resp = client.get_execution(name=name)
        return {"provider": "gcp", "status": resp.state.name, "result": resp.result, "error": resp.error.context if resp.error else None, "executionName": name}

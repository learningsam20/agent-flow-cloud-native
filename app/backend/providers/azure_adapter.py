"""Azure provider adapter wrapping existing Foundry/Logic Apps/Cosmos integration."""
from __future__ import annotations

import os
from typing import Any

from providers.azure.azure_sync import list_known_agents, sync_from_azure, synced_trigger_url
from providers.azure.foundry_runtime import invoke_foundry_agent


class AzureProviderAdapter:
    name = "azure"

    def validate_config(self) -> list[str]:
        missing = []
        # Minimal for local control plane; real invoke requires Foundry endpoint.
        if not os.getenv("AZURE_FOUNDRY_PROJECT_ENDPOINT") and not os.getenv("FOUNDRY_PROJECT_ENDPOINT"):
            missing.append("AZURE_FOUNDRY_PROJECT_ENDPOINT|FOUNDRY_PROJECT_ENDPOINT")
        return missing

    def capabilities(self) -> dict[str, Any]:
        return {
            "provider": "azure",
            "agentRuntime": "Microsoft Foundry Prompt Agents",
            "orchestration": "Azure Logic Apps",
            "tools": "Azure Functions / MCP / APIM",
            "historyStore": "Cosmos DB",
            "secrets": "Key Vault / Managed Identity",
            "sync": True,
        }

    async def list_agents(self) -> list[dict[str, Any]]:
        return [{"id": a, "name": a, "source": "azure/local"} for a in list_known_agents()]

    async def sync_catalog(self) -> dict[str, Any]:
        result = sync_from_azure()
        try:
            from catalog_sync import save_sync_cache
            save_sync_cache({**result, "provider": "azure"})
        except Exception:
            pass
        return result

    async def invoke_agent(
        self,
        *,
        agent_id: str,
        message: str,
        user: Any,
        correlation_id: str,
        session_id: str | None = None,
        previous_response_id: str | None = None,
        history: list[dict[str, Any]] | None = None,
        request: Any = None,
    ) -> dict[str, Any]:
        body = await invoke_foundry_agent(
            agent_id,
            message,
            correlation_id=correlation_id,
            user_oid=user.oid,
            user_email=user.email or "",
            roles=list(user.roles),
            history=history or [],
            session_id=session_id,
            previous_response_id=previous_response_id,
        )
        body.setdefault("provider", self.name)
        return body

    async def trigger_workflow(self, *, flow_id: str, run: dict[str, Any], user: Any) -> dict[str, Any] | None:
        import httpx, json

        trigger = synced_trigger_url(flow_id)
        if not trigger:
            raw_map = os.getenv("AZURE_LOGIC_APP_TRIGGER_URLS") or os.getenv("LOGIC_APP_TRIGGER_URLS") or ""
            if raw_map:
                try:
                    mapping = json.loads(raw_map)
                    trigger = mapping.get(flow_id)
                except Exception:
                    trigger = None
        if not trigger:
            trigger = os.getenv(f"AZURE_LOGIC_APP_TRIGGER_URL_{flow_id.replace('-', '_').upper()}")
        if not trigger:
            trigger = os.getenv("AZURE_LOGIC_APP_TRIGGER_URL") or os.getenv("LOGIC_APP_TRIGGER_URL")
        if not trigger:
            return None
        headers = {
            "Content-Type": "application/json",
            "X-User-Id": user.oid,
            "X-User-Roles": ",".join(user.roles),
            "X-Correlation-Id": run.get("correlationId", ""),
        }
        if user.raw_token:
            headers["Authorization"] = f"Bearer {user.raw_token}"
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(trigger, json={
                "runId": run["id"], "userOid": user.oid, "roles": ",".join(user.roles),
                "message": run["message"], "correlationId": run.get("correlationId"),
                "path_hint": run.get("path"), "flowId": flow_id,
            }, headers=headers)
        try:
            body = resp.json() if resp.content else {}
        except Exception:
            body = {"raw": resp.text[:500]}
        return {"status": resp.status_code, "provider": "azure", "body": body}

    async def get_run_status(self, *, run: dict[str, Any]) -> dict[str, Any] | None:
        return run.get("providerRun")

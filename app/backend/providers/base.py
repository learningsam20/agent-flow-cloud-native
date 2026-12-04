"""Provider adapter contract for multi-cloud agent/workflow execution."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ProviderResult:
    ok: bool
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class ProviderAdapter(Protocol):
    name: str

    def validate_config(self) -> list[str]: ...

    def capabilities(self) -> dict[str, Any]: ...

    async def list_agents(self) -> list[dict[str, Any]]: ...

    async def sync_catalog(self) -> dict[str, Any]: ...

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
    ) -> dict[str, Any]: ...

    async def trigger_workflow(
        self,
        *,
        flow_id: str,
        run: dict[str, Any],
        user: Any,
    ) -> dict[str, Any] | None: ...

    async def get_run_status(self, *, run: dict[str, Any]) -> dict[str, Any] | None: ...

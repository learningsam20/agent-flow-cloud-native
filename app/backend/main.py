"""Multi-cloud FastAPI control plane: Keycloak auth, provider adapters, normalized runs/HITL.

Provider selection is env-driven (CLOUD_PROVIDER=azure|aws|gcp). No hardcoded secrets, no simulation.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from auth import (
    ACL_MATRIX,
    AGENT_ROLES,
    UserContext,
    assert_agent_allowed,
    get_current_user,
    require_admin,
    save_agent_roles,
)
from agent_runtime import (
    mcps_for_agent,
    model_for_agent,
    resolve_secret_present,
    secret_refs_for_agent,
    skills_for_agent,
    tools_for_agent,
)
from flow_control import callback_provider_hitl, resolve_hitl_reviewers
from flow_engine import (
    apply_hitl_decision,
    continue_after_hitl,
    execute_pre_hitl,
    find_node_id,
    list_flows,
    new_run,
    reset_from_node,
    user_can_approve_hitl,
    user_can_control_run,
    user_can_view_run,
)
from workflow_graph import build_graph
from history_store import store
from providers import get_provider

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
load_dotenv(ROOT / ".env.generated", override=True)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("agentflow")

app = FastAPI(title="agent-flow-platform", version="2.0.0")
PROVIDER = get_provider()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_RUNS = store.runs
_CHATS = store.chats
_LEARNINGS = store.learnings
_HISTORY_HYDRATED = False
_HISTORY_CLOUD_DONE = False
_HISTORY_CLOUD_LOCK = threading.Lock()
_HISTORY_CLOUD_THREAD: threading.Thread | None = None
_FLOW_GRAPH = build_graph("multi-agent-flow")


class ChatHistoryTurn(BaseModel):
    role: str  # user | assistant
    content: str


class ChatRequest(BaseModel):
    message: str
    stream: bool = False
    sessionId: str | None = None
    """Client conversation id — server maps it to the provider's previous_response_id."""
    previousResponseId: str | None = None
    """Optional explicit chain id; usually derived from sessionId server-side."""
    history: list[ChatHistoryTurn] = Field(default_factory=list)
    """Fallback only when no previous_response_id exists yet for this session."""


class FlowRunRequest(BaseModel):
    message: str
    flow_id: str = "multi-agent-flow"
    path_hint: str | None = Field(default=None)
    restart_from_node: str | None = None
    prior_run_id: str | None = None
    hitl_reviewer_oids: list[str] = Field(default_factory=list)
    hitl_reviewer_roles: list[str] = Field(default_factory=list)


class HitlRequest(BaseModel):
    """Human resume payload — continues the provider workflow + in-app graph."""

    decision: str = Field(description="approve | reject | reroute")
    notes: str = ""
    path_override: str | None = Field(default=None, description="A or B when decision=reroute")
    restart_from_node: str | None = Field(
        default=None, description="On reroute/retry, resume execution from this node"
    )
    input: dict[str, Any] = Field(default_factory=dict, description="Extra structured HITL input")


class FlowControlRequest(BaseModel):
    node_id: str | None = None
    reason: str = ""


class RoleUpdateRequest(BaseModel):
    agentRoles: list[str]
    email: str = ""
    name: str = ""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def persist_run(run: dict[str, Any]) -> None:
    store.upsert_run(run)


def persist_chat(chat: dict[str, Any]) -> None:
    store.upsert_chat(chat)


def persist_checkpoint(run_id: str, node_id: str, status: str, data: Any) -> None:
    store.upsert_checkpoint(run_id, node_id, status, data)


def persist_learning(item: dict[str, Any]) -> None:
    store.upsert_learning(item)


def _is_delegated(run: dict[str, Any] | None) -> bool:
    """True when an AWS Step Functions execution owns this run's node state."""
    if not run:
        return False
    provider_run = run.get("providerRun") or {}
    return bool(provider_run.get("delegated") and provider_run.get("executionArn"))


def _refresh_delegated(run: dict[str, Any] | None) -> dict[str, Any] | None:
    """Read the latest Lambda-written state before serving/approving a delegated run."""
    if not _is_delegated(run):
        return run
    fresh = store.get_run(run["id"], refresh=True)
    if fresh:
        _RUNS[run["id"]] = fresh
        return fresh
    return run


def _hydrate_local_history() -> tuple[int, int]:
    return store.load_local()


def _cloud_hydrate_background() -> None:
    global _HISTORY_CLOUD_DONE
    with _HISTORY_CLOUD_LOCK:
        if _HISTORY_CLOUD_DONE:
            return
        # Cloud hydration: best-effort; local already loaded.
        _HISTORY_CLOUD_DONE = True


def hydrate_history_from_cosmos(*, force: bool = False) -> None:
    global _HISTORY_HYDRATED, _HISTORY_CLOUD_DONE, _HISTORY_CLOUD_THREAD
    if force:
        _HISTORY_HYDRATED = False
        _HISTORY_CLOUD_DONE = False
    if not _HISTORY_HYDRATED:
        lr, lc = _hydrate_local_history()
        _HISTORY_HYDRATED = True
        logger.info("Local history ready: %s runs, %s chats", lr, lc)
    if _HISTORY_CLOUD_DONE:
        return
    if _HISTORY_CLOUD_THREAD and _HISTORY_CLOUD_THREAD.is_alive():
        return
    _HISTORY_CLOUD_THREAD = threading.Thread(target=_cloud_hydrate_background, name="agentflow-history-hydrate", daemon=True)
    _HISTORY_CLOUD_THREAD.start()


def _normalize_agent_response(
    agent_id: str,
    body: dict[str, Any],
    correlation_id: str,
    *,
    usage: dict | None = None,
    guardrails: dict | None = None,
    model: dict | None = None,
) -> dict[str, Any]:
    """Normalize Foundry/APIM payload into a stable chat shape with trace chips."""
    reply = (
        body.get("reply")
        or body.get("output_markdown")
        or body.get("content")
        or body.get("message")
        or body.get("text")
        or ""
    )
    if isinstance(reply, dict):
        # Prefer nested text; never stringify a full chat.completion object as the reply
        reply = (
            reply.get("text")
            or reply.get("content")
            or reply.get("reply")
            or ((reply.get("choices") or [{}])[0].get("message") or {}).get("content")
            or ""
        )
    if not isinstance(reply, str):
        reply = str(reply) if reply is not None else ""
    reply = reply.strip()
    if not reply:
        # Last resort: short note — do not dump raw provider payloads into the UI
        out = body.get("output")
        if isinstance(out, str) and out.strip() and not out.strip().startswith("{"):
            reply = out.strip()
        else:
            reply = "No visible model reply was returned."
    model = model or model_for_agent(agent_id)
    skills = body.get("skills") or skills_for_agent(agent_id)
    mcps = body.get("mcps") or body.get("mcps_used") or mcps_for_agent(agent_id)
    tools = body.get("tools") or body.get("tools_used") or tools_for_agent(agent_id)
    secrets = [
        {**s, "present": resolve_secret_present(s["name"])}
        for s in secret_refs_for_agent(agent_id)
    ]
    trace = body.get("trace") or [
        {"step": "backend_acl", "status": "ok", "correlationId": correlation_id},
        {"step": "foundry_project", "agent": agent_id, "model": model.get("deployment"), "status": "ok"},
    ]
    return {
        "agent": agent_id,
        "harness": body.get("harness") or model.get("harness") or "default_prompt",
        "reply": reply if isinstance(reply, str) else str(reply),
        "output_markdown": body.get("output_markdown") or (reply if isinstance(reply, str) else str(reply)),
        "recommended_path": body.get("recommended_path"),
        "trace": trace,
        "skills": skills,
        "mcps": mcps,
        "tools": tools,
        "toolExecutions": body.get("toolExecutions") or [],
        "secrets": secrets,
        "model": model,
        "usage": usage,
        "guardrails": guardrails,
        "correlationId": correlation_id,
        "createdAt": _now(),
        "memory": body.get("memory") or body.get("memories") or [],
        "responseId": body.get("responseId"),
        "previousResponseId": body.get("previousResponseId"),
        "sessionId": body.get("sessionId"),
    }


async def invoke_agent_upstream(
    user: UserContext,
    agent_id: str,
    message: str,
    meta: dict | None = None,
    request: Request | None = None,
) -> dict:
    """Invoke active provider agent runtime and normalize response."""
    assert_agent_allowed(user, agent_id)
    correlation_id = (
        (request.headers.get("X-Correlation-Id") if request else None)
        or (meta or {}).get("correlationId")
        or str(uuid.uuid4())
    )
    try:
        body = await PROVIDER.invoke_agent(
            agent_id=agent_id,
            message=message,
            user=user,
            correlation_id=correlation_id,
            session_id=(meta or {}).get("sessionId"),
            previous_response_id=(meta or {}).get("previousResponseId"),
            history=(meta or {}).get("history") or [],
            request=request,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail={"error": f"{PROVIDER.name} agent invoke failed", "detail": str(exc), "correlationId": correlation_id}) from exc
    if body.get("blocked"):
        raise HTTPException(status_code=403, detail=body)
    result = _normalize_agent_response(agent_id, body, correlation_id, usage=body.get("usage"), guardrails=body.get("guardrails"), model=body.get("model"))
    result["provider"] = PROVIDER.name
    for mem in result.get("memory") or []:
        if isinstance(mem, dict):
            persist_learning({
                "id": mem.get("id") or str(uuid.uuid4()),
                "userOid": user.oid,
                "agent": agent_id,
                "functionality": mem.get("functionality") or mem.get("category") or mem.get("type") or "memory",
                "learning": mem.get("learning") or mem.get("content") or mem.get("text") or str(mem),
                "date": mem.get("updatedAt") or mem.get("createdAt") or _now(),
                "correlationId": correlation_id,
                "provider": PROVIDER.name,
            })
    return result


async def trigger_provider_workflow(user: UserContext, run: dict[str, Any]) -> dict[str, Any] | None:
    try:
        return await PROVIDER.trigger_workflow(flow_id=run.get("flowId") or "", run=run, user=user)
    except Exception as exc:
        logger.warning("Provider workflow trigger failed: %s", exc)
        return {"provider": PROVIDER.name, "error": str(exc)}


def _require_run(run_id: str) -> dict[str, Any]:
    hydrate_history_from_cosmos()
    run = _RUNS.get(run_id) or store.get_run(run_id)
    if not run:
        _hydrate_local_history()
        run = _RUNS.get(run_id) or store.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    run = _refresh_delegated(run) or run
    _RUNS[run_id] = run
    return run


def _make_set_node(run: dict[str, Any]):
    run_id = run["id"]

    async def set_node(node_id: str, **kwargs):
        for n in run["nodes"]:
            if n["id"] == node_id:
                status = kwargs.get("status")
                # In-progress: start the clock, clear any premature end (HITL wait used to set 0s).
                if status in ("Running", "Waiting_HITL", "Paused"):
                    if not n.get("startedAt"):
                        n["startedAt"] = _now()
                    n.pop("endedAt", None)
                    n.pop("durationMs", None)
                elif status in ("Succeeded", "Failed", "Skipped", "Cancelled"):
                    if not n.get("startedAt"):
                        n["startedAt"] = _now()
                    n["endedAt"] = _now()
                    try:
                        s = datetime.fromisoformat(str(n["startedAt"]).replace("Z", "+00:00"))
                        e = datetime.fromisoformat(str(n["endedAt"]).replace("Z", "+00:00"))
                        n["durationMs"] = max(0, int((e - s).total_seconds() * 1000))
                    except Exception:
                        n["durationMs"] = n.get("durationMs") or 0
                # Attach policy marker when guardrails blocked this node
                gr = kwargs.get("guardrails") or n.get("guardrails") or {}
                if status == "Failed" and isinstance(gr, dict) and gr.get("blocked"):
                    kwargs.setdefault(
                        "policy",
                        {
                            "gateway": "blocked",
                            "reason": "Guardrail blocked",
                            "correlationId": run.get("correlationId"),
                        },
                    )
                n.update(kwargs)
                # Keep in-progress timing clean even if kwargs carried stale endedAt.
                if status in ("Running", "Waiting_HITL", "Paused"):
                    n.pop("endedAt", None)
                    n.pop("durationMs", None)
                persist_checkpoint(run_id, node_id, n.get("status", "Running"), n)
                break
        run["updatedAt"] = _now()
        persist_run(run)

    return set_node


@app.on_event("startup")
def configure_telemetry() -> None:
    hydrate_history_from_cosmos()
    conn = os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")
    if not conn:
        logger.info("App Insights not configured — skipping OTel setup")
        return
    try:
        from azure.monitor.opentelemetry import configure_azure_monitor
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

        configure_azure_monitor(connection_string=conn)
        FastAPIInstrumentor.instrument_app(app)
        HTTPXClientInstrumentor().instrument()
        logger.info("Azure Monitor OpenTelemetry configured")
    except Exception as exc:
        logger.warning("Failed to configure App Insights: %s", exc)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "provider": PROVIDER.name,
        "auth": "keycloak",
        "keycloak": os.getenv("KEYCLOAK_URL", "http://localhost:5750"),
        "capabilities": PROVIDER.capabilities(),
        "configIssues": PROVIDER.validate_config(),
    }


@app.get("/api/config/public")
def public_config():
    """Non-secret config for SPA."""
    agents = sorted({n["agent"] for n in _FLOW_GRAPH["nodes"] if n.get("agent")})
    return {
        "provider": PROVIDER.name,
        "providers": ["azure", "aws", "gcp"],
        "keycloakUrl": os.getenv("KEYCLOAK_URL", "http://localhost:5750"),
        "keycloakRealm": os.getenv("KEYCLOAK_REALM", "agent-flow"),
        "keycloakClientId": os.getenv("KEYCLOAK_CLIENT_ID", "afa-web"),
        "keycloakAudience": os.getenv("KEYCLOAK_API_AUDIENCE", "afa-api"),
        "appInsightsConnectionString": os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING") or os.getenv("AZURE_APPLICATIONINSIGHTS_CONNECTION_STRING") or None,
        "agents": agents,
        "defaultModel": os.getenv("FOUNDRY_MODEL_DEPLOYMENT") or os.getenv("AZURE_FOUNDRY_MODEL_DEPLOYMENT") or os.getenv("AWS_BEDROCK_MODEL_ID") or os.getenv("GCP_VERTEX_MODEL"),
        "workflowSource": _FLOW_GRAPH.get("source"),
        "capabilities": PROVIDER.capabilities(),
    }


@app.get("/api/flows")
def catalog_flows(user: UserContext = Depends(get_current_user)):
    """List demonstrable flows (catalog + provider sync cache)."""
    try:
        from catalog_sync import load_sync_cache
        cache = load_sync_cache() or {}
    except Exception:
        cache = {}
    return {"flows": list_flows(), "syncedAt": cache.get("syncedAt"), "provider": PROVIDER.name}


@app.get("/api/agents")
def list_agents_api(user: UserContext = Depends(get_current_user)):
    """Agents available for chat (local definitions ∪ provider sync)."""
    from catalog_sync import load_sync_cache
    cache = load_sync_cache() or {}
    synced_agents = cache.get("agents") or []
    details = {a["id"]: a for a in synced_agents if a.get("id")}
    try:
        from pathlib import Path as _P
        defs = _P(__file__).resolve().parents[2] / "agents" / "definitions"
        known = sorted(p.stem for p in defs.glob("*.yaml")) if defs.exists() else []
    except Exception:
        known = []
    for a in synced_agents:
        aid = a.get("id")
        if aid and aid not in known:
            known.append(aid)
    agents = [details.get(aid) or {"id": aid, "name": aid, "source": "local", "kind": "prompt"} for aid in known]
    allowed = user.allowed_agents()
    return {"agents": agents, "allowed": {a["id"]: a["id"] in allowed for a in agents}, "syncedAt": cache.get("syncedAt"), "provider": PROVIDER.name}


@app.post("/api/catalog/sync")
async def sync_catalog(user: UserContext = Depends(get_current_user)):
    """Sync agents/workflows from the active cloud provider into the local catalog cache."""
    try:
        result = await PROVIDER.sync_catalog()
    except Exception as exc:
        logger.exception("sync_catalog")
        raise HTTPException(status_code=502, detail=f"Catalog sync failed: {exc}") from exc
    try:
        from catalog_sync import save_sync_cache
        save_sync_cache({**result, "provider": PROVIDER.name, "syncedAt": result.get("syncedAt") or _now()})
    except Exception as exc:
        logger.warning("save_sync_cache: %s", exc)
    flows = list_flows()
    return {
        "ok": not bool(result.get("errors")),
        "provider": PROVIDER.name,
        "syncedAt": result.get("syncedAt") or _now(),
        "agents": result.get("agents") or [],
        "flows": flows,
        "agentCount": len(result.get("agents") or []),
        "flowCount": len(flows),
        "errors": result.get("errors") or [],
        "scope": result.get("resourceGroup") or result.get("project") or result.get("subscriptionId"),
    }


@app.post("/api/sync/azure")
async def sync_azure_catalog_alias(user: UserContext = Depends(get_current_user)):
    """Backward-compatible alias; prefer /api/catalog/sync."""
    return await sync_catalog(user)


@app.get("/api/flows/{flow_id}/graph")
def flow_graph(flow_id: str, user: UserContext = Depends(get_current_user)):
    """Visual DAG derived from provider workflow artifact for a catalog flow."""
    try:
        return build_graph(flow_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/flows/multi-agent-flow/graph")
def flow_graph_legacy(user: UserContext = Depends(get_current_user)):
    return build_graph("multi-agent-flow")


@app.get("/api/me")
def me(user: UserContext = Depends(get_current_user)):
    try:
        from catalog_sync import load_sync_cache
        cache = load_sync_cache() or {}
    except Exception:
        cache = {}
    try:
        from pathlib import Path as _P
        defs = _P(__file__).resolve().parents[2] / "agents" / "definitions"
        known_agents = sorted(p.stem for p in defs.glob("*.yaml")) if defs.exists() else []
    except Exception:
        known_agents = [n.get("agent") for n in _FLOW_GRAPH.get("nodes", []) if n.get("agent")]
    return {
        "oid": user.oid,
        "name": user.name,
        "email": user.email,
        "roles": user.roles,
        "appRoles": user.app_roles,
        "agentRoles": user.agent_roles,
        "matrix": user.permission_matrix(),
        "isAdmin": user.is_admin(),
        "flows": list_flows(),
        "agents": known_agents,
        "syncedAt": cache.get("syncedAt"),
        "provider": PROVIDER.name,
    }


@app.get("/api/acl")
def acl_matrix(_: UserContext = Depends(get_current_user)):
    return {"acl_matrix": ACL_MATRIX, "agentRoles": sorted(AGENT_ROLES)}


def _aggregate_chat_sessions(chats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One sidebar entry per conversation session (not per turn)."""
    by_session: dict[str, dict[str, Any]] = {}
    for c in chats:
        sid = c.get("sessionId") or c.get("id")
        if not sid:
            continue
        turn = {
            "id": c.get("id"),
            "role": "pair",
            "message": c.get("message") or "",
            "reply": (c.get("result") or {}).get("reply")
            or (c.get("result") or {}).get("output_markdown")
            or "",
            "result": c.get("result"),
            "createdAt": c.get("createdAt"),
            "agentId": c.get("agentId"),
        }
        existing = by_session.get(sid)
        if not existing:
            by_session[sid] = {
                "id": sid,
                "sessionId": sid,
                "agentId": c.get("agentId"),
                "userOid": c.get("userOid"),
                "userName": c.get("userName"),
                "title": (c.get("message") or "Chat")[:80],
                "preview": (c.get("message") or "")[:120],
                "createdAt": c.get("createdAt"),
                "updatedAt": c.get("completedAt") or c.get("createdAt"),
                "messageCount": 1,
                "turns": [turn],
                # Compat fields for older UI that expected a single chat item
                "message": c.get("message"),
                "result": c.get("result"),
                "skills": c.get("skills"),
                "mcps": c.get("mcps"),
                "tools": c.get("tools"),
            }
        else:
            existing["turns"].append(turn)
            existing["messageCount"] = len(existing["turns"])
            existing["updatedAt"] = c.get("completedAt") or c.get("createdAt") or existing["updatedAt"]
            existing["preview"] = (c.get("message") or existing["preview"])[:120]
            existing["agentId"] = c.get("agentId") or existing["agentId"]
            existing["message"] = c.get("message")
            existing["result"] = c.get("result")
            existing["skills"] = c.get("skills")
            existing["mcps"] = c.get("mcps")
            existing["tools"] = c.get("tools")
    sessions = list(by_session.values())
    # turns were appended newest-first if chats list is newest-first — normalize oldest→newest
    for s in sessions:
        s["turns"] = sorted(s["turns"], key=lambda t: t.get("createdAt") or "")
        if s["turns"]:
            s["title"] = (s["turns"][0].get("message") or s["title"])[:80]
            s["createdAt"] = s["turns"][0].get("createdAt") or s.get("createdAt")
    sessions.sort(key=lambda s: s.get("updatedAt") or s.get("createdAt") or "", reverse=True)
    return sessions


@app.post("/api/agents/{agent_id}/chat")
async def chat_agent(
    agent_id: str,
    body: ChatRequest,
    request: Request,
    user: UserContext = Depends(get_current_user),
):
    started = _now()
    session_id = (body.sessionId or "").strip() or str(uuid.uuid4())
    # Prefer a server-side response chain when the provider supports one (Azure Foundry).
    # GCP/AWS chain via history sent on every turn, so an empty prev is expected there.
    prev = (body.previousResponseId or "").strip()
    if not prev and PROVIDER.name == "azure":
        try:
            from providers.azure.foundry_runtime import get_session_previous_response_id

            prev = get_session_previous_response_id(session_id) or ""
        except Exception as exc:  # noqa: BLE001
            logger.warning("Foundry session lookup unavailable: %s", exc)
    history = [{"role": t.role, "content": t.content} for t in (body.history or []) if t.content]
    result = await invoke_agent_upstream(
        user,
        agent_id,
        body.message,
        meta={
            "sessionId": session_id,
            "previousResponseId": prev,
            # History only used if no previous_response_id yet (first turn / cold start)
            "history": history if not prev else [],
        },
        request=request,
    )
    chat = {
        "id": str(uuid.uuid4()),
        "type": "chat",
        "sessionId": session_id,
        "agentId": agent_id,
        "userOid": user.oid,
        "userName": user.name,
        "message": body.message,
        "input": {"message": body.message},
        "result": result,
        "createdAt": started,
        "completedAt": _now(),
        "correlationId": result.get("correlationId"),
        "responseId": result.get("responseId"),
        "skills": result.get("skills"),
        "mcps": result.get("mcps"),
        "tools": result.get("tools"),
    }
    persist_chat(chat)
    return {
        **result,
        "input": body.message,
        "createdAt": started,
        "sessionId": session_id,
        "chatId": chat["id"],
        "responseId": result.get("responseId"),
        "previousResponseId": prev,
    }


@app.post("/api/flows/{flow_id}/run")
@app.post("/api/flows/multi-agent-flow/run")
async def run_flow(
    request: Request,
    user: UserContext = Depends(get_current_user),
    body: FlowRunRequest | None = None,
    flow_id: str | None = None,
):
    if body is None:
        raise HTTPException(status_code=400, detail="Body required")
    fid = flow_id or body.flow_id or "multi-agent-flow"
    # path from legacy URL
    if request.url.path.rstrip("/").endswith("/multi-agent-flow/run"):
        fid = body.flow_id or "multi-agent-flow"

    run_id = str(uuid.uuid4())
    correlation_id = request.headers.get("X-Correlation-Id") or str(uuid.uuid4())
    path_hint = body.path_hint
    if not path_hint and fid == "multi-agent-flow":
        path_hint = "B" if any(k in body.message.lower() for k in ("cost", "finops", "spend")) else "A"

    run = new_run(
        flow_id=fid,
        user=user,
        message=body.message,
        correlation_id=correlation_id,
        path_hint=path_hint,
        hitl_oids=body.hitl_reviewer_oids,
        hitl_roles=body.hitl_reviewer_roles,
    )
    run["id"] = run_id

    from_node = None
    if body.restart_from_node and body.prior_run_id:
        prior = _RUNS.get(body.prior_run_id)
        if prior and prior.get("flowId") == fid:
            for n in run["nodes"]:
                src = next((x for x in prior["nodes"] if x["id"] == n["id"]), None)
                if src and n["id"] != body.restart_from_node:
                    for k in (
                        "status",
                        "input",
                        "output",
                        "skills",
                        "mcps",
                        "tools",
                        "toolExecutions",
                        "policy",
                        "startedAt",
                        "endedAt",
                        "durationMs",
                        "usage",
                        "guardrails",
                        "model",
                    ):
                        if k in src:
                            n[k] = src[k]
            from_node = body.restart_from_node
            reset_from_node(run, from_node)

    persist_run(run)
    pr = await trigger_provider_workflow(user, run)
    if pr:
        run["providerRun"] = pr
        run["logicApp"] = pr  # backward compat for UI expecting logicApp
        persist_run(run)

    # AWS delegated runs are executed by the deployed Step Functions/Lambda stack.
    # Local orchestration runs only when no provider execution was started.
    import asyncio

    if _is_delegated(run):
        return run

    # Return immediately so the UI can show the graph + poll live node status.
    async def _bg_execute() -> None:
        try:
            set_node = _make_set_node(run)
            await execute_pre_hitl(
                run,
                user,
                invoke=invoke_agent_upstream,
                set_node=set_node,
                request=None,
                from_node=from_node,
            )
        except Exception as exc:
            logger.exception("background flow execute failed: %s", exc)
            run["status"] = "Failed"
            run["error"] = str(exc)
        finally:
            persist_run(run)

    asyncio.create_task(_bg_execute())
    return run


@app.get("/api/flows/runs")
def list_runs(all_users: bool = False, user: UserContext = Depends(get_current_user)):
    # Local history first; cloud merge is best-effort background.
    hydrate_history_from_cosmos()
    items = [_refresh_delegated(r) or r for r in _RUNS.values() if (r.get("docType") or r.get("type") or "flow") != "chat"]
    if all_users and user.is_admin():
        pass
    else:
        items = [r for r in items if user_can_view_run(user, r)]
    items.sort(key=lambda r: r.get("createdAt", ""), reverse=True)
    if all_users and user.is_admin():
        chats = [c for cs in _CHATS.values() for c in cs]
    else:
        chats = list(_CHATS.get(user.oid, []))
        # Username/email aliases: older runs may be keyed by a previous claim fallback.
        if not chats and user.email:
            chats = list(_CHATS.get(user.email, []))
        if not chats and user.name:
            chats = list(_CHATS.get(user.name, []))
    sessions = _aggregate_chat_sessions(chats)
    return {
        "runs": items[:100],
        "chats": sessions,
        "chatSessions": sessions,
        "historyCloudReady": _HISTORY_CLOUD_DONE, "provider": PROVIDER.name,
    }


@app.get("/api/flows/runs/{run_id}")
def get_run(run_id: str, user: UserContext = Depends(get_current_user)):
    run = _require_run(run_id)
    if not user_can_view_run(user, run):
        raise HTTPException(status_code=403, detail="Forbidden — not owner or HITL reviewer")
    run["viewerCanApproveHitl"] = user_can_approve_hitl(user, run)
    run["viewerCanControl"] = user_can_control_run(user, run)
    return run


@app.post("/api/flows/{run_id}/hitl-ready")
async def hitl_ready(run_id: str, request: Request):
    """Logic Apps HttpWebhook subscribe callback — stores callbackUrl for in-app resume."""
    run = _RUNS.get(run_id)
    try:
        body = await request.json()
    except Exception:
        body = {}
    if run:
        run["hitl"] = {
            **(run.get("hitl") or {}),
            "callbackUrl": body.get("callbackUrl"),
            "readyAt": _now(),
            "notify": body,
        }
        if body.get("hitlReviewerOids"):
            run["hitlReviewerOids"] = body["hitlReviewerOids"]
        if body.get("hitlReviewerRoles"):
            run["hitlReviewerRoles"] = body["hitlReviewerRoles"]
        persist_run(run)
    return {"ok": True, "runId": run_id}


@app.post("/api/flows/{run_id}/hitl-unsubscribe")
async def hitl_unsubscribe(run_id: str):
    run = _RUNS.get(run_id)
    if run and run.get("hitl"):
        run["hitl"]["unsubscribedAt"] = _now()
        persist_run(run)
    return {"ok": True}


@app.post("/api/flows/{run_id}/approve")
async def approve_hitl(
    run_id: str,
    body: HitlRequest,
    request: Request,
    user: UserContext = Depends(get_current_user),
):
    import asyncio

    run = _require_run(run_id)
    if run["status"] != "Waiting_HITL":
        raise HTTPException(status_code=409, detail=f"Run status is {run['status']}")
    decision = (body.decision or "").strip().lower()
    if decision not in ("approve", "reject", "reroute"):
        raise HTTPException(status_code=400, detail="decision must be approve|reject|reroute")

    set_node = _make_set_node(run)
    delegated = _is_delegated(run)

    # Provider HITL webhook callback (best-effort; does not block UI state)
    cb = await callback_provider_hitl(
        run,
        decision=decision,
        notes=body.notes,
        approver_oid=user.oid,
        path_override=body.path_override,
        restart_from_node=body.restart_from_node,
        extra_input=body.input,
    )

    if delegated:
        # For a delegated run the callback is essential: without it the task token
        # stays waiting in Step Functions. Do not report success if it failed.
        if not cb or cb.get("error"):
            raise HTTPException(
                status_code=502,
                detail="AWS HITL callback failed; the Step Functions execution may still be waiting",
            )
        # The state machine resumes and its Lambda writes the downstream nodes.
        # Update only the local HITL/branch state so the canvas leaves Waiting_HITL.
        hitl_node = find_node_id(run, "Wait_For_HITL_Callback", "Node4_HITL") or "Wait_For_HITL_Callback"
        await set_node(
            hitl_node,
            status="Succeeded",
            output={"decision": decision, "notes": body.notes, "approver": user.oid, "callback": cb},
        )
        decision_node = find_node_id(run, "HITL_Decision")
        if decision_node:
            await set_node(decision_node, status="Succeeded", output={"decision": decision})
        if decision == "reject":
            reject_notes = find_node_id(run, "Node_HITL_Reject_Notes")
            if reject_notes:
                await set_node(reject_notes, status="Succeeded", output={"decision": "reject", "notes": body.notes})
            for nid in ("Node5_Synthesize", "Final_Approved"):
                if find_node_id(run, nid):
                    await set_node(nid, status="Skipped")
            final_reject = find_node_id(run, "Final_Rejected", "Cancelled_Response")
            if final_reject:
                await set_node(final_reject, status="Succeeded", output={"status": "Cancelled", "reason": body.notes})
            run["status"] = "Cancelled"
            run["paused"] = False
        else:
            # approve/reroute: Lambda will write Synthesize/final nodes next.
            if decision == "reroute":
                run["path"] = (body.path_override or run.get("path") or "A").upper()
            run["status"] = "Running"
            run["paused"] = False
        hitl = {**(run.get("hitl") or {}), "lastDecision": decision, "notes": body.notes}
        hitl.pop("taskToken", None)
        hitl.pop("taskTokenProvider", None)
        run["hitl"] = hitl
        persist_run(run)
        return run

    # Clear Waiting_HITL immediately so the canvas updates before synthesize/reroute finishes.
    await apply_hitl_decision(
        run,
        user,
        decision=decision,
        notes=body.notes,
        set_node=set_node,
        path_override=body.path_override,
        restart_from_node=body.restart_from_node,
        extra_input=body.input,
        callback_result=cb,
    )
    persist_run(run)

    if decision in ("approve", "reroute"):
        async def _bg_post_hitl() -> None:
            try:
                await continue_after_hitl(
                    run,
                    user,
                    decision=decision,
                    notes=body.notes,
                    invoke=invoke_agent_upstream,
                    set_node=set_node,
                    request=None,
                    path_override=body.path_override,
                    restart_from_node=body.restart_from_node,
                    extra_input=body.input,
                )
            except Exception as exc:
                logger.exception("post-HITL continuation failed: %s", exc)
                run["status"] = "Failed"
                run["error"] = str(exc)
            finally:
                persist_run(run)

        asyncio.create_task(_bg_post_hitl())

    return run


@app.post("/api/flows/{run_id}/cancel")
@app.post("/api/flows/{run_id}/stop")
def cancel_flow(
    run_id: str,
    user: UserContext = Depends(get_current_user),
    body: FlowControlRequest | None = None,
):
    run = _require_run(run_id)
    if not user_can_control_run(user, run):
        raise HTTPException(status_code=403, detail="Only owner or App.Admin can stop")
    run["status"] = "Cancelled"
    run["cancelled"] = True
    run["paused"] = False
    reason = (body.reason if body else "") or "stopped from app"
    target = body.node_id if body else None
    for n in run["nodes"]:
        if target and n["id"] != target and n["status"] not in ("Pending", "Running", "Waiting_HITL"):
            continue
        if n["status"] in ("Pending", "Running", "Waiting_HITL", "Paused") or (target and n["id"] == target):
            n["status"] = "Cancelled"
            n["endedAt"] = _now()
            n["output"] = {**(n.get("output") or {}), "stopReason": reason}
    persist_run(run)
    return run


@app.post("/api/flows/{run_id}/pause")
def pause_flow(
    run_id: str,
    user: UserContext = Depends(get_current_user),
    body: FlowControlRequest | None = None,
):
    run = _require_run(run_id)
    if not user_can_control_run(user, run):
        raise HTTPException(status_code=403, detail="Only owner or App.Admin can pause")
    run["paused"] = True
    if run["status"] == "Running":
        run["status"] = "Paused"
    if body and body.node_id:
        for n in run["nodes"]:
            if n["id"] == body.node_id and n["status"] == "Running":
                n["status"] = "Paused"
                n["output"] = {**(n.get("output") or {}), "pausedReason": body.reason}
    persist_run(run)
    return run


@app.post("/api/flows/{run_id}/resume")
async def resume_flow(
    run_id: str,
    request: Request,
    user: UserContext = Depends(get_current_user),
    body: FlowControlRequest | None = None,
):
    run = _require_run(run_id)
    if not user_can_control_run(user, run):
        raise HTTPException(status_code=403, detail="Only owner or App.Admin can resume")
    if run["status"] == "Waiting_HITL":
        raise HTTPException(status_code=409, detail="Use HITL approve/reject/reroute to continue")
    run["paused"] = False
    run["cancelled"] = False
    from_node = body.node_id if body else None
    if run["status"] in ("Paused", "Cancelled") or from_node:
        run["status"] = "Running"
        set_node = _make_set_node(run)
        await execute_pre_hitl(
            run,
            user,
            invoke=invoke_agent_upstream,
            set_node=set_node,
            request=request,
            from_node=from_node,
        )
    persist_run(run)
    return run


@app.post("/api/flows/{run_id}/retry")
async def retry_flow(
    run_id: str,
    request: Request,
    user: UserContext = Depends(get_current_user),
    body: FlowControlRequest | None = None,
):
    """Retry entire workflow or from a specific node."""
    prior = _require_run(run_id)
    if not user_can_control_run(user, prior):
        raise HTTPException(status_code=403, detail="Only owner or App.Admin can retry")
    node_id = (body.node_id if body else None) or "Init_State"
    req = FlowRunRequest(
        message=prior["message"],
        flow_id=prior.get("flowId") or "multi-agent-flow",
        restart_from_node=node_id,
        prior_run_id=run_id,
        path_hint=prior.get("path"),
        hitl_reviewer_oids=prior.get("hitlReviewerOids") or [],
        hitl_reviewer_roles=prior.get("hitlReviewerRoles") or [],
    )
    return await run_flow(request=request, user=user, body=req, flow_id=req.flow_id)


@app.post("/api/flows/{run_id}/restart")
async def restart_from_node(
    run_id: str,
    request: Request,
    node_id: str = Query(...),
    user: UserContext = Depends(get_current_user),
):
    return await retry_flow(
        run_id, request, user, FlowControlRequest(node_id=node_id, reason="restart from node")
    )


@app.get("/api/learning")
def list_learning(
    agentId: str | None = None,
    user: UserContext = Depends(get_current_user),
):
    items = [x for x in _LEARNINGS if x.get("userOid") == user.oid or user.is_admin()]
    if agentId:
        items = [x for x in items if x.get("agent") == agentId]
    # Also pull from Cosmos
    _, _, learnings = _cosmos()
    if learnings is not None:
        try:
            query = "SELECT * FROM c WHERE c.userOid = @oid"
            params = [{"name": "@oid", "value": user.oid}]
            if user.is_admin() and not agentId:
                query = "SELECT * FROM c"
                params = []
            for doc in learnings.query_items(query=query, parameters=params, enable_cross_partition_query=True):
                if agentId and doc.get("agent") != agentId:
                    continue
                if not any(i.get("id") == doc.get("id") for i in items):
                    items.append(doc)
        except Exception as exc:
            logger.warning("learning query: %s", exc)
    items.sort(key=lambda x: x.get("date", ""), reverse=True)
    return {"learnings": items}


@app.get("/api/admin/users")
def admin_list_users(user: UserContext = Depends(require_admin)):
    """List known users from Cosmos role store (+ current user)."""
    users: dict[str, dict[str, Any]] = {
        user.oid: {
            "oid": user.oid,
            "email": user.email,
            "name": user.name,
            "appRoles": user.app_roles,
            "agentRoles": user.agent_roles,
        }
    }
    endpoint = os.getenv("COSMOS_ENDPOINT")
    if endpoint:
        try:
            from azure.cosmos import CosmosClient

            client = CosmosClient(endpoint, credential=_local_credential())
            container = client.get_database_client("workflow").get_container_client("userRoles")
            for doc in container.query_items(query="SELECT * FROM c", enable_cross_partition_query=True):
                oid = doc.get("userOid") or doc.get("id")
                users[oid] = {
                    "oid": oid,
                    "email": doc.get("email", ""),
                    "name": doc.get("name", ""),
                    "appRoles": doc.get("appRoles") or ["App.User"],
                    "agentRoles": doc.get("agentRoles") or [],
                }
        except Exception as exc:
            logger.warning("admin_list_users: %s", exc)
    return {"users": list(users.values()), "assignableAgentRoles": sorted(AGENT_ROLES)}


@app.put("/api/admin/users/{oid}/roles")
def admin_set_roles(oid: str, body: RoleUpdateRequest, user: UserContext = Depends(require_admin)):
    invalid = [r for r in body.agentRoles if r not in AGENT_ROLES]
    if invalid:
        raise HTTPException(status_code=400, detail=f"Invalid agent roles: {invalid}")
    doc = save_agent_roles(oid, body.agentRoles, email=body.email, name=body.name)
    return doc


@app.get("/api/registry/skills")
def registry_skills(user: UserContext = Depends(get_current_user)):
    catalog = ROOT / "agents" / "registry" / "catalog.generated.json"
    if catalog.exists():
        import json

        data = json.loads(catalog.read_text())
    else:
        data = {
            "skills": [{"name": p.parent.name} for p in (ROOT / "agents" / "skills").glob("*/SKILL.md")],
            "mcps": [],
            "tools": [],
        }
    matrix = user.permission_matrix()
    if "*" not in matrix["skills"]:
        data["skills"] = [s for s in data.get("skills", []) if s.get("name") in matrix["skills"] or not matrix["skills"]]
    return data

# ---- Internal endpoints for Cloud Workflows (OIDC-authenticated in deployment) ----
class InternalAgentInvoke(BaseModel):
    runId: str = ""
    message: str = ""
    sessionId: str | None = None
    history: list[dict[str, Any]] = Field(default_factory=list)


@app.post("/internal/agents/{agent_id}/invoke")
async def internal_agent_invoke(agent_id: str, body: InternalAgentInvoke, request: Request):
    # Cloud Workflows should call this with OIDC; in dev, allow if no external auth gateway.
    # Use a system/internal user context; ACL should be enforced at gateway in prod.
    from auth import UserContext
    user = UserContext(oid="system-cloud-workflows", name="cloud-workflows", email="", roles=["App.Admin","Agent.Admin"], app_roles=["App.Admin"], agent_roles=["Agent.Admin"], claims={})
    result = await invoke_agent_upstream(user, agent_id, body.message, meta={"sessionId": body.sessionId or body.runId, "history": body.history}, request=request)
    return {"ok": True, "agent": agent_id, "result": result}


class InternalHitlWait(BaseModel):
    runId: str
    timeoutSeconds: int = 3600


@app.post("/internal/runs/{run_id}/hitl-wait")
async def internal_hitl_wait(run_id: str, body: InternalHitlWait):
    # Simple polling wait for Cloud Workflows. For production, replace with callback/pubsub.
    import asyncio, time
    deadline = time.time() + max(5, min(body.timeoutSeconds, 3600))
    while time.time() < deadline:
        run = store.get_run(run_id) or _RUNS.get(run_id)
        if run:
            status = run.get("status")
            if status in ("Succeeded","Failed","Cancelled"):
                return {"ok": True, "status": status, "runId": run_id}
            hitl = run.get("hitl") or {}
            if hitl.get("decision"):
                return {"ok": True, "status": status, "decision": hitl.get("decision"), "runId": run_id}
        await asyncio.sleep(2)
    raise HTTPException(status_code=504, detail="HITL wait timed out")


class InternalHitlTaskToken(BaseModel):
    runId: str = ""
    taskToken: str | None = None


@app.post("/internal/hitl/{run_id}")
async def internal_hitl_task_token(run_id: str, body: InternalHitlTaskToken):
    """AWS Step Functions waitForTaskToken callback. Stores token for /approve completion.

    WARNING: This endpoint must be protected by service auth / network controls in deployed environments.
    """
    run = store.get_run(run_id) or _RUNS.get(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    hitl = dict(run.get("hitl") or {})
    if body.taskToken:
        hitl["taskToken"] = body.taskToken
        hitl["taskTokenProvider"] = PROVIDER.name
        hitl["taskTokenReceivedAt"] = _now()
    run["hitl"] = hitl
    _RUNS[run["id"]] = run
    persist_run(run)
    return {"ok": True, "runId": run_id, "taskTokenStored": bool(body.taskToken)}

"""Agent Flow AWS tool Lambda.

Real Bedrock Converse calls plus DynamoDB state writes for Step Functions tasks.
Configuration comes only from Lambda environment variables populated from .env.
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import boto3
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

_REGION = os.getenv("AWS_REGION") or "us-east-1"
_BEDROCK_REGION = os.getenv("BEDROCK_REGION") or _REGION
_MODEL_ID = (os.getenv("BEDROCK_MODEL_ID") or "").strip()
_RUNS_TABLE = (os.getenv("DYNAMODB_RUNS_TABLE") or "agentflow-runs").strip()
_CHECKPOINTS_TABLE = (os.getenv("DYNAMODB_CHECKPOINTS_TABLE") or "agentflow-checkpoints").strip()
_TTL_DAYS = int(os.getenv("DYNAMODB_TTL_DAYS", "30") or 30)

_DEFS = Path(__file__).resolve().parent / "agents" / "definitions"
_SER = TypeSerializer()
_DES = TypeDeserializer()

_bedrock = None
_ddb = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def clients() -> tuple[Any, Any]:
    global _bedrock, _ddb
    if _bedrock is None:
        _bedrock = boto3.client("bedrock-runtime", region_name=_BEDROCK_REGION)
    if _ddb is None:
        _ddb = boto3.client("dynamodb", region_name=_REGION)
    return _bedrock, _ddb


def _encode(value: Any) -> Any:
    """DynamoDB-safe JSON: floats -> Decimal, None omitted, empty strings kept."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {str(k): _encode(v) for k, v in value.items() if v is not None}
    if isinstance(value, (list, tuple)):
        return [_encode(v) for v in value if v is not None]
    return value


def _to_item(obj: dict[str, Any]) -> dict[str, Any]:
    return {k: _SER.serialize(_encode(v)) for k, v in obj.items() if v is not None}


def _from_item(item: dict[str, Any] | None) -> dict[str, Any] | None:
    if not item:
        return None
    return {k: _DES.deserialize(v) for k, v in item.items()}


def _number(value: Any) -> int | float | None:
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def _decode_numbers(value: Any) -> Any:
    if isinstance(value, Decimal):
        return _number(value)
    if isinstance(value, dict):
        return {k: _decode_numbers(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_decode_numbers(v) for v in value]
    return value


def _with_ttl(item: dict[str, Any]) -> dict[str, Any]:
    return {**item, "expiresAt": int(time.time()) + max(1, _TTL_DAYS) * 86400}


def _get_run(run_id: str) -> dict[str, Any]:
    _, ddb = clients()
    resp = ddb.get_item(
        TableName=_RUNS_TABLE,
        Key={"id": {"S": run_id}},
        ConsistentRead=True,
    )
    item = _from_item(resp.get("Item"))
    return _decode_numbers(item) if item else {"id": run_id, "flowId": "", "status": "Running", "nodes": []}


def _put_run(run: dict[str, Any]) -> None:
    _, ddb = clients()
    ddb.put_item(TableName=_RUNS_TABLE, Item=_to_item(_with_ttl(run)))


def _put_checkpoint(run_id: str, node_id: str, status: str, data: Any) -> None:
    _, ddb = clients()
    item = {
        "id": f"{run_id}:{node_id}",
        "runId": run_id,
        "nodeId": node_id,
        "status": status,
        "data": data or {},
        "updatedAt": _now(),
    }
    ddb.put_item(TableName=_CHECKPOINTS_TABLE, Item=_to_item(_with_ttl(item)))


def _definition(agent_id: str) -> dict[str, str]:
    path = _DEFS / f"{agent_id}.yaml"
    if not path.exists():
        return {"display_name": agent_id, "description": f"Agent {agent_id}", "instructions": f"You are {agent_id}."}
    text = path.read_text(encoding="utf-8")

    def scalar(key: str, default: str = "") -> str:
        m = re.search(rf"^{re.escape(key)}:\s*(.+)$", text, re.MULTILINE)
        return (m.group(1).strip().strip("\"'") if m else default)

    instructions = ""
    m = re.search(r"^instructions:\s*\|\s*\n((?:[ \t]+.*\n?)*)", text, re.MULTILINE)
    if m:
        lines = [line.strip() for line in m.group(1).splitlines()]
        instructions = "\n".join(line for line in lines if line).strip()
    return {
        "display_name": scalar("display_name", agent_id),
        "description": scalar("description", ""),
        "instructions": instructions or scalar("description", f"You are {agent_id}."),
    }


def _invoke_model(*, agent_id: str, message: str, prior: Any, node_id: str) -> dict[str, Any]:
    if not _MODEL_ID:
        raise RuntimeError("BEDROCK_MODEL_ID is not configured on the Lambda")
    bedrock, _ = clients()
    definition = _definition(agent_id)
    prior_text = json.dumps(_decode_numbers(prior), default=str)[:6000] if prior else ""
    user_text = (
        f"{message}\n\nNode: {node_id}"
        if not prior_text
        else f"{message}\n\nPrior agent output:\n{prior_text}\n\nNode: {node_id}"
    )
    resp = bedrock.converse(
        modelId=_MODEL_ID,
        system=[{"text": definition["instructions"]}],
        messages=[{"role": "user", "content": [{"text": user_text}]}],
        inferenceConfig={"maxTokens": 1024, "temperature": 0.2},
    )
    text = "".join(
        part.get("text", "")
        for part in resp.get("output", {}).get("message", {}).get("content", [])
    ).strip()
    usage = resp.get("usage") or {}
    return {
        "reply": text,
        "output_markdown": text,
        "provider": "aws",
        "agent": agent_id,
        "nodeId": node_id,
        "model": {
            "deployment": _MODEL_ID,
            "provider": "aws-bedrock",
            "region": _BEDROCK_REGION,
            "displayName": definition["display_name"],
        },
        "usage": {
            "promptTokens": usage.get("inputTokens"),
            "completionTokens": usage.get("outputTokens"),
            "totalTokens": usage.get("totalTokens"),
        },
        "trace": [{"step": "lambda_bedrock_converse", "status": "ok", "modelId": _MODEL_ID}],
        "tools": [],
        "mcps": [],
        "skills": [],
    }


def _set_node(
    event: dict[str, Any],
    node_id: str,
    status: str,
    *,
    input_data: Any = None,
    output: Any = None,
    run_status: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    run_id = str(event.get("runId") or "")
    if not run_id:
        raise RuntimeError("runId is required")
    run = _get_run(run_id)
    nodes = run.setdefault("nodes", [])
    node = next((n for n in nodes if n.get("id") == node_id), None)
    if node is None:
        node = {"id": node_id, "label": node_id.replace("_", " "), "status": "Pending"}
        nodes.append(node)

    now = _now()
    if status in ("Running", "Waiting_HITL", "Paused"):
        node["startedAt"] = node.get("startedAt") or now
        node.pop("endedAt", None)
        node.pop("durationMs", None)
    else:
        node["startedAt"] = node.get("startedAt") or now
        node["endedAt"] = now
        try:
            start = datetime.fromisoformat(str(node["startedAt"]).replace("Z", "+00:00"))
            end = datetime.fromisoformat(now.replace("Z", "+00:00"))
            node["durationMs"] = max(0, int((end - start).total_seconds() * 1000))
        except Exception:
            node["durationMs"] = 0

    node["status"] = status
    if input_data is not None:
        node["input"] = input_data
    if output is not None:
        node["output"] = output
    node.update(extra)

    if run_status:
        run["status"] = run_status
    if status in ("Succeeded", "Failed", "Skipped", "Cancelled"):
        run["paused"] = False
    run["updatedAt"] = now
    execution_arn = event.get("executionArn")
    if execution_arn:
        run["providerRun"] = {
            "provider": "aws",
            "delegated": True,
            "executionArn": execution_arn,
            "stateMachine": os.getenv("STATE_MACHINE_NAME", ""),
        }
        run["logicApp"] = run["providerRun"]

    _put_run(run)
    _put_checkpoint(run_id, node_id, status, node)
    return {"ok": True, "runId": run_id, "nodeId": node_id, "status": status}


def _handle_agent(event: dict[str, Any]) -> dict[str, Any]:
    node_id = str(event.get("nodeId") or "Node1_Triage")
    agent_id = str(event.get("agentId") or "triage-router-agent")
    message = str(event.get("message") or "")
    _set_node(event, node_id, "Running", input_data={"message": message, "agent": agent_id})
    result = _invoke_model(
        agent_id=agent_id,
        message=message,
        prior=event.get("prior"),
        node_id=node_id,
    )
    _set_node(
        event,
        node_id,
        "Succeeded",
        input_data={"message": message, "agent": agent_id},
        output=result,
        toolExecutions=[],
        policy={"gateway": "allowed", "correlationId": event.get("correlationId") or ""},
    )
    return result


def _handle_hitl_wait(event: dict[str, Any]) -> dict[str, Any]:
    token = event.get("taskToken")
    if not token:
        raise RuntimeError("taskToken is required for HITL wait")
    node_id = str(event.get("nodeId") or "Wait_For_HITL_Callback")
    run_id = str(event.get("runId") or "")
    run = _get_run(run_id)
    run["hitl"] = {
        "taskToken": token,
        "taskTokenProvider": "aws",
        "taskTokenReceivedAt": _now(),
        "reviewerOids": event.get("reviewerOids") or [],
        "reviewerRoles": event.get("reviewerRoles") or [],
        "requiredInput": ["decision", "notes"],
        "message": event.get("message") or "Awaiting human approval / input",
    }
    _put_run(run)
    return _set_node(
        event,
        node_id,
        "Waiting_HITL",
        input_data=run["hitl"],
        output=None,
        run_status="Waiting_HITL",
    )


def _handle_join(event: dict[str, Any]) -> dict[str, Any]:
    node_id = str(event.get("nodeId") or "Join_Parallel_Findings")
    return _set_node(
        event,
        node_id,
        "Succeeded",
        input_data={"parallel": True},
        output={k: v for k, v in event.items() if k not in ("mode", "runId", "nodeId", "executionArn")},
    )


def _handle_skip(event: dict[str, Any]) -> dict[str, Any]:
    node_id = str(event.get("nodeId") or "")
    if not node_id:
        return {"ok": True, "skipped": []}
    result = _set_node(event, node_id, "Skipped", input_data={"skipped": True})
    for extra in event.get("skipNodes") or []:
        _set_node(event, str(extra), "Skipped", input_data={"skipped": True})
    return result


def _handle_final(event: dict[str, Any]) -> dict[str, Any]:
    node_id = str(event.get("nodeId") or "Final_Approved")
    status = str(event.get("status") or "Succeeded")
    for skipped in event.get("skipNodes") or []:
        _set_node(event, str(skipped), "Skipped", input_data={"skipped": True})
    result = _set_node(
        event,
        node_id,
        "Succeeded",
        input_data={"branch": event.get("branch") or "approve"},
        output={
            "status": status,
            "branch": event.get("branch") or "approve",
            "reason": event.get("reason") or "",
            "result": event.get("output"),
            "hitl": event.get("hitl"),
        },
        run_status=status,
    )
    return {**result, "status": status, "branch": event.get("branch")}


def _handle_reroute(event: dict[str, Any]) -> dict[str, Any]:
    run_id = str(event.get("runId") or "")
    path = str(event.get("path") or "A").upper()
    run = _get_run(run_id)
    run["path"] = path
    run["status"] = "Running"
    run["paused"] = False
    run["hitl"] = {
        **(run.get("hitl") or {}),
        "lastDecision": "reroute",
        "notes": event.get("notes") or "",
    }
    _put_run(run)
    return _set_node(
        event,
        str(event.get("nodeId") or "Wait_For_HITL_Callback"),
        "Succeeded",
        input_data={"pathOverride": path, "notes": event.get("notes") or ""},
        output={"decision": "reroute", "path": path},
        run_status="Running",
    )


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Step Functions task entry point."""
    mode = str((event or {}).get("mode") or "agent")
    if mode == "agent":
        return _handle_agent(event)
    if mode == "hitl-wait":
        return _handle_hitl_wait(event)
    if mode == "join":
        return _handle_join(event)
    if mode == "skip":
        return _handle_skip(event)
    if mode == "final":
        return _handle_final(event)
    if mode == "reroute":
        return _handle_reroute(event)
    raise RuntimeError(f"Unknown Lambda mode: {mode}")

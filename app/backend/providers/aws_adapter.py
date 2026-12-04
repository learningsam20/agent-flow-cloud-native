"""AWS provider adapter - real AWS SDK integrations, env-configured, no simulation."""
from __future__ import annotations

import json
import os
from typing import Any

from botocore.config import Config

from aws_runtime import aws_client, aws_region, bedrock_region


def _json_env(name: str, default: Any):
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _local_agent_definitions() -> list[dict[str, Any]]:
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    defs = root / "agents" / "definitions"
    if not defs.exists():
        return []
    return [
        {"id": p.stem, "name": p.stem, "source": "local-definition"}
        for p in sorted(defs.glob("*.yaml"))
    ]


class AwsProviderAdapter:
    name = "aws"

    def _region(self) -> str:
        return bedrock_region()

    def _aws_region(self) -> str:
        return aws_region()

    def _boto(self, service: str, *, region_name: str | None = None):
        return aws_client(
            service,
            region_name=region_name,
            config=Config(retries={"max_attempts": 3, "mode": "standard"}),
        )

    def _guardrail_config(self) -> dict[str, Any] | None:
        guardrail_id = (os.getenv("AWS_BEDROCK_GUARDRAIL_ID") or "").strip()
        guardrail_version = (os.getenv("AWS_BEDROCK_GUARDRAIL_VERSION") or "").strip()
        if not guardrail_id or not guardrail_version:
            return None
        return {"guardrailIdentifier": guardrail_id, "guardrailVersion": guardrail_version}

    def validate_config(self) -> list[str]:
        missing = []
        agent_ready = bool(os.getenv("AWS_BEDROCK_AGENT_ID") and os.getenv("AWS_BEDROCK_AGENT_ALIAS_ID"))
        if not agent_ready and not os.getenv("AWS_BEDROCK_MODEL_ID"):
            missing.append("AWS_BEDROCK_AGENT_ID+AWS_BEDROCK_AGENT_ALIAS_ID or AWS_BEDROCK_MODEL_ID")
        return missing

    def capabilities(self) -> dict[str, Any]:
        return {
            "provider": "aws",
            "agentRuntime": "Amazon Bedrock Agents / Bedrock Runtime",
            "orchestration": "AWS Step Functions",
            "tools": "Lambda / MCP / API Gateway",
            "historyStore": "DynamoDB",
            "secrets": "Secrets Manager / SSM Parameter Store",
            "observability": "CloudWatch Logs / X-Ray",
            "cloudWatchLogGroup": os.getenv("AWS_CLOUDWATCH_LOG_GROUP") or None,
            "region": self._aws_region(),
            "bedrockRegion": self._region(),
            "model": os.getenv("AWS_BEDROCK_MODEL_ID") or None,
            "guardrails": bool(self._guardrail_config()),
            "auth": "aws-default-credential-chain",
            "sync": True,
        }

    async def list_agents(self) -> list[dict[str, Any]]:
        """Return the canonical local agents, enriched with Bedrock Agent ids when names match.

        Provider-discovered agents are not exposed as new chat agents because the
        shared ACL/workflow catalog is keyed by the canonical local agent ids.
        """
        agents = _local_agent_definitions()
        by_name = {a["id"]: a for a in agents}
        try:
            client = self._boto("bedrock-agent", region_name=self._region())
            paginator = client.get_paginator("list_agents")
            for page in paginator.paginate():
                for summary in page.get("agentSummaries", []):
                    name = summary.get("agentName")
                    local = by_name.get(name)
                    if local is not None:
                        local.update({
                            "source": "aws-bedrock-agent",
                            "bedrockAgentId": summary.get("agentId"),
                            "state": summary.get("agentStatus"),
                        })
        except Exception:
            # Missing permission/Bedrock Agents is not fatal; local definitions still work.
            pass
        return agents

    async def sync_catalog(self) -> dict[str, Any]:
        # Sync Step Functions state machines by the AWS_SFN_STATE_MACHINE_ARNS mapping.
        flows = []
        errors = []
        arns = _json_env("AWS_SFN_STATE_MACHINE_ARNS", {})
        arn_to_flow = {v: k for k, v in arns.items()} if isinstance(arns, dict) else {}
        try:
            sfn = self._boto("stepfunctions")
            paginator = sfn.get_paginator("list_state_machines")
            for page in paginator.paginate():
                for sm in page.get("stateMachines", []):
                    arn = sm.get("stateMachineArn")
                    if arn_to_flow and arn not in arn_to_flow:
                        continue
                    name = sm.get("name")
                    flow_id = arn_to_flow.get(arn) or name
                    flows.append({
                        "id": flow_id,
                        "name": name,
                        "source": "aws-step-functions",
                        "stateMachineArn": arn,
                        "type": sm.get("type"),
                    })
        except Exception as exc:
            errors.append(str(exc))
        result = {
            "provider": "aws",
            "agents": await self.list_agents(),
            "flows": flows,
            "errors": errors,
            "region": self._aws_region(),
            "syncedAt": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        }
        try:
            from catalog_sync import save_sync_cache

            save_sync_cache(result)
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
        # Real Bedrock Agent invocation when agent+alias configured; else Bedrock Converse model fallback.
        session = session_id or correlation_id
        agent_alias = (os.getenv("AWS_BEDROCK_AGENT_ALIAS_ID") or "").strip()
        bedrock_agent_id = (os.getenv("AWS_BEDROCK_AGENT_ID") or "").strip()
        if bedrock_agent_id and agent_alias:
            return self._invoke_bedrock_agent(
                agent_id=agent_id,
                message=message,
                user=user,
                session=session,
                bedrock_agent_id=bedrock_agent_id,
                agent_alias=agent_alias,
            )

        model_id = os.getenv("AWS_BEDROCK_MODEL_ID")
        if not model_id:
            raise RuntimeError("Set AWS_BEDROCK_AGENT_ID+AWS_BEDROCK_AGENT_ALIAS_ID or AWS_BEDROCK_MODEL_ID")
        return self._invoke_converse(
            agent_id=agent_id,
            message=message,
            session=session,
            model_id=model_id,
            history=history or [],
        )

    def _invoke_bedrock_agent(
        self,
        *,
        agent_id: str,
        message: str,
        user: Any,
        session: str,
        bedrock_agent_id: str,
        agent_alias: str,
    ) -> dict[str, Any]:
        runtime = self._boto("bedrock-agent-runtime", region_name=self._region())
        kwargs: dict[str, Any] = {
            "agentId": bedrock_agent_id,
            "agentAliasId": agent_alias,
            "sessionId": session,
            "inputText": message,
            "sessionState": {
                "sessionAttributes": {
                    "userOid": getattr(user, "oid", "") or "",
                    "agentId": agent_id,
                }
            },
            "endSession": False,
        }
        guardrail = self._guardrail_config()
        if guardrail:
            kwargs["guardrailConfiguration"] = guardrail
        resp = runtime.invoke_agent(**kwargs)
        chunks: list[str] = []
        for event in resp.get("completion", []):
            for key in (
                "accessDeniedException",
                "internalServerException",
                "throttlingException",
                "validationException",
                "dependencyFailedException",
                "badGatewayException",
                "resourceNotFoundException",
                "modelNotReadyException",
            ):
                if key in event:
                    detail = event[key]
                    raise RuntimeError(f"Bedrock agent invoke failed ({key}): {detail}")
            chunk = event.get("chunk") or {}
            if "bytes" in chunk:
                chunks.append(chunk["bytes"].decode("utf-8", errors="ignore"))
            if event.get("returnControl"):
                # Return-control flows need an action-group round trip; this control plane
                # does not register action groups, so fail clearly instead of returning empty text.
                raise RuntimeError("Bedrock agent requested returnControl; configure action groups or use model fallback")
        text = "".join(chunks).strip()
        if not text:
            raise RuntimeError("Bedrock agent returned an empty completion")
        return {
            "reply": text,
            "output_markdown": text,
            "provider": "aws",
            "agent": agent_id,
            "sessionId": session,
            "model": {
                "deployment": bedrock_agent_id,
                "provider": "aws-bedrock-agent",
                "aliasId": agent_alias,
                "region": self._region(),
            },
            "trace": [{"step": "bedrock_invoke_agent", "status": "ok", "agentId": bedrock_agent_id, "agentAliasId": agent_alias}],
            "tools": [],
            "mcps": [],
            "skills": [],
        }

    def _invoke_converse(
        self,
        *,
        agent_id: str,
        message: str,
        session: str,
        model_id: str,
        history: list[dict[str, Any]],
    ) -> dict[str, Any]:
        runtime = self._boto("bedrock-runtime", region_name=self._region())
        msgs = []
        for h in history:
            role = h.get("role")
            content = h.get("content")
            if role in ("user", "assistant") and content:
                msgs.append({"role": role, "content": [{"text": str(content)}]})
        msgs.append({"role": "user", "content": [{"text": message}]})
        kwargs: dict[str, Any] = {
            "modelId": model_id,
            "messages": msgs,
            "inferenceConfig": {"maxTokens": 1024, "temperature": 0.2},
        }
        guardrail = self._guardrail_config()
        if guardrail:
            kwargs["guardrailConfig"] = guardrail
        resp = runtime.converse(**kwargs)
        text = "".join(
            c.get("text", "")
            for c in resp.get("output", {}).get("message", {}).get("content", [])
        ).strip()
        usage = resp.get("usage", {})
        return {
            "reply": text,
            "output_markdown": text,
            "provider": "aws",
            "agent": agent_id,
            "sessionId": session,
            "model": {
                "deployment": model_id,
                "provider": "aws-bedrock",
                "region": self._region(),
            },
            "usage": {
                "promptTokens": usage.get("inputTokens"),
                "completionTokens": usage.get("outputTokens"),
                "totalTokens": usage.get("totalTokens"),
            },
            "trace": [{"step": "bedrock_converse", "status": "ok", "modelId": model_id}],
            "tools": [],
            "mcps": [],
            "skills": [],
        }

    async def trigger_workflow(self, *, flow_id: str, run: dict[str, Any], user: Any) -> dict[str, Any] | None:
        """Start the deployed Standard state machine when one is configured.

        The Lambdas perform the real agent work and write run state to DynamoDB,
        so no public control-plane URL is required. Without a configured ARN,
        the local in-app orchestrator remains the fallback.
        """
        arns = _json_env("AWS_SFN_STATE_MACHINE_ARNS", {})
        arn = arns.get(flow_id) if isinstance(arns, dict) else None
        if not arn:
            return None
        sfn = self._boto("stepfunctions")
        resp = sfn.start_execution(
            stateMachineArn=arn,
            name=f"af-{run['id'][:24]}".replace("_", "-"),
            input=json.dumps({
                "runId": run["id"],
                "flowId": flow_id,
                "message": run.get("message"),
                "pathHint": run.get("pathHint") or run.get("path_hint") or run.get("path") or "A",
                "userOid": user.oid,
                "roles": list(user.roles or []),
                "correlationId": run.get("correlationId"),
                "hitlReviewerOids": list(run.get("hitlReviewerOids") or []),
                "hitlReviewerRoles": list(run.get("hitlReviewerRoles") or []),
            }),
        )
        return {
            "provider": "aws",
            "delegated": True,
            "executionArn": resp.get("executionArn"),
            "stateMachineArn": arn,
            "startDate": str(resp.get("startDate")),
        }

    async def get_run_status(self, *, run: dict[str, Any]) -> dict[str, Any] | None:
        arn = ((run.get("providerRun") or {}).get("executionArn"))
        if not arn:
            return None
        sfn = self._boto("stepfunctions")
        resp = sfn.describe_execution(executionArn=arn)
        return {"provider": "aws", "status": resp.get("status"), "output": resp.get("output"), "executionArn": arn}

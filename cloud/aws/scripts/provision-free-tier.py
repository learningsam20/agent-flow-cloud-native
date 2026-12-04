#!/usr/bin/env python3
"""Provision free-tier-friendly DynamoDB tables for Agent Flow on AWS.

Uses the same profile/credentials as the app (.env). Idempotent: existing tables
are left as-is. New tables use on-demand billing and TTL on ``expiresAt``.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "app" / "backend"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env", override=True)

from aws_runtime import aws_client  # noqa: E402


def main() -> int:
    ddb = aws_client("dynamodb")
    names = [
        os.getenv("AWS_DYNAMODB_TABLE_RUNS") or "agentflow-runs",
        os.getenv("AWS_DYNAMODB_TABLE_CHECKPOINTS") or "agentflow-checkpoints",
        os.getenv("AWS_DYNAMODB_TABLE_LEARNINGS") or "agentflow-learnings",
    ]
    created: list[str] = []
    for name in names:
        try:
            ddb.describe_table(TableName=name)
            print(f"{name}: exists")
        except ddb.exceptions.ResourceNotFoundException:
            ddb.create_table(
                TableName=name,
                AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
                KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
                BillingMode="PAY_PER_REQUEST",
                Tags=[
                    {"Key": "Project", "Value": "agent-flow"},
                    {"Key": "Environment", "Value": os.getenv("ENVIRONMENT", "dev")},
                    {"Key": "ManagedBy", "Value": "agent-flow"},
                ],
            )
            created.append(name)
            print(f"{name}: created (on-demand)")

    if created:
        for name in created:
            ddb.get_waiter("table_exists").wait(TableName=name)

    for name in names:
        ttl = ddb.describe_time_to_live(TableName=name).get("TimeToLiveDescription", {})
        if ttl.get("TimeToLiveStatus") != "ENABLED" or ttl.get("AttributeName") != "expiresAt":
            ddb.update_time_to_live(
                TableName=name,
                TimeToLiveSpecification={"Enabled": True, "AttributeName": "expiresAt"},
            )
            print(f"{name}: TTL enabled on expiresAt")
        else:
            print(f"{name}: TTL already enabled")

    print("DynamoDB free-tier-friendly setup complete. Step Functions: use Standard workflows; local runs stay in-app.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

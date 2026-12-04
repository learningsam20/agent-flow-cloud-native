#!/usr/bin/env python3
"""Deploy Agent Flow AWS Lambda + Standard Step Functions from .env.

Idempotent: creates/updates IAM roles, the shared tool Lambda, and three
Standard state machines. ARNs are written back to .env / .env.example.
"""
from __future__ import annotations

import io
import json
import os
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "app" / "backend"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env", override=True)

import boto3  # noqa: E402

REGION = os.getenv("AWS_REGION") or "us-east-1"
BEDROCK_REGION = os.getenv("AWS_BEDROCK_REGION") or REGION
PROFILE = os.getenv("AWS_PROFILE") or None
ENVIRONMENT = os.getenv("ENVIRONMENT") or "dev"
MODEL_ID = (os.getenv("AWS_BEDROCK_MODEL_ID") or "").strip()

TABLES = [
    os.getenv("AWS_DYNAMODB_TABLE_RUNS") or "agentflow-runs",
    os.getenv("AWS_DYNAMODB_TABLE_CHECKPOINTS") or "agentflow-checkpoints",
    os.getenv("AWS_DYNAMODB_TABLE_LEARNINGS") or "agentflow-learnings",
]

FLOW_FILES = {
    "multi-agent-flow": ROOT / "cloud/aws/workflows/step-functions/multi-agent-flow.asl.json",
    "security-incident-flow": ROOT / "cloud/aws/workflows/step-functions/security-incident-flow.asl.json",
    "finops-approval-flow": ROOT / "cloud/aws/workflows/step-functions/finops-approval-flow.asl.json",
}

LAMBDA_ROLE = f"agent-flow-lambda-{ENVIRONMENT}"
SFN_ROLE = f"agent-flow-stepfunctions-{ENVIRONMENT}"
LAMBDA_FUNCTION = f"agent-flow-agent-tools-{ENVIRONMENT}"


def _env_value(path: Path, key: str) -> str:
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == key:
            return v.split(" #", 1)[0].strip()
    return ""


def _write_env(path: Path, values: dict[str, str]) -> None:
    lines = path.read_text().splitlines()
    for key, value in values.items():
        needle = f"{key}="
        for i, line in enumerate(lines):
            if line.strip().startswith(needle):
                indent = line[: len(line) - len(line.lstrip())]
                lines[i] = f"{indent}{key}={value}"
                break
        else:
            lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n")


def _policy(session: boto3.Session, *, name: str, trust: dict, statements: list[dict]) -> str:
    iam = session.client("iam")
    try:
        role = iam.create_role(
            RoleName=name,
            AssumeRolePolicyDocument=json.dumps(trust),
            Description=f"Agent Flow {name}",
            Tags=[{"Key": "Project", "Value": "agent-flow"}, {"Key": "Environment", "Value": ENVIRONMENT}],
        )
        print(f"IAM role {name}: created")
    except iam.exceptions.EntityAlreadyExistsException:
        role = iam.get_role(RoleName=name)
        print(f"IAM role {name}: exists")
    arn = role["Role"]["Arn"]
    iam.put_role_policy(
        RoleName=name,
        PolicyName=f"{name}-policy",
        PolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": statements}),
    )
    return arn


def _lambda_zip() -> bytes:
    buf = io.BytesIO()
    handler = ROOT / "cloud/aws/lambda/agent-tools/handler.py"
    defs = ROOT / "agents/definitions"
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(handler, "handler.py")
        for p in sorted(defs.glob("*.yaml")):
            z.write(p, f"agents/definitions/{p.name}")
    return buf.getvalue()


def main() -> int:
    if not MODEL_ID:
        print("AWS_BEDROCK_MODEL_ID is required in .env")
        return 1

    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    account = session.client("sts").get_caller_identity()["Account"]
    print(f"AWS account {account}, region {REGION}, profile {PROFILE or 'default'}")

    trust_lambda = {
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Allow", "Principal": {"Service": "lambda.amazonaws.com"}, "Action": "sts:AssumeRole"}],
    }
    trust_sfn = {
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Allow", "Principal": {"Service": "states.amazonaws.com"}, "Action": "sts:AssumeRole"}],
    }

    table_arns = [f"arn:aws:dynamodb:{REGION}:{account}:table/{name}" for name in TABLES]
    lambda_policy = [
        {
            "Effect": "Allow",
            "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
            "Resource": "*",
        },
        {
            "Effect": "Allow",
            "Action": ["bedrock:InvokeModel"],
            "Resource": [
                f"arn:aws:bedrock:{BEDROCK_REGION}::foundation-model/*",
                f"arn:aws:bedrock:{BEDROCK_REGION}:{account}:inference-profile/*",
            ],
        },
        {
            "Effect": "Allow",
            "Action": ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:DescribeTable"],
            "Resource": table_arns,
        },
    ]
    lambda_role_arn = _policy(session, name=LAMBDA_ROLE, trust=trust_lambda, statements=lambda_policy)
    time.sleep(10)

    lam = session.client("lambda")
    code = _lambda_zip()
    env_vars = {
        "Variables": {
            "BEDROCK_REGION": BEDROCK_REGION,
            "BEDROCK_MODEL_ID": MODEL_ID,
            "DYNAMODB_RUNS_TABLE": TABLES[0],
            "DYNAMODB_CHECKPOINTS_TABLE": TABLES[1],
            "DYNAMODB_LEARNINGS_TABLE": TABLES[2],
            "DYNAMODB_TTL_DAYS": _env_value(ROOT / ".env", "AWS_DYNAMODB_TTL_DAYS") or "30",
            "ENVIRONMENT": ENVIRONMENT,
        }
    }
    exists = True
    try:
        lam.get_function(FunctionName=LAMBDA_FUNCTION)
    except lam.exceptions.ResourceNotFoundException:
        exists = False

    if exists:
        lam.update_function_code(FunctionName=LAMBDA_FUNCTION, ZipFile=code, Publish=False)
        # Lambda allows one configuration update at a time; wait for the code update to settle.
        time.sleep(15)
        lam.update_function_configuration(
            FunctionName=LAMBDA_FUNCTION,
            Role=lambda_role_arn,
            Runtime="python3.12",
            Handler="handler.lambda_handler",
            Timeout=180,
            MemorySize=256,
            Environment=env_vars,
        )
        print(f"Lambda {LAMBDA_FUNCTION}: updated")
    else:
        lam.create_function(
            FunctionName=LAMBDA_FUNCTION,
            Role=lambda_role_arn,
            Runtime="python3.12",
            Handler="handler.lambda_handler",
            Code={"ZipFile": code},
            Timeout=180,
            MemorySize=256,
            Environment=env_vars,
            Tags={"Project": "agent-flow", "Environment": ENVIRONMENT},
        )
        print(f"Lambda {LAMBDA_FUNCTION}: created")
    time.sleep(5)

    fn = lam.get_function(FunctionName=LAMBDA_FUNCTION)
    lambda_arn = fn["Configuration"]["FunctionArn"]
    print(f"Lambda ARN: {lambda_arn}")

    sfn_policy = [
        {
            "Effect": "Allow",
            "Action": ["lambda:InvokeFunction"],
            "Resource": [lambda_arn, f"{lambda_arn}:*"],
        },
        {
            "Effect": "Allow",
            "Action": ["logs:CreateLogDelivery", "logs:GetLogDelivery", "logs:UpdateLogDelivery", "logs:DeleteLogDelivery", "logs:ListLogDeliveries", "logs:PutResourcePolicy", "logs:DescribeResourcePolicies", "logs:DescribeLogGroups"],
            "Resource": "*",
        },
    ]
    sfn_role_arn = _policy(session, name=SFN_ROLE, trust=trust_sfn, statements=sfn_policy)
    time.sleep(10)

    sfn = session.client("stepfunctions")
    existing = {
        sm["name"]: sm["stateMachineArn"]
        for sm in sfn.list_state_machines()["stateMachines"]
    }

    arns: dict[str, str] = {}
    for flow_id, path in FLOW_FILES.items():
        definition = path.read_text().replace("${AGENT_LAMBDA_ARN}", lambda_arn)
        # Validate before create/update so bad ASL never reaches the account.
        validation = sfn.validate_state_machine_definition(definition=definition, type="STANDARD")
        if validation.get("result") != "OK":
            diagnostics = json.dumps(validation.get("diagnostics") or [], indent=2)
            raise RuntimeError(f"Invalid ASL for {flow_id}: {diagnostics}")
        name = f"agent-flow-{flow_id}-{ENVIRONMENT}"
        if name in existing:
            arn = existing[name]
            sfn.update_state_machine(stateMachineArn=arn, definition=definition, roleArn=sfn_role_arn)
            print(f"State machine {name}: updated")
        else:
            arn = sfn.create_state_machine(
                name=name,
                definition=definition,
                roleArn=sfn_role_arn,
                type="STANDARD",
                tags=[{"key": "Project", "value": "agent-flow"}, {"key": "Environment", "value": ENVIRONMENT}],
            )["stateMachineArn"]
            print(f"State machine {name}: created")
        arns[flow_id] = arn

    env_values = {
        "AWS_SFN_STATE_MACHINE_ARNS": json.dumps(arns, separators=(",", ":")),
        "AWS_LAMBDA_AGENT_FUNCTION": LAMBDA_FUNCTION,
        "AWS_LAMBDA_AGENT_FUNCTION_ARN": lambda_arn,
    }
    example_values = {
        "AWS_SFN_STATE_MACHINE_ARNS": "{}",
        "AWS_LAMBDA_AGENT_FUNCTION": "agent-flow-agent-tools-dev",
        "AWS_LAMBDA_AGENT_FUNCTION_ARN": "arn:aws:lambda:REGION:ACCOUNT:function:agent-flow-agent-tools-dev",
    }
    _write_env(ROOT / ".env", env_values)
    _write_env(ROOT / ".env.example", example_values)
    print("ARNs written to .env; placeholders kept in .env.example")
    print(json.dumps(env_values, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

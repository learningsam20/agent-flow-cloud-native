"""Resolve secret references from env using cloud secret managers. No hardcoding."""
from __future__ import annotations

import base64
import json
import os
from functools import lru_cache


# Reference formats:
#   GCP Secret Manager : sm://projects/<p>/secrets/<s>/versions/<v>
#                        sm://<secret>[#version]
#   AWS Secrets Manager: secretsmanager://<secret-id-or-arn>[#jsonKey]
#                        aws-sm://<secret-id-or-arn>[#jsonKey]
#   AWS SSM Parameter  : ssm://<parameter-name-or-path>
#                        aws-ssm://<parameter-name-or-path>
def resolve_env(name: str, default: str | None = None) -> str | None:
    val = os.getenv(name)
    if val is None or val == "":
        return default
    return resolve_value(val)


def resolve_value(val: str) -> str:
    if not isinstance(val, str):
        return val
    if val.startswith("sm://"):
        return _resolve_gcp_secret(val)
    if val.startswith(("secretsmanager://", "aws-sm://")):
        return _resolve_aws_secret(val)
    if val.startswith(("ssm://", "aws-ssm://")):
        return _resolve_aws_ssm(val)
    return val


@lru_cache(maxsize=128)
def _resolve_gcp_secret(ref: str) -> str:
    # sm://projects/<p>/secrets/<s>/versions/<v>
    # sm://<secret>  (uses GCP_PROJECT_ID, version latest)
    # sm://<secret>#<version>
    from google.cloud import secretmanager
    import google.auth

    ref_body = ref[len("sm://"):]
    project = os.getenv("GCP_PROJECT_ID") or os.getenv("GCP_SECRET_MANAGER_PROJECT")
    if ref_body.startswith("projects/"):
        name = ref_body
    else:
        secret, _, version = ref_body.partition("#")
        version = version or "latest"
        if not project:
            _, project = google.auth.default()
        if not project:
            raise RuntimeError("GCP_PROJECT_ID required for sm://<secret> reference")
        name = f"projects/{project}/secrets/{secret}/versions/{version}"
    creds, adc_project = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    client = secretmanager.SecretManagerServiceClient(credentials=creds)
    resp = client.access_secret_version(request={"name": name})
    return resp.payload.data.decode("utf-8")


@lru_cache(maxsize=128)
def _resolve_aws_secret(ref: str) -> str:
    """Read an AWS Secrets Manager secret.

    Supports ``secretsmanager://<name-or-arn>`` and an optional ``#key`` suffix
    to select a field from a JSON secret, e.g. ``secretsmanager://afa/db#password``.
    """
    from aws_runtime import aws_client

    body = ref.split("://", 1)[1]
    secret_id, _, json_key = body.partition("#")
    if not secret_id:
        raise RuntimeError("Secrets Manager reference must include a secret id")
    client = aws_client("secretsmanager")
    resp = client.get_secret_value(SecretId=secret_id)
    if resp.get("SecretString") is not None:
        raw = resp["SecretString"]
    elif resp.get("SecretBinary") is not None:
        binary = resp["SecretBinary"]
        raw = binary.decode("utf-8") if isinstance(binary, bytes) else base64.b64decode(binary).decode("utf-8")
    else:
        raise RuntimeError(f"Secret {secret_id} has no SecretString/SecretBinary")
    if json_key:
        return str(json.loads(raw)[json_key])
    return raw


@lru_cache(maxsize=128)
def _resolve_aws_ssm(ref: str) -> str:
    """Read an AWS SSM Parameter Store value with decryption enabled."""
    from aws_runtime import aws_client

    name = ref.split("://", 1)[1]
    if not name:
        raise RuntimeError("SSM reference must include a parameter name")
    # SSM parameter names normally start with '/'; accept both forms.
    if not name.startswith("/") and not name.startswith("arn:"):
        name = "/" + name
    client = aws_client("ssm")
    resp = client.get_parameter(Name=name, WithDecryption=True)
    return resp["Parameter"]["Value"]

"""Shared boto3 session/client factory for the AWS provider.

Keeps credential resolution consistent across the adapter, history store, and
secret resolver: explicit env keys when present, otherwise the normal boto3
chain (profile / SSO / instance role / container role).
"""
from __future__ import annotations

import os


def aws_region() -> str:
    """General AWS region (DynamoDB, Step Functions, Secrets Manager, SSM)."""
    return os.getenv("AWS_REGION") or os.getenv("AWS_BEDROCK_REGION") or "us-east-1"


def bedrock_region() -> str:
    """Bedrock can be pinned to a different region than the rest of the stack."""
    return os.getenv("AWS_BEDROCK_REGION") or aws_region()


def aws_session(region_name: str | None = None):
    import boto3

    # An empty AWS_PROFILE in .env shadows boto3's normal credential chain and
    # produces "The config profile () could not be found". Remove only empties.
    profile = (os.getenv("AWS_PROFILE") or "").strip()
    if not profile:
        os.environ.pop("AWS_PROFILE", None)
    if not (os.getenv("AWS_DEFAULT_PROFILE") or "").strip():
        os.environ.pop("AWS_DEFAULT_PROFILE", None)

    return boto3.Session(
        profile_name=profile or None,
        region_name=region_name or aws_region(),
        aws_access_key_id=(os.getenv("AWS_ACCESS_KEY_ID") or "").strip() or None,
        aws_secret_access_key=(os.getenv("AWS_SECRET_ACCESS_KEY") or "").strip() or None,
        aws_session_token=(os.getenv("AWS_SESSION_TOKEN") or "").strip() or None,
    )


def aws_client(service: str, *, region_name: str | None = None, config=None):
    kwargs = {"region_name": region_name or aws_region()}
    if config is not None:
        kwargs["config"] = config
    return aws_session(region_name=region_name).client(service, **kwargs)


def aws_resource(service: str, *, region_name: str | None = None):
    return aws_session(region_name=region_name).resource(service)

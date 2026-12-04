"""Environment-driven runtime configuration. No secrets, no hardcoding, no simulation."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
load_dotenv(ROOT / ".env.generated", override=True)


def env(name: str, default: str | None = None) -> str | None:
    val = os.getenv(name)
    if val is None or val == "":
        return default
    # Resolve cloud secret-manager references (GCP sm://, AWS secretsmanager:// / ssm://).
    # Plain values pass through unchanged.
    try:
        from secret_resolver import resolve_value

        return resolve_value(val)
    except Exception:
        return val


def env_bool(name: str, default: bool = False) -> bool:
    val = env(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def env_json(name: str, default: Any) -> Any:
    raw = env(name)
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


@dataclass
class Settings:
    provider: str = field(default_factory=lambda: (env("CLOUD_PROVIDER", "azure") or "azure").lower())
    project_name: str = field(default_factory=lambda: env("PROJECT_NAME", "agent-flow-platform") or "agent-flow-platform")
    environment: str = field(default_factory=lambda: env("ENVIRONMENT", "dev") or "dev")
    data_dir: Path = field(default_factory=lambda: Path(env("AFA_DATA_DIR", str(ROOT / ".data")) or str(ROOT / ".data")))
    frontend_port: int = field(default_factory=lambda: int(env("WEBAPP_FRONTEND_PORT", "5748") or "5748"))
    backend_port: int = field(default_factory=lambda: int(env("WEBAPP_BACKEND_PORT", "5749") or "5749"))
    public_api_url: str = field(default_factory=lambda: env("PUBLIC_API_URL", "http://127.0.0.1:5749") or "http://127.0.0.1:5749")
    cors_allow_origins: list[str] = field(default_factory=lambda: [o.strip() for o in (env("CORS_ALLOW_ORIGINS", "http://localhost:5748") or "").split(",") if o.strip()])

    keycloak_url: str = field(default_factory=lambda: env("KEYCLOAK_URL", "http://localhost:5750") or "http://localhost:5750")
    keycloak_realm: str = field(default_factory=lambda: env("KEYCLOAK_REALM", "agent-flow") or "agent-flow")
    keycloak_client_id: str = field(default_factory=lambda: env("KEYCLOAK_CLIENT_ID", "afa-web") or "afa-web")
    keycloak_audience: str = field(default_factory=lambda: env("KEYCLOAK_API_AUDIENCE", "afa-api") or "afa-api")

    use_history_store: bool = field(default_factory=lambda: env_bool("USE_HISTORY_STORE", True))

    def validate(self) -> None:
        if self.provider not in {"azure", "aws", "gcp"}:
            raise ValueError("CLOUD_PROVIDER must be one of: azure, aws, gcp")
        self.data_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.validate()

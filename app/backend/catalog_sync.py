"""Provider-neutral catalog sync cache."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from config import settings

CACHE = settings.data_dir / 'catalog_sync.json'


def load_sync_cache() -> dict[str, Any]:
    if CACHE.exists():
        try:
            return json.loads(CACHE.read_text())
        except Exception:
            return {}
    # legacy azure cache
    legacy = settings.data_dir / 'azure_catalog.json'
    if legacy.exists():
        try:
            return json.loads(legacy.read_text())
        except Exception:
            return {}
    return {}


def save_sync_cache(payload: dict[str, Any]) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(payload, indent=2, default=str))

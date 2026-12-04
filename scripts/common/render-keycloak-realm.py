#!/usr/bin/env python3
"""Render the Keycloak realm import template from environment variables.

The template (`realm-agent-flow.json`) contains ${VAR} placeholders for
bootstrap user passwords. Rendered output is written next to it as
`realm-agent-flow.generated.json` (gitignored) and mounted by docker compose.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

PLACEHOLDER = re.compile(r"\$\{([A-Z0-9_]+)\}")


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: render-keycloak-realm.py <template> <output>", file=sys.stderr)
        return 2
    template = Path(sys.argv[1])
    output = Path(sys.argv[2])
    text = template.read_text()
    missing: list[str] = []

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        value = os.environ.get(key)
        if value is None:
            missing.append(key)
            return match.group(0)
        return value

    rendered = PLACEHOLDER.sub(replace, text)
    if missing:
        print(
            "Missing Keycloak realm env vars: " + ", ".join(sorted(set(missing))),
            file=sys.stderr,
        )
        return 1
    output.write_text(rendered)
    print(f"Rendered Keycloak realm -> {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

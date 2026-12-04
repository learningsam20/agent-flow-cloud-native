#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$ROOT"
"app/backend/.venv/bin/python" cloud/aws/scripts/provision-free-tier.py

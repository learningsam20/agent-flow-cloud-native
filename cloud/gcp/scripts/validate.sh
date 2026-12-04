#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$ROOT"
python3 scripts/common/validate-env.py
echo "Ensure GCP APIs/resources exist and .env contains GCP_PROJECT_ID/GCP_VERTEX_MODEL/GCP_WORKFLOWS."

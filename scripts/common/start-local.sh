#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
set -a; [ -f "$ROOT/.env" ] && source "$ROOT/.env"; set +a

(cd "$ROOT/app/backend" && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port "${WEBAPP_BACKEND_PORT:-5749}") &
API_PID=$!
(cd "$ROOT/app/frontend" && npm install && npm run dev -- --host 0.0.0.0 --port "${WEBAPP_FRONTEND_PORT:-5748}") &
UI_PID=$!

trap 'kill $API_PID $UI_PID 2>/dev/null || true' EXIT INT TERM
wait

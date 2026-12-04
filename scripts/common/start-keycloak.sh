#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
COMPOSE_FILE="$ROOT/cloud/azure/infra/keycloak/docker-compose.yml"
ENV_FILE="$ROOT/.env"

if [ ! -f "$ENV_FILE" ]; then
  echo "Missing $ENV_FILE; copy .env.example first." >&2
  exit 1
fi

python3 "$ROOT/scripts/common/render-keycloak-realm.py" \
  "$ROOT/cloud/azure/infra/keycloak/realm-agent-flow.json" \
  "$ROOT/cloud/azure/infra/keycloak/realm-agent-flow.generated.json"

echo "Starting Keycloak on http://localhost:5750 ..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d

for i in $(seq 1 30); do
  code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:5750/realms/${KEYCLOAK_REALM:-agent-flow}" 2>/dev/null || true)
  if [ "$code" = "200" ]; then
    echo "Keycloak ready: http://localhost:5750/realms/${KEYCLOAK_REALM:-agent-flow}"
    exit 0
  fi
  sleep 2
done

echo "Keycloak did not become ready in time; check: docker compose -f $COMPOSE_FILE logs -f" >&2
exit 1

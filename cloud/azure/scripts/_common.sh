#!/usr/bin/env bash
# Shared helpers for Agent Flow Azure lifecycle scripts.
# shellcheck disable=SC2034
set -euo pipefail

CLOUD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT_DIR="$(cd "${CLOUD_DIR}/../.." && pwd)"
ENV_FILE="${ENV_FILE:-${ROOT_DIR}/.env}"
GENERATED_ENV="${ROOT_DIR}/.env.generated"

log()  { printf '[%s] %s\n' "$(date -u +%H:%M:%SZ)" "$*"; }
info() { log "INFO  $*"; }
warn() { log "WARN  $*"; }
err()  { log "ERROR $*"; }
die()  { err "$*"; exit 1; }

require_cmd() {
  local c
  for c in "$@"; do
    command -v "$c" >/dev/null 2>&1 || die "Required command not found: $c"
  done
}

load_env() {
  if [[ ! -f "${ENV_FILE}" ]]; then
    die "Missing ${ENV_FILE}. Copy .env.example to .env and fill required values."
  fi
  set -a
  # shellcheck disable=SC1090
  source "${ENV_FILE}"
  set +a
  if [[ -f "${GENERATED_ENV}" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "${GENERATED_ENV}"
    set +a
  fi
  # Backward-compatible aliases: the shared app uses AZURE_* names, while these
  # legacy lifecycle scripts predate the namespace. New names win only when the
  # legacy variable is unset.
  : "${RESOURCE_GROUP_NAME:=${AZURE_RESOURCE_GROUP:-}}"
  : "${FUNCTION_APP_NAME:=${AZURE_FUNCTION_APP_NAME:-}}"
  : "${KEY_VAULT_NAME:=${AZURE_KEY_VAULT_NAME:-}}"
  : "${FOUNDRY_PROJECT_ENDPOINT:=${AZURE_FOUNDRY_PROJECT_ENDPOINT:-}}"
  : "${APIM_GATEWAY_URL:=${AZURE_APIM_GATEWAY_URL:-}}"
  : "${LOGIC_APP_TRIGGER_URLS:=${AZURE_LOGIC_APP_TRIGGER_URLS:-}}"
  : "${COSMOS_ENDPOINT:=${AZURE_COSMOS_ENDPOINT:-}}"
  : "${KEY_VAULT_URI:=${AZURE_KEY_VAULT_URI:-}}"
  : "${APPLICATIONINSIGHTS_CONNECTION_STRING:=${AZURE_APPLICATIONINSIGHTS_CONNECTION_STRING:-}}"
  : "${AZURE_CLIENT_ID:=${AZURE_CLIENT_ID:-}}"
  export RESOURCE_GROUP_NAME FUNCTION_APP_NAME KEY_VAULT_NAME FOUNDRY_PROJECT_ENDPOINT
  export APIM_GATEWAY_URL LOGIC_APP_TRIGGER_URLS COSMOS_ENDPOINT KEY_VAULT_URI
  export APPLICATIONINSIGHTS_CONNECTION_STRING AZURE_CLIENT_ID
}

render_keycloak_realm() {
  python3 "${ROOT_DIR}/scripts/common/render-keycloak-realm.py" \
    "${CLOUD_DIR}/infra/keycloak/realm-agent-flow.json" \
    "${CLOUD_DIR}/infra/keycloak/realm-agent-flow.generated.json"
}

require_env() {
  local missing=()
  local k
  for k in "$@"; do
    if [[ -z "${!k:-}" ]]; then
      missing+=("$k")
    fi
  done
  if ((${#missing[@]})); then
    die "Missing required env vars: ${missing[*]}"
  fi
}

check_azure_login() {
  require_cmd az
  az account show >/dev/null 2>&1 || die "Not logged in. Run: az login"
  if [[ -n "${AZURE_SUBSCRIPTION_ID:-}" ]]; then
    az account set --subscription "${AZURE_SUBSCRIPTION_ID}" >/dev/null
  fi
  AZURE_SUBSCRIPTION_ID="${AZURE_SUBSCRIPTION_ID:-$(az account show --query id -o tsv)}"
  AZURE_TENANT_ID="${AZURE_TENANT_ID:-$(az account show --query tenantId -o tsv)}"
  export AZURE_SUBSCRIPTION_ID AZURE_TENANT_ID
}

resource_name() {
  # <project>-<env>-<service>-<region_short>-<suffix>
  local service="$1"
  echo "${PROJECT_SHORT}-${ENVIRONMENT}-${service}-${AZURE_LOCATION_SHORT}-${NAME_SUFFIX:-01}"
}

write_generated_env() {
  local key="$1" value="$2"
  # Quote values with shell metacharacters (Logic App SAS URLs contain &).
  local stored="$value"
  if [[ "$stored" == *[\'\"\\\$\`\&\|\<\>\ \(\)]* ]]; then
    stored="${stored//\\/\\\\}"
    stored="${stored//\"/\\\"}"
    stored="\"${stored}\""
  fi
  touch "${GENERATED_ENV}"
  if grep -q "^${key}=" "${GENERATED_ENV}" 2>/dev/null; then
    local tmp
    tmp="$(mktemp)"
    awk -v k="${key}" -v v="${stored}" 'BEGIN{FS=OFS="="} $1==k{$0=k"="v} {print}' "${GENERATED_ENV}" >"${tmp}"
    mv "${tmp}" "${GENERATED_ENV}"
  else
    printf '%s=%s\n' "${key}" "${stored}" >>"${GENERATED_ENV}"
  fi
}

assert_no_secret_in_env_example() {
  # Guardrail: committed templates must not contain real secrets.
  if grep -Eiq '(sk-|ghp_|xox[baprs]-|AccountKey=)' "${ROOT_DIR}/.env.example" 2>/dev/null; then
    die ".env.example appears to contain a secret-like value"
  fi
}

dry_run_note() {
  if [[ "${DRY_RUN:-0}" == "1" ]] || [[ "${1:-}" == "--dry-run" ]]; then
    export DRY_RUN=1
    info "DRY_RUN enabled — commands will be printed, not executed"
  fi
}

run() {
  if [[ "${DRY_RUN:-0}" == "1" ]]; then
    info "DRY: $*"
    return 0
  fi
  "$@"
}

common_prereqs() {
  require_cmd az terraform helm python3 node npm
  assert_no_secret_in_env_example
}

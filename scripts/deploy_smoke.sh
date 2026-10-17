#!/usr/bin/env bash
# Build the engine image and prove a fresh deployment works end to end:
#   migrations on start -> healthy -> ready -> auth enforced -> security headers ->
#   independent MCP client journey (both protocol versions) -> restart -> data kept.
#
# Runs as its own Compose project on its own ports with freshly generated synthetic secrets;
# it never reads or changes your .env, and removes its containers and volume afterwards.
#
# Usage (repo root):  scripts/deploy_smoke.sh      (or: make deploy-smoke)
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON=${PYTHON:-services/engine/.venv/bin/python}
PROJECT=continuum-deploy-smoke
export ENGINE_PORT=${ENGINE_PORT:-8800} DB_PORT=${DB_PORT:-55433}
BASE="http://localhost:${ENGINE_PORT}"

ENV_FILE=$(mktemp)
TOKEN=$("$PYTHON" -c "import secrets; print(secrets.token_urlsafe(32))")
cat > "$ENV_FILE" <<EOF
APP_ENV=development
DEMO_MODE=true
DATABASE_URL=postgresql+psycopg://continuum:local_only@db:5432/continuum
DEMO_API_TOKEN=${TOKEN}
API_ALLOWED_ORIGINS=http://localhost:3000
BEDROCK_ENABLED=false
LOG_LEVEL=WARNING
EOF
export ENGINE_ENV_FILE=$ENV_FILE

compose() { docker compose -p "$PROJECT" "$@"; }
cleanup() {
  compose down -v --remove-orphans >/dev/null 2>&1 || true
  rm -f "$ENV_FILE"
}
trap cleanup EXIT

step() { printf '{"step": "%s", %s}\n' "$1" "$2"; }
fail() { step "$1" "\"ok\": false, \"detail\": \"$2\""; exit 1; }
now_ms() { "$PYTHON" -c "import time; print(int(time.time() * 1000))"; }
status() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
auth=(-H "Authorization: Bearer ${TOKEN}")
decisions() { curl -sf "${auth[@]}" "$BASE/api/v1/decisions" | "$PYTHON" -c "import json, sys; print(len(json.load(sys.stdin)['items']))"; }

started=$(now_ms)
compose build --quiet engine
step build "\"ok\": true, \"ms\": $(( $(now_ms) - started ))"

started=$(now_ms)
compose up -d --wait >/dev/null 2>&1 || { compose logs engine | tail -30; fail start "engine never became healthy"; }
step start "\"ok\": true, \"ms_to_healthy\": $(( $(now_ms) - started ))"

ready=$(curl -s "$BASE/api/v1/readyz")
echo "$ready" | grep -q '"status":"ready"' || fail readyz "$ready"
step readyz "\"ok\": true"

uid=$(compose exec -T engine id -u)
[ "$uid" != "0" ] || fail non_root "engine runs as root"
step non_root "\"ok\": true, \"uid\": $uid"

code=$(status "$BASE/api/v1/decisions")
[ "$code" = "401" ] || fail rest_auth "expected 401, got $code"
step rest_auth "\"ok\": true, \"status\": $code"

headers=$(curl -s -D - -o /dev/null "$BASE/api/v1/healthz" | tr -d '\r')
for h in "x-content-type-options: nosniff" "x-frame-options: DENY" "cache-control: no-store"; do
  echo "$headers" | grep -qi "^$h" || fail security_headers "missing $h"
done
step security_headers "\"ok\": true"

compose exec -T engine python -m app.seed family-trip >/dev/null
DEMO_API_TOKEN=$TOKEN "$PYTHON" scripts/mcp_smoke.py --url "$BASE/mcp" --write || fail mcp_journey "see trace above"
before=$(decisions)

started=$(now_ms)
compose restart engine >/dev/null 2>&1
compose up -d --wait >/dev/null 2>&1 || fail restart "engine unhealthy after restart"
step restart "\"ok\": true, \"ms_to_healthy\": $(( $(now_ms) - started ))"

after=$(decisions)
[ "$before" = "$after" ] && [ "$after" -gt 0 ] || fail data_kept "decisions before=$before after=$after"
step data_kept "\"ok\": true, \"decisions\": $after"
DEMO_API_TOKEN=$TOKEN "$PYTHON" scripts/mcp_smoke.py --url "$BASE/mcp" || fail mcp_after_restart "see trace above"

step deploy_smoke "\"ok\": true"

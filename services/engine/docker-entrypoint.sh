#!/bin/sh
# Apply migrations, then serve. Migrations are idempotent, so restarts are safe; set
# MIGRATE_ON_START=false when a separate release step runs `alembic upgrade head`.
set -eu

if [ "${MIGRATE_ON_START:-true}" = "true" ]; then
  alembic upgrade head
fi

# --proxy-headers: behind a TLS proxy or tunnel, trust X-Forwarded-* only from
# FORWARDED_ALLOW_IPS (default: the proxy on the same host).
exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --proxy-headers \
  --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}" \
  --no-server-header

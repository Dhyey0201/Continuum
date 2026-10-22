#!/usr/bin/env bash
# Deploy the committed engine to one EC2 host behind Caddy (automatic HTTPS).
#
#   scripts/deploy_ec2.sh <public-ip> [ssh-key]     (or: make deploy-ec2 EC2_IP=... )
#
# Ships `git archive HEAD` (never the working tree, so no local .env or untracked files),
# then builds and starts db + engine + caddy with deploy/ec2/compose.prod.yml. The public
# name is <ip with dashes>.sslip.io, which resolves to the IP, so no domain is needed.
#
# Secrets are generated on the host on the first deploy and kept in ~/continuum-secrets
# (mode 600), outside the checkout, so redeploys keep them. The API token is copied to
# ~/.continuum/ec2-token on this machine (mode 600) for the smoke checks; it is never
# printed. The engine runs with APP_ENV=production and calls Bedrock through the
# instance's IAM role, so no AWS keys are stored on the host.
set -euo pipefail
cd "$(dirname "$0")/.."

IP=${1:?usage: scripts/deploy_ec2.sh <public-ip> [ssh-key]}
KEY=${2:-$HOME/.ssh/continuum-ec2.pem}
HOST="${IP//./-}.sslip.io"
SSH=(ssh -i "$KEY" -o StrictHostKeyChecking=accept-new "ec2-user@$IP")
REGION=${AWS_REGION:-us-east-2}
MODEL=${BEDROCK_MODEL_ID:-us.anthropic.claude-sonnet-4-6}

git archive --format=tar HEAD | "${SSH[@]}" 'rm -rf ~/continuum.new && mkdir ~/continuum.new && tar -x -C ~/continuum.new && rm -rf ~/continuum && mv ~/continuum.new ~/continuum'

"${SSH[@]}" HOST="$HOST" REGION="$REGION" MODEL="$MODEL" bash -s <<'REMOTE'
set -euo pipefail
umask 077
mkdir -p ~/continuum-secrets
cd ~/continuum-secrets
secret() { python3 -c "import secrets; print(secrets.token_urlsafe($1))"; }
if [ ! -f compose.env ]; then
  printf 'POSTGRES_PASSWORD=%s\n' "$(secret 24)" > compose.env
fi
if [ ! -f engine.env ]; then
  printf 'DEMO_API_TOKEN=%s\n' "$(secret 32)" > engine.env
fi
. ./compose.env
TOKEN_LINE=$(grep '^DEMO_API_TOKEN=' engine.env)
# Everything but the token is rewritten on each deploy, so settings follow the repo.
cat > engine.env <<EOF
APP_ENV=production
DEMO_MODE=false
$TOKEN_LINE
DATABASE_URL=postgresql+psycopg://continuum:${POSTGRES_PASSWORD}@db:5432/continuum
MCP_ALLOWED_HOSTS=${HOST}
API_ALLOWED_ORIGINS=https://${HOST}
MCP_ALLOWED_ORIGINS=https://${HOST}
BEDROCK_ENABLED=true
AWS_REGION=${REGION}
BEDROCK_MODEL_ID=${MODEL}
LOG_LEVEL=INFO
EOF
cd ~/continuum
export POSTGRES_PASSWORD PUBLIC_HOST="$HOST" ENGINE_ENV_FILE="$HOME/continuum-secrets/engine.env"
docker compose -p continuum -f docker-compose.yml -f deploy/ec2/compose.prod.yml up -d --build --remove-orphans
docker image prune -f >/dev/null
REMOTE

mkdir -p ~/.continuum && chmod 700 ~/.continuum
"${SSH[@]}" "sed -n 's/^DEMO_API_TOKEN=//p' ~/continuum-secrets/engine.env" > ~/.continuum/ec2-token
chmod 600 ~/.continuum/ec2-token

for _ in $(seq 1 60); do
  if curl -fsS "https://$HOST/api/v1/readyz" >/dev/null 2>&1; then
    echo "{\"step\": \"deployed\", \"ok\": true, \"url\": \"https://$HOST\", \"mcp\": \"https://$HOST/mcp\"}"
    exit 0
  fi
  sleep 5
done
echo "{\"step\": \"deployed\", \"ok\": false, \"url\": \"https://$HOST\"}"
exit 1

# Deploying the engine

The engine (REST API and MCP server, one process) ships as the container image built from
`services/engine/Dockerfile`, next to PostgreSQL. `docker-compose.yml` is the reference
deployment; any host that runs one container and a Postgres 16 database works the same way.

## What the image does

- Runs as a non-root user (uid 1001).
- On start, `docker-entrypoint.sh` runs `alembic upgrade head` (idempotent, so restarts
  are safe), then serves on `$PORT` (default 8000). Set `MIGRATE_ON_START=false` if a
  separate release step migrates.
- `uvicorn --proxy-headers` trusts `X-Forwarded-*` only from `FORWARDED_ALLOW_IPS`
  (default `127.0.0.1`, a proxy on the same host). Set it to the TLS proxy's address.
- Health check: `GET /api/v1/healthz` (liveness, no dependencies). `GET /api/v1/readyz`
  also checks the database and returns `503` when it is unreachable.

## Configure

Copy `.env.example` and set at least:

| Variable | Production value |
|---|---|
| `APP_ENV` | `production`: refuses `DEMO_MODE`, the placeholder token, tokens under 32 characters and wildcard hosts or origins; adds HSTS; hides `/docs` |
| `DEMO_API_TOKEN` | `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`; the public endpoint is only as protected as this |
| `DATABASE_URL` | the managed or compose Postgres |
| `MCP_ALLOWED_HOSTS` | the public hostname, e.g. `continuum.example.com` (DNS-rebinding protection rejects other `Host` headers) |
| `API_ALLOWED_ORIGINS` | the web client's origin |
| `BEDROCK_ENABLED`, `BEDROCK_MODEL_ID`, `AWS_REGION` | only when Bedrock access is confirmed ([Bedrock access](#bedrock-access)) |

`MAX_REQUEST_BYTES` (default 64 KiB) and `EXTRACT_RATE_PER_MINUTE` (default 20 drafts per
owner, REST and MCP combined) bound request size and Bedrock spend.

Keep the web client's server-side proxy as the only holder of the token; never put it in a
`NEXT_PUBLIC_*` variable.

## Run

```bash
cp .env.example .env     # fill in as above
make up                  # build, start postgres + engine; migrations run on start
curl -s localhost:8000/api/v1/readyz
make seed                # demo environments only; refused when APP_ENV=production
```

### Public HTTPS

The engine speaks plain HTTP and expects TLS in front of it:

- **Tunnel (demo):** `cloudflared tunnel --url http://localhost:8000` prints an
  `https://*.trycloudflare.com` URL. Add that hostname to `MCP_ALLOWED_HOSTS` and restart
  the engine. Quick-tunnel URLs change on every start; a named tunnel keeps one.
- **Host with a proxy:** terminate TLS at the proxy, forward to port 8000, set
  `FORWARDED_ALLOW_IPS` to the proxy and `MCP_ALLOWED_HOSTS` to the public name.

### The public deployment (AWS EC2)

Live since 2026-10-21 at `https://16-59-171-41.sslip.io/mcp` (REST under `/api/v1`). The bearer
token is shared with judges privately; it is not in this repository.

| | |
|---|---|
| Host | one EC2 `t4g.small` (arm64, Amazon Linux 2023) in `us-east-2`, 20 GiB encrypted gp3 |
| Stack | `docker-compose.yml` plus [`deploy/ec2/compose.prod.yml`](../deploy/ec2/compose.prod.yml): PostgreSQL 16, the engine, and Caddy 2.8 |
| TLS | Caddy with Let's Encrypt for `<ip-with-dashes>.sslip.io` (that name resolves to the IP, so no domain is needed); HTTP redirects to HTTPS |
| Network | an Elastic IP; the security group opens 80 and 443 to everyone and 22 to the owner's IP only; the engine and database ports are not published |
| Settings | `APP_ENV=production` (no demo mode, no `/docs`, HSTS), a generated 43-character token, `MCP_ALLOWED_HOSTS` set to the public name |
| Bedrock | through the instance role `continuum-ec2-bedrock` (invoke-only policy above), with IMDSv2 required; no AWS keys on the host |
| Restarts | Docker starts on boot and every service is `restart: unless-stopped`; after a reboot the endpoint was ready again in 26 s, with its data |

Deploy or redeploy the committed code (it ships `git archive HEAD`, never local files):

```bash
make deploy-ec2 EC2_IP=16.59.171.41      # scripts/deploy_ec2.sh
```

The first deploy generates the database password and the API token on the host, in
`~/continuum-secrets` (mode 600), and later deploys keep them. The token is copied to
`~/.continuum/ec2-token` locally for the checks below and is never printed.

To create the host from scratch, the operator's IAM user needs EC2 actions limited to the
region, plus `iam:PassRole` on `continuum-ec2-bedrock` only. Launch Amazon Linux 2023 with
`HttpTokens=required` and `HttpPutResponseHopLimit=2` (so the container can reach the role's
credentials), install Docker, the Compose plugin and Buildx, then run `make deploy-ec2`.

It costs roughly $0.40 a day (instance, volume and public IP). To remove it, terminate the
instance, then release the Elastic IP and delete the `continuum-mcp` security group.

Then check the public URL with an independent client:

```bash
DEMO_API_TOKEN=$(cat ~/.continuum/ec2-token) make mcp-smoke MCP_URL=https://<host>/mcp WRITE=1
npx -y @modelcontextprotocol/inspector@2.9.0 --cli https://<host>/mcp \
  --transport http --header "Authorization: Bearer $DEMO_API_TOKEN" --method tools/list
```

### Constraints

- **One engine instance.** MCP sessions and the extraction rate limit live in process
  memory. Scaling out needs sticky sessions (or the SDK's stateless mode) and a shared
  rate-limit store.
- Synthetic demo data only; one demo account behind a shared bearer token. Per-user OAuth
  is future work (see `docs/MCP_COMPATIBILITY.md`).

### Bedrock access

The engine needs only to call the model. Give its IAM user or role this policy, and nothing
else:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "bedrock:InvokeModel",
        "bedrock:ListFoundationModels",
        "bedrock:ListInferenceProfiles",
        "bedrock:GetFoundationModelAvailability",
        "aws-marketplace:ViewSubscriptions",
        "aws-marketplace:Subscribe"
      ],
      "Resource": "*"
    }
  ]
}
```

The list actions let `aws bedrock list-inference-profiles` show which model IDs exist; the
marketplace actions let Bedrock enable a third-party model on its first call. Anthropic
models also need the one-time use-case form in the Bedrock console.

Check that a model is actually callable, not only listed (a new account can see profiles it
is denied):

```bash
aws bedrock-runtime converse --region us-east-2 --model-id us.anthropic.claude-sonnet-4-6 \
  --messages '[{"role":"user","content":[{"text":"Reply with ok"}]}]' \
  --inference-config '{"maxTokens":10}'
```

Locally, put the keys in a named profile (`aws configure --profile continuum`) and run the
engine with `AWS_PROFILE=continuum`. In a container, pass `AWS_ACCESS_KEY_ID` and
`AWS_SECRET_ACCESS_KEY` through `.env`. Never commit either.

## Verify a build

```bash
make deploy-smoke
```

`scripts/deploy_smoke.sh` builds the image and starts a throwaway Compose project on ports
8800/55433, with freshly generated secrets; it does not read or change your `.env`. It
checks, in order:

- Migrations on start, then healthy, then `readyz` reports ready.
- The engine is not running as root.
- REST returns `401` without a token.
- The security headers are present.
- The MCP smoke runs with the demo journey: `401` on a bad token, then both protocol
  versions, 8 tools, and a write replay that is deduplicated.
- After a restart, the engine is healthy again, keeps the same data, and passes the MCP
  smoke again.

The project is removed afterwards. CI runs it on every pull request (`deploy-smoke` job).

Measured 2026-10-17 on an Apple M1 with Docker 29.0.1 and a warm build cache:

- The image build took 39 s.
- It took 33 s from `up` to healthy. That covers Postgres initialisation, migrations and
  the first health interval.
- It took 13 s from restart to healthy.
- Every check passed.

## Roll back

- **Code:** check out the previous release tag and run `make up`; Compose rebuilds the
  image from that code. Data and volumes are kept.
- **Schema:** every migration has a `downgrade()`. Downgrade before starting older code
  that does not know a newer column:
  `docker compose run --rm engine alembic downgrade <revision>`. Downgrades drop the
  columns they added, so take a `pg_dump` first.
- **Data:** `pg_dump`/`pg_restore` of the `continuum` database. Demo data can instead be
  reset with `make seed`.

## Rotate the token

Generate a new `DEMO_API_TOKEN`, update the engine's and the web proxy's environment, and
restart both. Old tokens stop working immediately. No sessions or data depend on the token
value.

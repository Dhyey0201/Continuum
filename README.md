# Continuum AI

**The assistant that remembers why.** Continuum turns spoken decisions into an auditable graph of
commitments, assumptions, evidence and dependencies, notices when new information invalidates an
earlier assumption, and lets the user safely revisit the affected plan.

> Status: early scaffold (Day 1). The web client is an **Alexa+-style simulation**, not a deployed
> Alexa+ skill or device integration.

## Repository layout

```text
apps/web/            Next.js simulated assistant client (Ancy)
services/engine/     FastAPI engine, MCP server, DB, Bedrock adapter (Dhyey)
packages/contracts/  OpenAPI + JSON Schemas shared by web and engine
docs/                Architecture, work log, friction log, submission material
```

## Quick start (Docker)

```bash
cp .env.example .env          # fill DEMO_API_TOKEN with a generated secret
make up                       # postgres + engine
make migrate
curl http://localhost:8000/api/v1/healthz
curl http://localhost:8000/api/v1/readyz
```

## Quick start (without Docker)

Requires Python 3.12 and a reachable PostgreSQL 16.

```bash
cp .env.example .env          # set DATABASE_URL to your local Postgres (host localhost, not db)
make install
make migrate
make dev                      # http://localhost:8000
make test
```

The integration tests need PostgreSQL with migrations applied; without it they are skipped.

## API contracts

[`packages/contracts`](packages/contracts) holds the OpenAPI spec, JSON Schemas and scenario
fixtures. They are generated from the engine models with `make contracts`.

## Configuration

See [`.env.example`](.env.example). Notable flags:

| Variable | Meaning |
|---|---|
| `APP_ENV` | `development`, `test` or `production` |
| `DEMO_MODE` | Enables demo-only helpers. Refused when `APP_ENV=production`. |
| `BEDROCK_ENABLED` | When `false`, no Amazon Bedrock calls are made. |
| `API_ALLOWED_ORIGINS` | Comma-separated CORS allowlist for the web client. |

Never commit `.env` or real credentials.

## License

[MIT](LICENSE)

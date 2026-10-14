# Continuum AI

**The assistant that remembers why.** Continuum turns spoken decisions into an auditable graph of
commitments, assumptions, evidence and dependencies, notices when new information invalidates an
earlier assumption, and lets the user safely revisit the affected plan.

> Status: in development (decision capture, graph and change events work; review alerts next). The web client is an **Alexa+-style simulation**, not a deployed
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
| `BEDROCK_MODEL_ID` | Model or inference-profile ID enabled in your account and region. |
| `BEDROCK_TIMEOUT_SECONDS` | Read timeout per Bedrock call (default 20). |
| `BEDROCK_MAX_CONCURRENCY` | Concurrent Bedrock calls per process (default 4); extra calls get 503. |
| `API_ALLOWED_ORIGINS` | Comma-separated CORS allowlist for the web client. |

Never commit `.env` or real credentials.

## Decision graph and change events

- `POST /api/v1/decisions` saves a reviewed proposal only with `explicit_confirmation: true`.
  Each distinct user quote becomes an evidence record; decisions, assumptions, commitments and
  stated edges link to the quote that supports them. Replays with the same `idempotency_key`
  return the original response; the same key with a different body is `409`.
- `GET /api/v1/decisions`, `GET /api/v1/decisions/{id}` and `GET /api/v1/graph` read only the
  caller's rows. Another owner's IDs return `404`, never their data.
- `POST /api/v1/events` stores the event and its excerpt as evidence, then matches each fact
  to assumptions: a distinctive word of the fact's subject must appear in the claim. A date
  move away from a day the user's own quote named is a `verified_change`; any other match is a
  `possible_change`. The impact walks the graph from those assumptions:
  `A DEPENDS_ON B` / `A REQUIRES B` reach A when B changes, `A MOTIVATES B` / `A AFFECTS B`
  reach B when A changes. Suggested edges are ignored, and the walk is capped at depth 4 and
  100 nodes. Re-delivery of the same source event, under any key, returns the original
  result with `deduplicated: true`.
- Review alerts and assumption state changes are not created yet (`alert_ids` is empty).

Demo data: `make seed SCENARIO=family-trip` (or `POST /api/v1/demo/reset` with `X-Demo-Key`
in `DEMO_MODE`) replaces the demo owner's data with the scenario's confirmed decision, using
the same IDs as `packages/contracts/fixtures`.

## Decision extraction (Amazon Bedrock)

`POST /api/v1/decisions/extract` drafts a decision from the user's text. Nothing is saved; the
user confirms it separately.

- **Bedrock mode** (`BEDROCK_ENABLED=true`): one Converse API call that must answer through a
  single tool whose input schema mirrors the proposal. Invalid output is retried once with the
  validation error; a second failure returns `503 extraction_invalid`.
- **Grounding** happens in code, not in the model: every quote must be found in the user's text
  and becomes a character-offset evidence span; reasons without a real quote are dropped;
  dates are kept only if a quoted time mention resolves to that day. Anything removed is listed
  in `warnings` and lowers `confidence`.
- **Demo mode** (`DEMO_MODE=true` or `APP_ENV=test`): the scripted demo sentences return the
  fixture proposals, labelled `extraction.mode = "deterministic_demo"`. When Bedrock is enabled
  but unavailable, demo mode falls back to the script with a visible warning. Other text, or
  any outage outside demo mode, returns `503 extraction_unavailable`.
- Each call stores an `extraction_run` row: mode, model ID, SHA-256 of the input, validation
  status, latency and token counts. The raw text is not stored or logged.

Prerequisites for a live call: model access granted in the Bedrock console for your region,
AWS credentials in the standard chain (`AWS_PROFILE` locally, or `AWS_ACCESS_KEY_ID` /
`AWS_SECRET_ACCESS_KEY` in `.env` for Docker) with `bedrock:InvokeModel` on that model, then:

```bash
make bedrock-smoke   # one live extraction of the synthetic demo sentence, sanitized trace
```

## License

[MIT](LICENSE)

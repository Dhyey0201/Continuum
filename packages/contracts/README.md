# Continuum API contracts (v1)

The shared source of truth between `apps/web` and `services/engine`. **Breaking changes need an
issue and approval from both owners.**

| Path | What it is |
|---|---|
| `openapi.yaml` | Every `/api/v1` route, request/response body and error response (OpenAPI 3.1) |
| `schemas/*.schema.json` | Standalone JSON Schemas (2020-12) for the main payloads |
| `fixtures/*.json` | Scripted scenarios: real request/response pairs for mocking the API |

`openapi.yaml` and `schemas/` are **generated** from the engine's Pydantic models
(`services/engine/app/schemas/`). Don't edit them by hand: change the models, then run
`make contracts`. CI fails if the committed files drift from the models.

## Conventions

- IDs are UUID strings. Timestamps are ISO-8601 UTC (`2026-10-16T18:00:00Z`); dates are `YYYY-MM-DD`.
- Unknown fields are rejected (`additionalProperties: false`) in both directions.
- Auth: `Authorization: Bearer <token>` on everything except `/healthz`, `/readyz` and `/demo/reset`.
  The owner is always derived from the token on the server, never sent by the client.
- Errors always use one envelope: `{"error": {"code", "message", "request_id"}}`.
  Codes so far: `unauthorized` (401), `forbidden` (403), `http_404`, `stale_version` (409),
  `validation_error` (422), `not_implemented` (501), `internal_error` (500).
- Writes carry an `idempotency_key`; retrying with the same key returns the original result
  (see the `change-replay` step in `family-trip.json`).
- Saving or changing anything needs an explicit `explicit_confirmation: true` / `confirmation: true`.

## Graph semantics

`A DEPENDS_ON B` means **A may need review when B changes**. In `GET /graph`, `source` is A and
`target` is B. `EVIDENCED_BY` edges link a node to the evidence quoting it; they are for display
only and never drive alerts. Edges with status `suggested` are unconfirmed and never drive alerts
either.

## Fixtures

Each fixture is a sequence of steps; every step has the exact `request` (method, path, body) and
`response` (status, body) the engine will produce for that scenario. `schema` names the
`components/schemas` entry in `openapi.yaml` that the body conforms to.

| Fixture | Shows |
|---|---|
| `family-trip.json` | Capture -> confirm -> presentation moves -> replay is deduplicated -> review card -> revise to Sunday (v2) -> cited timeline -> graph |
| `study-deadline.json` | Ambiguous calendar update -> "possible change" review (assumption untouched) -> dismiss with reason |
| `negative-unrelated-event.json` | Unrelated calendar change -> `no_impact`, no alert |

Fixtures use `extraction.mode = "deterministic_demo"`; they never claim to be Bedrock output.
They are checked against `openapi.yaml` and the Pydantic models in CI.

## Generating a typed client (web)

```bash
npx openapi-typescript ../../packages/contracts/openapi.yaml -o src/lib/api/schema.d.ts
```

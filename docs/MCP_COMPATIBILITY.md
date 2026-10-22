# MCP compatibility

Continuum exposes its decision engine as a real MCP server over **Streamable HTTP** at
`/mcp` on the engine (same process and services as the REST API, not a separate copy).

## What is served

| | |
|---|---|
| SDK | Official MCP Python SDK, `mcp==2.3.0` (pinned in `services/engine/pyproject.toml`) |
| Transport | Streamable HTTP, stateful sessions (`Mcp-Session-Id`), JSON-RPC 2.0 |
| Protocol versions | `2025-11-25` via the `initialize` handshake; `2026-07-28` via `server/discover` |
| Endpoint | `POST`/`GET`/`DELETE` `http://<host>:8000/mcp` |
| Auth | `Authorization: Bearer <DEMO_API_TOKEN>` on every request, checked before the SDK runs |
| Server name | `continuum` |

### Tools

| Tool | Writes | Same code path as |
|---|---|---|
| `continuum.propose_decision(text, timezone)` | a 24-hour draft only | `POST /decisions/extract` |
| `continuum.confirm_decision(proposal_id, idempotency_key)` | decision graph | `POST /decisions` |
| `continuum.record_change(source, source_event_id, changes, excerpt, idempotency_key, event_time?, source_version?)` | event, evidence, alerts | `POST /events` |
| `continuum.get_impacted_decisions(event_id)` | – | stored event impact + live alerts |
| `continuum.explain_decision(decision_id)` | – | `GET /decisions/{id}/timeline` |
| `continuum.revise_decision(decision_id, expected_version, changes, confirmation, idempotency_key, reason?)` | new version | `POST /decisions/{id}/revise` |
| `continuum.list_pending_reviews()` | – | `GET /alerts?state=open` |
| `continuum.dismiss_review(alert_id, reason)` | alert state | `POST /alerts/{id}/dismiss` |

Every tool publishes an input and an output JSON Schema (the same contract models as
REST) and annotations: the three read tools are `readOnlyHint`; writes are
`idempotentHint` and not destructive. Failures come back as tool errors (`isError: true`)
that carry the same code as the REST error, e.g. `stale_version: …`, `not_found: …`,
`validation_error: …`, `confirmation_required: …`, `rate_limited: …`. The SDK puts
`Error executing tool <name>: ` in front of the code. An unexpected failure returns
`internal_error: Something went wrong; no changes were saved.` The tool's transaction is
not committed, and the cause stays in the server log.

Resource `continuum://help/safety` (Markdown) documents privacy, permission and tool
behaviour. The server `instructions` tell hosts to show drafts and ask before saving; the
server enforces confirmation itself and does not rely on the host honouring them.

`record_change` needs `excerpt`, the verbatim words the change came from, because an alert
must cite evidence. It is not in the spec's original argument list for that reason.

## Safety properties

- **Auth before protocol:** any request without the right bearer token gets `401` with
  `WWW-Authenticate: Bearer` and a fixed body, before `initialize`, `tools/list` or
  `tools/call` run. Each tool re-checks the token from the message's headers and acts only
  as the owner it authenticates.
- **DNS rebinding:** `Host` must match `MCP_ALLOWED_HOSTS`; browser `Origin` must be in
  `API_ALLOWED_ORIGINS` or `MCP_ALLOWED_ORIGINS` (default: MCP Inspector's local UI).
- **Replay safety:** `confirm_decision`, `record_change` and `revise_decision` take an
  idempotency key and return the original result on retry; `record_change` also
  deduplicates the same source event under any key, and a retry that omits `event_time`
  reuses the original. Confirming one draft twice, even concurrently under different keys,
  saves one decision. `dismiss_review` derives its key from its arguments.
- **Explicit confirmation:** nothing is saved by `propose_decision`; `revise_decision`
  refuses unless `confirmation` is `true`.
- **Untrusted text:** quotes and event excerpts are stored and quoted as data; they never
  change what a tool does (tested with an injection-style excerpt).
- **Limits:** messages over `MAX_REQUEST_BYTES` (64 KiB) get `413` before the SDK parses
  them. `propose_decision` shares the per-owner draft budget with REST extract
  (`EXTRACT_RATE_PER_MINUTE`, default 20).

## Validation results (2026-10-16, local)

Measured, not assumed:

| Check | Client | Result |
|---|---|---|
| Unauthenticated `initialize` / `GET` / `DELETE` | raw HTTP | `401`, no user data in body |
| Wrong token | MCP Inspector CLI 2.9.0 | rejected (`unauthorized`) |
| `initialize` → `tools/list` (8 tools) → `tools/call` | MCP Python SDK 2.3.0, legacy mode | protocol `2025-11-25` |
| `server/discover` → `tools/list` → `tools/call` | MCP Python SDK 2.3.0, auto mode | protocol `2026-07-28` |
| `tools/list`, `tools/call` (`explain_decision`, `record_change`, `list_pending_reviews`), `resources/read` | MCP Inspector CLI 2.9.0 (TypeScript SDK; independent of this codebase) | all succeeded; `record_change` opened 1 review |
| Full journey propose → confirm → change → impact → reviews → revise → explain | Python SDK over HTTP (`tests/mcp`) | passes |
| Retried `record_change`, `revise_decision`, `dismiss_review` | Python SDK over HTTP | one event, one alert, one revision |
| Retried `record_change` without `event_time` on PostgreSQL | Python SDK over HTTP | deduplicated |
| 4 concurrent `confirm_decision` of one draft on PostgreSQL | service level | 1 decision |
| `make mcp-smoke WRITE=1` against the engine on PostgreSQL | Python SDK | `ok: true`, replay `deduplicated: true` |
| `make deploy-smoke` (2026-10-17): the Docker image on Compose, journey before and after an engine restart | Python SDK | `ok: true` both times, both protocol versions |
| A `record_change` whose alert insert fails | Python SDK over HTTP | `internal_error`, nothing saved, the retry succeeds |
| Release-candidate re-run (2026-10-18): `make mcp-smoke WRITE=1`, then Inspector `tools/list`, `tools/call list_pending_reviews` and a wrong token | Python SDK, MCP Inspector CLI 2.9.0 | all succeeded; the wrong token got `401`; sanitized output in `docs/release/` |
| Inspector `tools/list --strict` schema check | MCP Inspector CLI 2.9.0 | 0 errors, 2 warnings: `explain_decision`'s output `DiffEntry.old`/`new` accept any value, as the contract defines them |
| Live Bedrock `propose_decision` (2026-10-21): `make mcp-smoke WRITE=1` with `BEDROCK_ENABLED=true` | Python SDK | all succeeded; the draft came from `us.anthropic.claude-sonnet-4-6` in 4.3 s; [`release/mcp-smoke-bedrock.jsonl`](release/mcp-smoke-bedrock.jsonl) |
| Public HTTPS (2026-10-21): `https://16-59-171-41.sslip.io/mcp` on EC2 behind Caddy, `APP_ENV=production`; `make mcp-smoke WRITE=1`, then Inspector `tools/list`, `tools/call list_pending_reviews` and a wrong token | Python SDK (both protocol versions), MCP Inspector CLI 2.9.0 | all succeeded, `propose_decision` drafted by live Bedrock through the instance role; the wrong token got `401`; [`release/public-mcp-smoke.jsonl`](release/public-mcp-smoke.jsonl), [`release/public-inspector.json`](release/public-inspector.json) |

The public endpoint is `https://16-59-171-41.sslip.io/mcp`; how it is hosted is in
[`DEPLOYMENT.md`](DEPLOYMENT.md#the-public-deployment-aws-ec2).

## Run it yourself

```bash
make dev                                   # engine on :8000, MCP at /mcp
make mcp-smoke                             # auth denial + discovery + a read call, both protocols
make seed && make mcp-smoke WRITE=1        # plus the demo journey (writes demo data)
```

MCP Inspector (independent client), with the token from `.env`:

```bash
npx -y @modelcontextprotocol/inspector@2.9.0 --cli http://localhost:8000/mcp \
  --transport http --header "Authorization: Bearer $DEMO_API_TOKEN" --method tools/list
```

Add `--method tools/call --tool-name continuum.list_pending_reviews` to call a tool. For a
bad-token check in a non-interactive shell, add `--stored-auth-only`; otherwise the
Inspector tries to start an OAuth flow on the 401.

### Public HTTPS (tunnel)

To let a remote client reach a local engine, put a TLS tunnel in front of port 8000 (for
example `cloudflared tunnel --url http://localhost:8000`) and add the tunnel's hostname to
`MCP_ALLOWED_HOSTS` before starting the engine. Use a freshly generated
`DEMO_API_TOKEN`; the endpoint is only as protected as that token. Full steps, including
proxy settings, are in [`DEPLOYMENT.md`](DEPLOYMENT.md).

## Future work (not claimed)

- Production Alexa+ onboarding needs OAuth 2.1 with PKCE, protected-resource metadata and
  per-user accounts. This demo uses one synthetic account and a shared bearer token.
- Stateful sessions live in process memory: run one engine instance, or switch to
  stateless mode, before scaling out.
- Rate limits on write tools other than `propose_decision`. Writes are idempotent and
  make no Bedrock call.

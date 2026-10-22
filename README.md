# Continuum AI

**The assistant that remembers why.** Continuum turns spoken decisions into an auditable graph of
commitments, assumptions, evidence and dependencies, notices when new information invalidates an
earlier assumption, and lets the user safely revisit the affected plan.

> Status: release candidate. Decision capture, change events, review alerts, versioned revisions, the MCP server, a
> container deployment, the 40-case labeled evaluation and live Amazon Bedrock extraction work, and all but the live
> Bedrock calls are checked in CI. The MCP server is public at `https://16-59-171-41.sslip.io/mcp` (bearer token required;
> see [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md#the-public-deployment-aws-ec2)). The web client is an **Alexa+-style simulation**, not a deployed
> Alexa+ skill or device integration.

## Using the app

A first-time user, with no tutorial, in under three minutes:

1. **Home** (`/`) — type what you decided and why (or pick a sample sentence). Continuum
   drafts the decision, its assumption and a commitment, each with the exact quote it came
   from. Nothing is saved until you press **Save decision**.
2. **Decisions** (`/decisions`) and a **decision's own page** — every confirmed decision,
   its assumptions, commitments and the evidence behind each one, in plain language.
3. **Graph** (`/graph`) — the same decision as a dependency map: commitment → decision →
   assumption, with evidence nodes attached. Click a node to inspect it.
4. **Reviews** (`/reviews`) — when something the decision depended on changes, the card here
   shows the original quote next to the new one, says what might be affected, and never
   claims more certainty than the engine actually has ("possible change — please confirm"
   vs. a confirmed one). **Dismiss** needs a reason; **Review decision** opens a **Revise**
   panel that patches the decision as a new version, keeping the old one in its history.
5. **Trust Center** (`/settings`) — capture and privacy posture (controls here are still a
   static preview, not wired to a real toggle yet).

The Home page also has an independent **"see it work through the real MCP server"** panel —
a second, real client call to the same engine, over the actual Streamable HTTP MCP transport,
not REST relabelled. See [`docs/MCP_COMPATIBILITY.md`](docs/MCP_COMPATIBILITY.md).

`/demo` drives this whole journey against the real engine for rehearsal; see "Run the demo"
below. `docs/DECISIONS.md` has the full per-screen status (what's real, what's still a stub)
and `docs/DEMO_SCRIPT.md` is the rehearsed walkthrough with timings.

### Accessibility

Every screen is keyboard-operable with a visible focus ring; the graph has a plain-text list
of the same nodes and edges as an alternative to the canvas (`<details>` under it); nothing
animates, so `prefers-reduced-motion` has nothing to turn off; headings nest correctly for
screen readers; color is never the only signal (status badges carry text, not just a color).
Voice input is an explicitly optional convenience, not a requirement — there's no microphone
icon to break on a browser that lacks it, because typing is the one path every feature works
through. None of this has been checked with an actual screen reader or on a real mobile
device yet; both are listed as open in `docs/RELEASE.md`.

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
make up                       # postgres + engine; migrations run when the engine starts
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

## Run the demo

Run the engine in demo mode (`DEMO_MODE=true` and a `DEMO_RESET_KEY` in `.env`). Then start
the web app with the same `DEMO_API_TOKEN` and `DEMO_RESET_KEY` in `apps/web/.env.local`:

```bash
make dev                                  # engine on :8000
cd apps/web && npm install && npm run dev # web on :3000
```

Open `http://localhost:3000/demo`:

1. **Clear demo data**, then capture "I'm visiting my parents Saturday, since my
   presentation is Friday…" on Home and save it.
2. Back on `/demo`, **Send the change** under "Friday became Saturday". The decision now
   needs review. Send it again to show that the replay is stored once.
3. Open **Reviews** to compare the original quote with the new evidence, then **Review
   decision** and revise the decision to Sunday. The review closes and the history shows
   version 2.
4. "Maybe rescheduled" shows a possible change that you can dismiss with a reason.
   "Unrelated event" raises nothing.

Every scenario's text and facts come from `packages/contracts/fixtures` and are synthetic.
`make web-integration` runs this journey in a browser against the running engine. CI runs
it on every pull request.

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
| `MAX_REQUEST_BYTES` | Largest request body on any route, `/mcp` included (default 64 KiB); larger is `413`. |
| `EXTRACT_RATE_PER_MINUTE` | Drafts per owner per minute, REST and MCP combined (default 20); more is `429`. |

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

Demo data: `make seed SCENARIO=family-trip` (or `POST /api/v1/demo/reset` with `X-Demo-Key`
in `DEMO_MODE`) replaces the demo owner's data with the scenario's confirmed decision, using
the same IDs as `packages/contracts/fixtures`.

## Reviews and revisions

What a matched change does (the contradiction policy, deterministic and template-explained):

- **Verified date change that breaks the plan's order** (the presentation moves onto or past
  the Saturday visit): the assumption becomes `challenged`, each dependent decision becomes
  `needs_review`, and one review alert opens per decision, citing the user's original quote
  and the new evidence.
- **Verified date change that keeps the order** (the presentation moves to Thursday): stored
  as evidence, no alert.
- **Possible change** (a status such as "tentative", or an unquoted date): an alert that says
  "Possible change — please confirm"; no state changes. An event dated before the user's own
  statement is never more than a possible change.
- **Change back to the quoted day**: closes the alerts it caused and restores the assumption.
  So does a calendar sync that reports the quoted day with no old value.
- **Nothing changed** (old equals new, or a re-sync repeating the quoted day): no alert.
- One open alert per decision, assumption and change, however many sources report it.

Endpoints:

- `GET /api/v1/alerts?state=open` lists review cards, newest first.
- `POST /api/v1/alerts/{id}/dismiss` closes an open alert with the user's reason (kept for
  audit; the event is never deleted). The assumption is restored and the decision leaves
  `needs_review` when nothing else is open.
- `POST /api/v1/decisions/{id}/revise` applies a confirmed patch as a new version. It needs
  `expected_version` equal to the current version, or returns `409 stale_version`; replays
  with the same key return the original. The user's `reason` is stored as `user_confirmation`
  evidence and cited by any new commitment, so new commitments require a reason. Open alerts
  on the decision are resolved by the revision; assumptions the patch did not touch keep
  their state.
- `GET /api/v1/decisions/{id}/timeline` rebuilds the history (created, new evidence, alerts
  opened/dismissed/resolved, revisions with diffs, archive) from stored rows only.
- `POST /api/v1/decisions/{id}/archive` archives as a new version and closes open alerts;
  archived decisions no longer match events and cannot be revised.
- `DELETE /api/v1/decisions/{id}?confirm=true` irreversibly deletes the decision, its nodes,
  edges, alerts, revisions, saved proposals, stored responses, and the user's quotes nothing
  else cites. Events stay; their stored results are scrubbed of the deleted decision.

## MCP server

The engine also serves its tools to assistant hosts over MCP Streamable HTTP at `/mcp`,
using the official MCP Python SDK (`mcp==2.3.0`). It speaks protocol `2025-11-25` through
the `initialize` handshake and `2026-07-28` through discovery. Eight tools
(`continuum.propose_decision`, `confirm_decision`, `record_change`,
`get_impacted_decisions`, `explain_decision`, `revise_decision`, `list_pending_reviews`,
`dismiss_review`) call the same services as the REST routes. Every request needs
`Authorization: Bearer $DEMO_API_TOKEN`; anything else gets `401` before the protocol runs.

```bash
make mcp-smoke            # auth denial, discovery and a read call over both protocol versions
make mcp-smoke WRITE=1    # also runs the demo journey (writes demo data)
```

Tool list, safety properties, the MCP Inspector command, tunnel setup and measured results
are in [`docs/MCP_COMPATIBILITY.md`](docs/MCP_COMPATIBILITY.md).

## Deployment, security and performance

```bash
make deploy-smoke   # build the image, start a throwaway stack, check it end to end, remove it
make benchmark      # p50/p95 latency against a running demo engine
make evaluate       # the 40 labeled cases against a running demo engine
```

- [`docs/EVALUATION.md`](docs/EVALUATION.md): the labeled dataset, how it is scored, and the
  measured results. It runs in CI against two real accounts.
- [`docs/RELEASE.md`](docs/RELEASE.md): release-candidate checklist; what is verified, and
  what is still open.

- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md): image behaviour, production settings, public
  HTTPS, the one-instance constraint, rollback and token rotation.
- [`SECURITY.md`](SECURITY.md): each threat, its control, and the test that checks it.
- [`docs/PERFORMANCE.md`](docs/PERFORMANCE.md): measured latencies and how they were taken.

## Decision extraction (Amazon Bedrock)

`POST /api/v1/decisions/extract` drafts a decision from the user's text. Nothing is saved; the
user confirms it separately.

- **Bedrock mode** (`BEDROCK_ENABLED=true`): one Converse API call that must answer through a
  single tool whose input schema mirrors the proposal. Invalid output is retried once with the
  validation error; a second failure returns `503 extraction_invalid`.
- **Grounding** happens in code, not in the model: every quote must be found in the user's text
  and becomes a character-offset evidence span; reasons without a real quote are dropped;
  dates are kept only if a quoted time mention resolves to that day. Anything removed is listed
  in `warnings` and lowers `confidence`. An assumption quoted inside the user's own reason
  ("since my presentation is Friday") is a stated dependency of the decision, even if the
  model marks that link as only suggested or leaves it out.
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
make bedrock-smoke                 # one live extraction of the demo sentence, sanitized trace
make bedrock-smoke BEDROCK_RUNS=3  # 5 synthetic sentences x 3 runs, with p50/p95 and token counts
make bedrock-journey               # live drafts through a running engine, then a change that must open a review
```

Verified on 2026-10-21 with `us.anthropic.claude-sonnet-4-6` from `us-east-2`: 15/15 valid
drafts on the first attempt, 95/95 quotes exact, p50 3.8 s
([`docs/PERFORMANCE.md`](docs/PERFORMANCE.md#live-bedrock-extraction-2026-10-21)). The
least-privilege IAM policy is in [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md#bedrock-access).

## License

[MIT](LICENSE)

# Release candidate checklist

What has been checked for `v1.0.0-rc1`, how it was checked, and what is still open.
Each line was actually checked. Open items say what they are waiting for.

## Verified (2026-10-18)

| Check | How | Result |
|---|---|---|
| Fresh clone builds and tests | `git clone`, new venv, `pip install -e "services/engine[dev]"`, `ruff check`, `ruff format --check`, `pytest`; `npm ci`, `npm run lint`, `npm run build` in `apps/web` (Python 3.12.13, Node 25.8.1) | all passed; 203 passed and 19 skipped on SQLite (the skipped tests need PostgreSQL) |
| Engine tests on PostgreSQL | `pytest` with `DATABASE_URL` set to PostgreSQL 14 | 222 passed; 223 on 2026-10-19, after the `empty` reset test |
| Web app against the real engine (2026-10-19) | `make web-integration`: a real browser, the built web app, the engine on PostgreSQL, no fixture fallback. The journey: clear, capture on Home, send the change, replay, review with before/after quotes, revise to version 2, graph, a possible change dismissed with a reason, an unrelated change, and the MCP trace panel | 4/4 on 2 consecutive runs; Ancy's fixture e2e suite still 9/9 |
| Web API types match the contract (2026-10-19) | `npm run generate:api`, then `git diff --exit-code` (now a CI step) | they had drifted: the web types were missing the `429` added to extract in PR #13. Regenerated |
| Container deployment from the fresh clone | `scripts/deploy_smoke.sh` (Docker 29.0.1) | `ok: true`; the build took 34 s, it was healthy 18 s after `up` and 12 s after restart, and the data was kept. Log: [`release/deploy-smoke.jsonl`](release/deploy-smoke.jsonl) |
| MCP interoperability | `make mcp-smoke WRITE=1` (Python SDK, both protocol versions), then the independent MCP Inspector CLI 2.9.0: `tools/list`, `tools/call`, and a wrong token | all succeeded; the wrong token got `401`. Logs: [`release/mcp-smoke.jsonl`](release/mcp-smoke.jsonl), [`release/inspector.json`](release/inspector.json) |
| Labeled evaluation | 40 cases, 2 runs on a fresh database, two real accounts | 40/40 both times; see [`EVALUATION.md`](EVALUATION.md) |
| Latency | `make benchmark` | [`PERFORMANCE.md`](PERFORMANCE.md) (2026-10-17) |
| Security controls | the threat → control → test table | [`../SECURITY.md`](../SECURITY.md) |
| CI on every pull request | jobs `engine`, `deploy-smoke`, `evaluate`, `web`, `integration` | must be green before the merge |
| Ancy's sign-off on evaluation cases `c09`–`d05` (2026-10-19) | Independently re-ran `make evaluate` (all 40, including the cross-account case via a second local engine instance) and read every one of Dhyey's 20 cases in `scripts/run_evaluations.py` | 40/40, both the shared run and my own independent one; no changes requested |
| Ancy's review of Demo Controls (`/demo`) and `tests/integration` (2026-10-19) | Read `demo-controls.tsx`, both API routes, and the integration spec; ran `make web-integration` myself against the real engine | 4/4; consistent with my existing conventions (styling, `aria-live`, error handling) — no changes requested |
| Dhyey's review of `DEVPOST_SUBMISSION.md` and `PRODUCT_FEEDBACK.md` (2026-10-19) | Checked every claim against the code, tests and this checklist | Corrected 3 claims: a "chaos" suite (it is failure-injection tests), a "mock calendar connector" (there are synthetic `mock_calendar` events and no connector), and a missing integration test and CI evaluation. Added the policy, graph limits and the Bedrock design to the description, and added product feedback for the MCP Python SDK, MCP Inspector and Bedrock (marked as not yet called live) |
| Live Amazon Bedrock (2026-10-21) | `make bedrock-smoke BEDROCK_RUNS=3`, `make bedrock-journey` and `make mcp-smoke WRITE=1` with `BEDROCK_ENABLED=true`, model `us.anthropic.claude-sonnet-4-6` from `us-east-2` | 15/15 valid drafts on the first attempt, 95/95 quotes exact, p50 3.8 s, about 2.4k input and 0.5k output tokens per draft. Both journeys (the demo sentence and one the script doesn't know) open the review, and the MCP `propose_decision` draft came from the model. Found and fixed: the live model marked the demo's "since…" link as only suggested, so the change raised nothing. Logs: [`release/bedrock-smoke.jsonl`](release/bedrock-smoke.jsonl), [`release/bedrock-journey.jsonl`](release/bedrock-journey.jsonl), [`release/mcp-smoke-bedrock.jsonl`](release/mcp-smoke-bedrock.jsonl) |
| Public HTTPS on AWS EC2 (2026-10-21) | `make deploy-ec2`, then from outside: `make mcp-smoke WRITE=1` and MCP Inspector against `https://16-59-171-41.sslip.io/mcp`, header and redirect checks, and a reboot | Let's Encrypt certificate; HTTP redirects to HTTPS; HSTS and the other headers present; `401` without the token; `/docs` and demo reset `404` in production; 8 tools on both protocol versions; `propose_decision` drafted by live Bedrock through the instance role; ready again 26 s after a reboot with data kept. Logs: [`release/public-mcp-smoke.jsonl`](release/public-mcp-smoke.jsonl), [`release/public-inspector.json`](release/public-inspector.json) |

The proof logs have been checked for secrets. They contain no tokens or passwords, and
only synthetic demo data.

## Open before submission

| Item | Owner | Waiting for |
|---|---|---|
| Demo video, under 3 minutes, public | Ancy | an actual recording session — `docs/DEMO_SCRIPT.md` is the rehearsed script, not the video |
| Devpost text: the video link, the AWS Builder fields (Bedrock is now live), and a final rule check | Ancy, with Dhyey | the video |
| Eligibility confirmed in writing for both teammates | both | the organizers |

## Tag the release

After this checklist's pull request is merged, and with CI green on `main`:

```bash
git checkout main && git pull
git tag -a v1.0.0-rc1 -m "Release candidate 1"
git push origin v1.0.0-rc1
```

To roll back, follow [`DEPLOYMENT.md`](DEPLOYMENT.md#roll-back). Code returns to an earlier
tag, every migration has a `downgrade()`, and the data can be restored with `pg_dump` and
`pg_restore`.

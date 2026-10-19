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

The proof logs have been checked for secrets. They contain no tokens or passwords, and
only synthetic demo data.

## Open before submission

| Item | Owner | Waiting for |
|---|---|---|
| MCP endpoint on public HTTPS, then `make mcp-smoke` and Inspector against that URL | Dhyey | a go-ahead to expose it and a choice of host or tunnel ([`DEPLOYMENT.md`](DEPLOYMENT.md#public-https)) |
| A live Bedrock `propose_decision`, with latency and token counts (`make bedrock-smoke`) | Dhyey | working AWS credentials and model access |
| Ancy's sign-off on evaluation cases `c09`–`d05` | Ancy | — |
| Ancy's review of Demo Controls (`/demo`) and `tests/integration`, which Dhyey added in her area | Ancy | — |
| Demo video, under 3 minutes, public | Ancy | — |
| Devpost text, product feedback, friction log | Ancy, with Dhyey's review | — |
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

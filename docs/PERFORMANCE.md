# Engine latency

Measured, not estimated. Reproduce with `make benchmark` (script: `scripts/benchmark.py`)
against an engine running in `DEMO_MODE` with `DEMO_RESET_KEY` set.

## Setup (2026-10-17)

| | |
|---|---|
| Machine | Apple M1, 8 cores, macOS 26.5 |
| Engine | one `uvicorn` worker, Python 3.12.13, no reload, `LOG_LEVEL=WARNING` |
| Database | PostgreSQL 14.19 on the same machine, over TCP |
| Client | same machine, one warm keep-alive connection, requests sent one at a time |
| Runs | 50 per operation, all on the same demo account |
| Extraction | `deterministic_demo` (scripted, no Bedrock); `EXTRACT_RATE_PER_MINUTE=0` so the limit did not interfere |

Each event iteration starts from the freshly reset family-trip scenario. The reset is not
timed.

## Results

All 450 timed calls succeeded (0 failures).

| Operation | What is timed | p50 ms | p95 ms | max ms |
|---|---|---:|---:|---:|
| `healthz` | `GET /healthz`: HTTP and framework floor | 0.8 | 2.1 | 6.8 |
| `extract` | `POST /decisions/extract`: scripted extraction, grounding, draft | 2.8 | 4.7 | 37.6 |
| `confirm` | `POST /decisions`: save graph, evidence, idempotency record | 7.6 | 12.3 | 27.7 |
| `change_to_review` | `POST /events` that conflicts, then `GET /alerts` lists the alert | 12.9 | 21.4 | 25.6 |
| `unrelated_change` | `POST /events` that must not alert; checked that it did not | 4.2 | 6.3 | 11.5 |
| `mcp_initialize` | new MCP session (`initialize` handshake over Streamable HTTP) | 4.7 | 14.7 | 32.0 |
| `mcp_tools_list` | `tools/list` in an open session | 7.3 | 10.4 | 63.5 |
| `mcp_read_call` | `tools/call continuum.list_pending_reviews` | 7.6 | 14.9 | 306.5 |
| `mcp_write_call` | `tools/call continuum.record_change` (new event each call) | 7.9 | 29.7 | 78.3 |

`change_to_review` is the engine's share of "event submitted → review shown". The web
client's render time comes on top of it and is not measured here.

The single slow `mcp_read_call` (306 ms) was a one-off. p95 stayed at 14.9 ms, and the
cause was not investigated.

## Not measured

- **Bedrock extraction latency.** Live Bedrock calls are still blocked on AWS credentials.
  When they work, `make bedrock-smoke` records the latency and token counts of one call in
  `extraction_run`. Expect it to dominate `extract`.
- **Concurrent load and throughput.** The concurrency tests in
  `tests/integration/test_graph_persistence.py` and `test_failures_postgres.py` check
  correctness under races, not speed.
- **Network distance to a public host.** These figures are loopback only.

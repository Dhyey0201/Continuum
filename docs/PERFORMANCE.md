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

## Live Bedrock extraction (2026-10-21)

`make bedrock-smoke BEDROCK_RUNS=3`: five synthetic sentences, three runs each, one
Converse call per draft with the forced tool. Two sentences are the demo ones; three are
sentences the demo script doesn't know. Model `us.anthropic.claude-sonnet-4-6` (US
cross-region inference profile) called from `us-east-2`, from the same Apple M1 machine.
Log: [`release/bedrock-smoke.jsonl`](release/bedrock-smoke.jsonl).

| Measure | Result |
|---|---|
| Calls that returned a valid draft | 15 / 15, all on the first attempt (no repair retry) |
| Quotes in the drafts that are exact spans of the input | 95 / 95; grounding dropped nothing and never lowered confidence for an invented quote |
| Latency p50 / p95 / max | 3,824 / 4,431 / 4,856 ms (min 3,085) |
| Tokens per call | 2,369 input on average (mostly the tool schema and rules); 420–594 output |
| Model's own confidence | `high` 12, `medium` 3 (the "team dinner" sentence, which has no date for the dinner itself) |

Bedrock dominates `extract`: the scripted extraction above takes 2.8 ms at p50. Through
the engine (`make bedrock-journey`) and over MCP (`propose_decision` in
[`release/mcp-smoke-bedrock.jsonl`](release/mcp-smoke-bedrock.jsonl)), a draft took
4.2–4.4 s.

## Not measured

- **Concurrent load and throughput.** The concurrency tests in
  `tests/integration/test_graph_persistence.py` and `test_failures_postgres.py` check
  correctness under races, not speed.
- **Network distance to a public host.** These figures are loopback only. Over the
  internet to the public EC2 endpoint in `us-east-2`, one MCP smoke run (2026-10-21) saw
  79–95 ms for `list_pending_reviews` and 83–185 ms for `record_change` (one call each, not a
  benchmark); the benchmark itself needs demo mode, which production refuses.

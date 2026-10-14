# Work log

Accurate, dated record of what each person actually did. Newest first.

| Date | Owner | Work done | Notes / blockers |
|---|---|---|---|
| 2026-10-14 | Dhyey | Persisted confirmed decisions with evidence provenance and idempotent replay; list/get/graph endpoints with owner isolation; reverse-dependency impact traversal; idempotent event ingestion with deterministic fact matching; fixture loader (`make seed`, `/demo/reset`); fixture conformance and Postgres concurrency tests | Catch-up: Day 2 persistence + Day 3 graph/events in one change. Alerts and state changes are Day 4 |
| 2026-10-13 | Dhyey | Bedrock Converse extraction adapter (forced tool call, timeout, concurrency cap, one repair retry), deterministic grounding of quotes and dates, labelled demo extraction, `/decisions/extract`, redacted `extraction_run` records, tests | Live Bedrock call not yet run: local AWS credentials are invalid |
| 2026-10-12 | Dhyey | Published v1 API contracts (OpenAPI, JSON Schemas, 3 scenario fixtures), auth + route stubs, 14-table data model and first migration, contract/DB tests | Fixtures ready for web mocking |
| 2026-10-11 | Dhyey | Initialized repo, local dev stack (Postgres + FastAPI engine), health/readiness endpoints, CI | Day 1 of the sprint |

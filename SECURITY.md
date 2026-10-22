# Security

Continuum is a hackathon prototype that stores **synthetic demo data only**.

- Secrets come from environment variables; `.env` is git-ignored. Never commit tokens or AWS credentials.
- Every data query is scoped by the authenticated owner; client-supplied owner IDs are never trusted.
- `DEMO_MODE` and demo reset endpoints are refused in production configuration.
- Conversation text, calendar events and evidence are treated as untrusted data, never as instructions.

## Threats, controls and the tests that check them

| Threat | Control | Checked by |
|---|---|---|
| Prompt injection in event or conversation text | Text is stored and quoted as data; no tool or route acts on its content; explanations are templates over stored facts | `test_event_text_is_stored_as_data_not_obeyed`, `test_event_text_is_data_not_instructions` (MCP), `test_prompt_frames_user_text_as_data`, evaluation cases `c14` and `n06` |
| Invented reasons or evidence | Quotes must be found in the user's text; unsupported reasons, assumptions and edges are dropped | `tests/unit/test_grounding.py`, `test_confirm_rejects_tampered_evidence` |
| Cross-owner access | Every repository query filters by the token's owner; another owner's IDs return `404` | `test_another_account_can_neither_see_nor_change_my_records` (two real accounts: read, revise, archive, delete, dismiss), `test_other_owners_*`, evaluation case `n10` (two engines, two accounts, one database) |
| Unauthenticated MCP use | Bearer check before the MCP SDK runs, re-checked inside each tool; `Host`/`Origin` allowlist against DNS rebinding | `test_requests_without_valid_token_are_401_and_reveal_nothing`, `test_foreign_host_header_is_rejected` |
| Duplicate writes from retries | Idempotency keys per owner, unique source-event versions, one open alert per change | `test_retried_writes_are_applied_once`, `test_concurrent_retries_under_one_key_store_one_event` (PostgreSQL) |
| Stale writes from two tabs | `expected_version` optimistic lock, `409 stale_version` | `test_revise_with_a_stale_version_is_409`, `test_concurrent_revisions_of_one_version_let_exactly_one_win` |
| Partial saves when the database fails mid-write | Event, evidence, alert and state changes share one transaction; nothing commits on error, and a retry with the same key succeeds | `test_event_whose_alert_cannot_be_saved_leaves_no_trace`, `test_revision_that_cannot_be_saved_keeps_the_current_version`, `test_confirm_that_cannot_be_saved_stores_no_partial_graph`, the PostgreSQL versions in `test_failures_postgres.py`, and the MCP version `test_a_failed_write_is_an_internal_error_and_saves_nothing` |
| Error messages leaking internals | Unexpected errors return a fixed `internal_error` message; the cause is only logged; logs never carry request bodies | the rollback tests above assert that no SQL or exception text is returned |
| Oversized requests | `MAX_REQUEST_BYTES` (64 KiB) on every route including `/mcp`, checked before routing; chunked bodies are counted | `test_oversized_*` |
| Runaway Bedrock cost | Per-owner draft rate limit shared by REST and MCP (`429`, `Retry-After`), concurrency cap, input and output token caps, timeouts | `test_extraction_is_rate_limited_per_account`, `test_drafting_is_rate_limited`, `test_concurrency_cap_refuses_instead_of_queueing` |
| Weak production configuration | `APP_ENV=production` refuses demo mode, the placeholder or short (under 32 characters) token, and wildcard origins or hosts | `tests/unit/test_config.py` |
| Public host exposure | Only 80 and 443 are open (80 redirects to HTTPS); SSH only from the owner's IP; the engine and database ports are not published; Let's Encrypt TLS through Caddy; `APP_ENV=production`; Bedrock through an invoke-only instance role with IMDSv2 required, so no AWS keys on the host; encrypted disk; secrets generated on the host, outside the checkout | the public checks in `docs/RELEASE.md`: `401` without the token, `404` for `/docs` and demo reset, HSTS and headers present; `scripts/deploy_ec2.sh` ships `git archive HEAD` only |
| Browser-side exposure | `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, and HSTS in production; the token is only held server-side by the web proxy | `test_every_response_carries_security_headers`, `test_production_adds_hsts` |
| Data retention | Owner delete removes the decision, its nodes, alerts, revisions and quotes nothing else cites | `test_delete_removes_the_decision_and_its_quotes` |

Known limits: one shared token rather than per-user OAuth, also on the public endpoint, and in-process rate limits
and MCP sessions, which means one engine instance (see `docs/DEPLOYMENT.md`).

To report a vulnerability, open a private GitHub security advisory on this repository rather than a
public issue.

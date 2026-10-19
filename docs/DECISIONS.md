# User journeys and screen acceptance

Owner: Ancy. This is the scoped product/UX reference for `apps/web`; the authoritative spec
is `CONTINUUM_AI_MASTER_BUILD_SPEC.md` (sections 1 and 8) — this document just tracks what's
actually built against it, and is updated as screens go from stub to real.

## 1. Primary user story — "Friday became Saturday"

> I'm a busy student/working adult. I tell my assistant a plan and why. Later, something that
> plan depended on changes. I want to be told, with the receipt, not left to notice too late.

Monday → Wednesday → Sunday walkthrough (master spec §1.4):

1. **Capture.** User describes a decision in their own words. Continuum drafts a decision,
   its stated reason, one assumption and one commitment — each with the exact quote it came
   from. Nothing is saved until the user reviews and confirms it.
2. **Change.** New information contradicts the assumption (a restated fact, or a connected
   source). Continuum flags the decision for review and explains, in plain language, what
   changed and why it might matter — never claiming certainty it doesn't have.
3. **Revise.** The user decides what to do. Continuum records the revision, keeping the
   original reasoning and the new one both visible.
4. **Why.** The user can ask "why did I change this?" and get a short, cited timeline —
   constructed from stored facts, never invented.
5. **Negative case.** An unrelated change must not raise an alert. Reliability, not theatrics.

## 2. Screens

| Screen | Route | Status | Notes |
|---|---|---|---|
| Home / Conversation | `/` | **Live** | Describe a decision → review/edit the draft → confirm. Falls back to a clearly-labelled scripted fixture only when the engine 501s or is unreachable (see `apps/web/src/lib/fixtures`). Also hosts `McpTracePanel` — see §2a. |
| Decision Library | `/decisions` | **Live** | Reads `GET /decisions` from the real engine. Empty state when there are none yet; an honest error state if the engine can't be reached — never a fabricated list. |
| Decision Details | `/decisions/[id]` | **Live** | Reads `GET /decisions/{id}`. Assumptions, commitments and every evidence excerpt behind them, with state/status badges. 404s to Next's not-found page for an unknown id. |
| Decision Graph | `/graph` | **Live** | Reads `GET /graph`, optionally scoped to one decision. React Flow canvas (`DependencyGraph`) plus a plain-text edge list as the keyboard/screen-reader alternative (master spec §8.3). Layout is a fixed 4-column arrangement by node kind — no auto-layout library, no animation, per §12.2's catch-up guidance. |
| What Changed? (Reviews) | `/reviews` | **Live** | Reads `GET /alerts?state=open`. `ImpactReview` cards show the original vs. new evidence quote side by side, severity/certainty, and the impacted nodes. Dismiss needs a reason and calls `POST /alerts/{id}/dismiss`. |
| Trust Center | `/settings` | **Stub** | Privacy/consent copy is in place; the controls are visually present but marked "Coming soon" — nothing here is wired to a real toggle yet. |
| Demo controls | `/demo` | **Live** | Not in the nav; for rehearsals and the demo. **Clear demo data** empties the account. **Load scenario** resets it to a fixture's saved decision (`POST /demo/reset`, with the reset key held server-side). **Send the change** posts that fixture's change event to the real `POST /events`, stamped with the time of the click, and shows the impact. Sending again from the same page is a replay, and the page shows that the engine deduplicated it. Checked against the real engine by `tests/integration` (added by Dhyey, 2026-10-19; for Ancy's review). |

Decision Details also gained, this round: a "needs review" banner linking to `/reviews` when
`open_alert_ids` is non-empty; a **Revise** panel (`RevisionForm`) that patches title,
effective date, assumption state (invalidated/restored), commitment wording, or adds one new
commitment, with optimistic-lock handling for a stale `expected_version`; and a **Why this
decision looks the way it does** timeline (`DecisionTimeline` + `RevisionDiff`) reading
`GET /decisions/{id}/timeline`, built only from stored facts.

## 2a. The MCP trace panel (master spec §4, §6.2)

The REST flow above is the product experience. Independently of it, `McpTracePanel` on Home
calls the real `services/engine` MCP server over Streamable HTTP — the official TypeScript
SDK (`@modelcontextprotocol/sdk`) as a client, the same transport Dhyey validated with MCP
Inspector (`docs/MCP_COMPATIBILITY.md`), not a REST call relabelled. It's a visible, one-click
proof that the platform requirement is real, not a replacement for the REST product flow.

`src/lib/mcp/client.ts` (server-only) connects, calls a tool, and returns a trace: status,
latency, negotiated protocol version, and the raw output or error. The Route Handler
(`/api/mcp/call`) only allows two tools — `continuum.propose_decision` (drafts only, nothing
visible until the existing REST confirm flow is used) and `continuum.list_pending_reviews`
(read-only). The other six tools (`confirm_decision`, `record_change`,
`get_impacted_decisions`, `explain_decision`, `revise_decision`, `dismiss_review`) are
real and demoable with an independent client (MCP Inspector, `make mcp-smoke`), but this
generic browser-facing endpoint deliberately doesn't expose them — that would be a backdoor
around the validation the dedicated REST-proxy routes already do for the same actions.

## 3. What "Live" means here

A screen marked **Live** calls the real `services/engine` for its data and shows the engine's
actual response — including its error and empty states. It does not mean every underlying
engine feature is finished (Archive and Delete exist on the engine but have no frontend yet,
see §5); it means this screen doesn't fabricate anything in place of what's missing.

## 4. Accessibility baseline (master spec §8.3)

Keyboard navigable; every graph node has a textual equivalent; focus states are visible;
`prefers-reduced-motion` is trivially satisfied since nothing here animates; voice input is an
explicitly optional convenience — typing always works, and there's no microphone icon to break
on unsupported browsers because none has been added yet.

## 5. Known gaps going into Day 6

- Archive and delete have no frontend yet, even though `POST /decisions/{id}/archive` and
  `DELETE /decisions/{id}` are real on the engine — deliberately cut to keep each round
  scoped to its exit gate rather than everything the engine happens to support.
- `PrivacyControls` (Trust Center) is still a static stub.
- The MCP demo endpoint only exposes 2 of the 8 tools to the browser by design (§2a); proving
  the other six still requires an independent client, which is what the engine's own
  `tests/mcp` suite and `make mcp-smoke` do.
- The full Monday → Wednesday → review → Sunday journey (plus the negative case) is verified
  manually against the real running engine, not yet as an automated integration test — CI's
  `web` job doesn't run `services/engine` + Postgres, so Playwright's alert/revise/dismiss/MCP
  coverage is still limited to each page's honest "unreachable" state (see
  `tests/e2e/pages.spec.ts`, `tests/e2e/mcp-trace.spec.ts`).

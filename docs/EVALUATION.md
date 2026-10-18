# Evaluation

Measured, not estimated. Reproduce with `make evaluate` (script: `scripts/run_evaluations.py`)
against a running engine. See `docs/PERFORMANCE.md` for latency instead of correctness.

## What this measures, and what it deliberately doesn't

Master spec §10.3 asks for 40 labeled cases (15 conflicting, 10 non-conflicting, 10
ambiguous, 5 duplicate/replay/correction), generated and labeled by both of us, Dhyey
reviewing the labeling. §13 scopes **Ancy's** share to "at least 20 evaluation cases." This
is that 20 — 8 conflicting, 5 non-conflicting, 5 ambiguous, 2 duplicate/correction — not a
claim that the full 40-case dataset or Dhyey's review is done.

Every case bypasses `POST /decisions/extract` and confirms a hand-built, fully-grounded
`DecisionProposal` directly, the same way `packages/contracts/fixtures/
negative-unrelated-event.json` already does. That's deliberate, not a shortcut: the demo
extraction mode only recognizes 2 scripted inputs without a live Bedrock call
(`services/engine/app/services/demo_extractions.py`), and AWS credentials are still invalid
locally (Dhyey's 2026-10-13 note in `docs/WORK_LOG.md`), so a 20-case dataset exercising
arbitrary text through real extraction isn't honestly measurable yet. What **is** measurable
without Bedrock, and is the most valuable thing to verify end-to-end right now, is the
contradiction/impact/alert/revision layer — exactly the feature the product is named for.
This is a different, complementary kind of proof from `services/engine`'s own unit tests
(`tests/unit/test_event_matching.py`, `tests/unit/test_review_and_revisions.py`, etc.): those
call service functions directly; this hits the real HTTP contract end to end, the way a user
or an MCP client actually would.

## Dataset

| Category | Count | What it checks |
|---|---:|---|
| Conflicting | 8 | A verified date change that breaks the order the decision depended on → `needs_review`, assumption `challenged` |
| Non-conflicting | 5 | An unrelated change, or a verified change that keeps the order (3 of the 8 conflicting-style dates move, but on the same side of the decision's day — the master spec §1.4 "Friday became Thursday" case is case `n03`, verbatim) → `no_impact` |
| Ambiguous | 5 | A status change on the matching subject with no date named → `possible_change`, assumption state unchanged |
| Duplicate / correction | 2 | `d01`: the identical event resent with the same idempotency key → deduplicated, one alert. `d02`: a second event moves the date back onto the one the user originally quoted → the alert resolves, the assumption is `restored` |

Each case's full text, facts, and expected outcome are in `scripts/run_evaluations.py`
(`CONFLICTING`, `NON_CONFLICTING`, `AMBIGUOUS`, `DUPLICATE_CORRECTION`), not duplicated here —
reading the one source of truth beats two copies drifting apart.

## Scoring

A case's "actual" outcome is read from **its own decision's open alerts** after the event(s)
settle (`GET /alerts?state=open`, filtered to that `decision_id`), not the event's top-level
`impact` field. The two differ in a way worth naming: `impact` correctly reports every
decision the change affected account-wide, and this demo account carries days of accumulated
manual-testing data that happens to share some vocabulary (a car, a flight, a presentation)
with these cases. Scoping to each case's own decision is what makes the dataset's result
depend only on that case, not on what else happens to be sitting in the database.

## Results (2026-10-17, local Postgres, 2 independent runs, 20/20 both times)

| Metric | Result | Target (§10.4) |
|---|---:|---:|
| Conflict recall | 1.00 (9/9) | ≥ 0.85 |
| Conflict precision | 1.00 (9/9) | ≥ 0.90 |
| False alert rate on non-conflicting | 0.00 (0/5) | 0 |
| Ambiguous cases classified as "possible change" | 1.00 (5/5) | — |
| Overall pass rate | 1.00 (20/20) | — |

Recall/precision are computed over every case where `needs_review` is the correct final
answer (the 8 conflicting cases plus `d01`'s still-open replayed alert — not `d02`, whose
correction resolves it), against every case where the engine actually raised `needs_review`,
account-wide. With 20 cases this is a small, reproducible proof-of-concept, not a
statistically strong generalization claim.

## A bug this surfaced, worth being honest about

The first run scored 17/20, not from the engine but from this script: `now` was captured
once at the top of the run and reused (with a +1s offset) for every case's event timestamp.
By case 20, after 19 real network round trips, that stale timestamp was earlier than the
evidence the server had actually captured moments before, in real wall-clock time — making a
correction event look "older" than what it was correcting, which the engine correctly
refuses to let overrule a more recent statement (`services/engine/app/services/
contradiction.py`'s `older` check, spec §5.2). Capturing `now` fresh immediately before each
case's events fixed it; a metric formula bug (recall computed as 1.125, impossible for a
ratio) was also caught and fixed in the same pass. Reported here instead of quietly fixed,
per the master spec's instruction to report actual outcomes, not invented ones.

## Still open

- The other ~20 cases, and Dhyey's review/sign-off on all 40 — not done.
- `scripts/run_evaluations.py` isn't in CI; it needs a running engine + Postgres, like
  `deploy-smoke`, which already runs as a CI job. Wiring it in similarly is a reasonable next
  step, not done here.
- Extraction-quality metrics (`Extraction evidence precision`, §10.4) need a live Bedrock
  call to measure honestly for arbitrary text; blocked on the same AWS credentials issue as
  `bedrock-smoke`.

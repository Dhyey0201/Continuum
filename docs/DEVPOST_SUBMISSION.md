# Devpost submission draft

Draft only — not submitted. Reviewed by Dhyey on 2026-10-19 (see `docs/RELEASE.md`).
Every status claim below is checked against `docs/RELEASE.md` as of 2026-10-19; re-check it
isn't stale before actually submitting.

## Title

**Continuum AI — The Assistant That Remembers Why**

## Short description

Continuum gives AI assistants decision memory: it stores the reasons and assumptions behind
a commitment, detects when new information changes those assumptions, and helps people
revisit plans safely — never silently, always with the receipt. Built as a provenance-aware
temporal dependency engine with real Streamable HTTP MCP tools, an Alexa+-style interactive
simulation, and live Amazon Bedrock extraction (Claude Sonnet 4.6) grounded in the user's
own words.

## Long description — outline

1. **Problem and audience.** Reminder apps store *what*; they don't store *why*, so they
   can't tell you when *why* stops being true. One concrete scenario: a trip planned around
   a presentation date; the presentation moves; nothing notices until it's too late. The
   audience is busy students and working adults, not every domain.
2. **Why regular reminders fall short.** The decision dependency model: Decision
   DEPENDS_ON Assumption; Commitment DEPENDS_ON Decision. A change event is matched to an
   assumption, then the engine walks that graph to find what's actually affected. Only
   stated, user-confirmed edges count, and the walk is capped at depth 4 and 100 nodes.
3. **Live demonstration.** Capture → source-backed graph → a change event → the review card
   with before/after evidence → a user-confirmed revision → the cited timeline. Plus the
   negative case: an unrelated change raises nothing. See `docs/DEMO_SCRIPT.md`.
4. **Technical implementation.** Real MCP server, Streamable HTTP, protocol 2025-11-25 and
   2026-07-28, 8 tools, independently checked with MCP Inspector (`docs/MCP_COMPATIBILITY.md`).
   Deterministic contradiction policy, not vector search (`services/engine/app/services/
   contradiction.py`): a verified date change that breaks the plan's order needs review, a
   possible change only asks the user to confirm, and a change back to the quoted day closes
   the review. Versioned revisions with optimistic locking. Owner-scoped everywhere;
   checked with two real accounts attempting each other's data (`SECURITY.md`). Bedrock
   extraction uses the Converse API with one forced tool, and quotes and dates are grounded
   in code against the user's own words. Live on Claude Sonnet 4.6: 15/15 valid drafts on the
   first attempt, 95/95 quotes exact, p50 3.8 s; a draft from the live model, confirmed, then
   changed, opens the review (`docs/PERFORMANCE.md`).
5. **Privacy and limitations.** Nothing saved without explicit confirmation. Synthetic demo
   data only. Calendar changes are synthetic events (source `mock_calendar`), sent from Demo
   Controls or the `record_change` tool; there is no real calendar connector. No native Alexa+
   device integration — a simulation, stated as such everywhere it could be mistaken for one.
   No purchases or external actions; commitments are app-owned reminders only.
6. **Testing and actual recorded metrics.** 40 labeled cases, 40/40 on 2 independent runs
   (conflict recall 1.00, precision 1.00, false alert rate 0.00 — `docs/EVALUATION.md`),
   and again in CI on every pull request. A browser test runs the whole demo against the real
   engine in CI. Measured latency, not estimated (`docs/PERFORMANCE.md`). A reproducible
   deploy-smoke test, and failure-injection tests showing that a database failure mid-write
   saves nothing (`SECURITY.md`).
7. **Team contributions.** Ancy: product, `apps/web`, evaluation dataset (20 of 40 cases),
   demo script. Dhyey: `services/engine`, MCP server, DB, Bedrock adapter, deployment,
   security hardening, the other 20 eval cases and the CI evaluation job, Demo Controls and
   the browser integration tests. Both: joint review of the other's area before merge.
8. **What's next.** A larger live extraction benchmark
   than the 15 calls measured so far; a real usability study beyond the two of us; Archive/Delete in
   the frontend (the engine already supports both).

## Mandatory checklist (master spec §17.4) — current status, not aspirational

- [ ] Eligibility for both teammates confirmed in writing, including Dhyey's former Amazon
      internship — **not done**; organizers haven't been asked yet (`docs/RELEASE.md`)
- [ ] Both joined the hackathon and agreed to the rules — not independently confirmed here
- [x] Alexa+ is the primary track; AWS Builder only if Bedrock is actually called live —
      Bedrock **is** called live since 2026-10-21 (`docs/RELEASE.md`), so AWS Builder can be
      entered
- [x] Repository has complete source, install/run/seed/test docs (root `README.md`), a
      license (`LICENSE`, MIT), dependency attribution via lockfiles
- [ ] Repository access (public, or private with the exact required reviewers) — not
      verified against the *current* Devpost instructions; re-check before submitting
- [x] MCP ≥2025-11-25 Streamable HTTP, independently verified — MCP Inspector CLI,
      `docs/MCP_COMPATIBILITY.md`, `docs/release/inspector.json`
- [x] Simulator described as simulated, everywhere, including this document
- [ ] Video: public, English, under 3 minutes — **not recorded**; `docs/DEMO_SCRIPT.md` is
      the script to film, not the video
- [ ] Video shown to demonstrate the real running project, real vs. synthetic data clearly
      labeled, real tools and version history — depends on the unrecorded video
- [x] Project description names the actual track technologies and what works now (this doc,
      §4 above)
- [x] Product feedback covers every Amazon/MCP/AWS tool actually used — `docs/
      PRODUCT_FEEDBACK.md`, including the live Bedrock results
- [ ] AWS Builder fields (which services, why): Amazon Bedrock (Converse API, forced tool
      use, Claude Sonnet 4.6 through a US inference profile) drafts decisions; Amazon EC2
      hosts the public MCP endpoint (Docker, Caddy TLS) and calls Bedrock through an IAM
      instance role with an invoke-only policy. Still to write in the form
- [x] Friction log, accurate not invented — `docs/FRICTION_LOG.md`
- [x] No third-party trademarks, no sensitive data — Amazon/Alexa named only descriptively,
      never as if officially affiliated; all demo data synthetic
- [ ] Final rule check at the official rules URL before submitting — do this last, not now

## Honest gaps if submitted today

The demo video and written eligibility confirmation are the two items standing between
this draft and an actual submission. Both are named as open in `docs/RELEASE.md`; none are
hidden here. Live Bedrock and the public HTTPS MCP endpoint are done (2026-10-21).

# Demo script

A rehearsal script for the submission video (master spec §16), built against the actual
running app — every screen, button label and line of copy named below exists and was
exercised while writing this, not invented for the video. The API latency inside each step
is measured (`docs/PERFORMANCE.md`); the pacing of talking and reading is a rehearsal
target, not a timed recording — this still needs an actual human rehearsal with a stopwatch
before filming, which is listed as open in `docs/RELEASE.md`.

Total target: **2:45**, under the video's 3-minute limit with room to breathe.

## Setup, before recording starts

```bash
make dev                                   # engine on :8000
cd apps/web && npm run build && npm start  # web on :3000, against the real engine
```

Open `/demo` and press **Clear demo data** so the account starts empty — the capture that
follows is real, not a replay of existing data.

## Script

| Time | Screen / action | Say | Why this, for the judge |
|---|---|---|---|
| 0:00–0:12 | Home (`/`) | "Reminders remember *what*. Continuum remembers *why*." | Hook; the one-line pitch from `docs/DECISIONS.md` §1 |
| 0:12–0:35 | Type (or click the sample): *"I'm visiting my parents Saturday, since my presentation is Friday. Remind me to book a train Friday evening."* Press **Draft decision**. | "I tell it what I decided, and why." | Real extraction call, not a canned screenshot — the draft that appears quotes the sentence back, span for span |
| 0:35–0:55 | Review the draft: title, the quoted assumption, the quoted commitment. Press **Save decision**. | "It shows me exactly what it heard before saving anything." | Consent-first capture (§1.3); evidence spans, not a flat reminder |
| 0:55–1:10 | `/graph` | "Underneath, it's not a list — it's a graph: the commitment depends on the decision, which depends on the assumption." | `DependencyGraph`; the thing a reminder app doesn't have |
| 1:10–1:35 | `/demo`, **"Friday became Saturday"** card → **Send the change** | "Now the presentation moves. A calendar or a conversation reports it — same thing the engine sees either way." | Real `POST /events` against the real engine, not a mocked response |
| 1:35–1:55 | `/reviews` | "Here's the review: the original quote, the new one, and what it might affect — never more certain than it actually is." | Before/after evidence (`ImpactReview`); "possible change" vs. a confirmed one, never conflated |
| 1:55–2:15 | Open the decision, press **Revise this decision**, change the title to "Visit parents Sunday" and the date, mark the assumption invalidated, write the reason, **Save revision** | "I decide what happens next. It keeps the old reasoning and the new one, both visible." | Versioned revision, optimistic lock, cited timeline — agency and safety (§1.3) |
| 2:15–2:28 | Home, **"see it work through the real MCP server"** panel → **Call continuum.list_pending_reviews** | "And this isn't REST wearing an MCP label — it's the real Streamable HTTP MCP server, the same one MCP Inspector talks to." | Independent tool call shown live, satisfying §4's "at least one real tool invocation through MCP" |
| 2:28–2:40 | `/demo`, **"Unrelated event"** card → **Send the change** → `/reviews` (empty) | "An unrelated change raises nothing. That's reliability, not just a feature." | The negative case — master spec §1.4 and the demo script's own prior guidance: reliability over theatrics |
| 2:40–2:45 | Final tagline + repo/Devpost name | "Continuum: the assistant that remembers why." | Clean finish |

## Recording rules (master spec §16)

- Actual running app throughout — no compositing a different take's output into a "live"
  moment. Cutting for time and adding captions is fine.
- State on screen or in narration that the data is synthetic and the client is a simulation,
  not a deployed Alexa+ skill.
- Do one live, unscripted variation after the main take — e.g. edit the presentation to
  *Thursday* instead of Saturday and show that no false alert fires (the order-preserving
  case already proven in `docs/EVALUATION.md`'s case `n03`), or retract the change and watch
  a review clear. This is required, not optional: it's the difference between a scripted
  demo and a working system.
- English, public on YouTube or Vimeo, under 3 minutes, captioned.

## What this script does not claim

No video has been recorded yet — this is the script to rehearse and film against, not a
transcript of one. Timings are a planning target; a live take will run long or short in
places (reading the graph, typing the revision reason) and should be re-timed against an
actual rehearsal, not against this table.

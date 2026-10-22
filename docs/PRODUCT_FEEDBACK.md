# Product feedback

Ancy's tools first, then Dhyey's (the MCP Python SDK, MCP Inspector and Amazon Bedrock).
Each entry uses the same template: goal, onboarding, what worked, friction, workaround,
requested fix, whether we'd use it again, evidence. Honest answers, not a sales pitch.

## @modelcontextprotocol/sdk (TypeScript), 1.32.1

**Goal:** an independent MCP client, separate from Dhyey's Python server code, calling the
real engine's Streamable HTTP endpoint from `apps/web`'s own backend (`src/lib/mcp/client.ts`)
to prove a real tool invocation outside REST (master spec §4).

**Onboarding:** maybe 20 minutes from "never touched the TS SDK" to a working call. The
friction was entirely about subpath imports (`@modelcontextprotocol/sdk/client/index.js` for
`Client`, `.../client/streamableHttp.js` for the transport — not re-exported from a single
top-level barrel) and finding where custom headers go (`requestInit` on the transport
constructor, for the bearer token).

**Worked well:** once connected, `client.callTool({ name, arguments })` just works, and the
result's `structuredContent` is already the exact same JSON shape as the matching REST
response — because Dhyey's tools really do call the same service functions, this needed
zero extra type mapping on the TypeScript side.

**Friction:** no top-level export list in the docs showing which subpath has what; had to
read the package's own `exports` map in `node_modules` to find `Client` and
`StreamableHTTPClientTransport`. Low severity — a few minutes with `grep`, not a blocker.

**Workaround:** read `node_modules/@modelcontextprotocol/sdk/package.json`'s `exports` field
directly.

**Requested fix:** a "quick start, non-Python" page listing the exact import paths for a
plain HTTP client (as opposed to building a server), since most of the current docs assume
you're building the server side.

**Would use again?** Yes — once the two import paths are known, it's a small, predictable
API, and proving MCP works end to end without reusing the server's own language was
genuinely worth the 20 minutes.

**Evidence:** `apps/web/src/lib/mcp/client.ts`; PR #12.

## Next.js 16 (App Router, Turbopack)

**Goal:** the whole `apps/web` client — Server Components reading the engine live, Route
Handlers proxying to it, Client Components for the interactive pieces.

**Onboarding:** `create-next-app` scaffolded cleanly in minutes.

**Worked well:** Server Components fetching the engine directly, with no client-side loading
state needed for read-only pages (`/decisions`, `/decisions/[id]`, `/graph`), made the "honest
error state, no fabricated data" requirement (master spec §7.4) nearly free to build correctly.

**Friction:** the new **Cache Components** feature (`cacheComponents: true`, on by default in
the generated `next.config.ts`) requires every dynamic data read to be wrapped in `<Suspense>`
or explicitly opted out, or the build fails outright on pages that read `searchParams` —
`/decisions` wouldn't build until this was understood. Severity 3: it didn't just warn, it
blocked the production build with a non-obvious error pointing at an unrelated component.

**Workaround:** turned `cacheComponents` off in `next.config.ts`. There's no caching benefit
these pages need yet (they read the engine live, every time), so the feature bought nothing
here and cost a debugging session.

**Requested fix:** a build-time message that names the actual page/route at fault, not a
stack trace through a shared layout component.

**Would use again?** Yes, with `cacheComponents` off by default until a page actually needs
it.

**Evidence:** `apps/web/next.config.ts`; PR #8.

## @xyflow/react (React Flow), 12.x

**Goal:** `DependencyGraph` — the decision/assumption/commitment/evidence map.

**Worked well:** no coordinates come from the engine (nodes are just a flat list), and a
fixed 4-column layout by node kind, with no auto-layout library, was enough for a readable,
honest graph — resisting the urge to add a heavier dependency (`dagre`, `elkjs`) for an MVP
was the right call, and the library didn't fight that choice. Click-to-inspect and the
built-in pan/zoom controls worked with no configuration.

**Friction:** none worth logging. It's a mature library and did exactly what the README
promised.

**Would use again?** Yes.

**Evidence:** `apps/web/src/components/graph/dependency-graph.tsx`.

## openapi-typescript, 7.x

**Goal:** a strict generated client typed against `packages/contracts/openapi.yaml`, so a
drift between the frontend's assumptions and the engine's real contract is a compile error,
not a runtime surprise.

**Worked well:** regenerating after Dhyey's contract changes (`npm run generate:api`) and
letting `tsc` point at exactly what broke was faster and more trustworthy than hand-maintained
types would have been across 7 days of a changing contract.

**Friction:** fields with a Pydantic `default_factory` (e.g. `assumptions: list[...] =
Field(default_factory=list)`) generate as optional (`assumptions?:`) in TypeScript, since
OpenAPI's "required" list doesn't capture "has a default" — even though the engine always
serializes them. Minor, but caused a few `?? []` guards that wouldn't otherwise be needed.

**Workaround:** `?? []` at each use site.

**Would use again?** Yes.

## MCP Python SDK (`mcp`), 2.3.0

**Goal:** serve the engine's eight tools over Streamable HTTP at `/mcp`, in the same process
as the REST API and calling the same service functions, so MCP and REST can't drift apart.

**Onboarding:** defining tools was quick. Most of the work was mounting the Streamable
HTTP app inside the existing FastAPI app, with the bearer-token check in front of it, and
getting the session lifecycle right.

**Worked well:** tool input and output schemas come straight from the Pydantic contract
models, so `tools/list` publishes exactly the schemas the REST API uses. Both protocol
versions (`2025-11-25` through `initialize`, `2026-07-28` through `server/discover`) work
without any code of ours. Tool annotations (`readOnlyHint`, `idempotentHint`) are a single
argument.

**Friction:**
- 2.x renamed the result fields to snake_case (`is_error`, `structured_content`), and
  the 1.x examples we followed raised `AttributeError`. Severity 1.
- A raised `ToolError` reaches the client prefixed with "Error executing tool <name>: ", so
  clients can't read the error code at the start of the message. Severity 1.

**Workaround:** use the snake_case names; check error codes with substring matches.

**Requested fix:** put the field rename at the top of the 2.x migration notes; document the
`ToolError` prefix, or return the raw message in a separate field.

**Would use again?** Yes. Both the Python client tests and two independent TypeScript
clients (Ancy's web client and MCP Inspector) worked against it with no changes on the
server side.

**Evidence:** `services/engine/app/mcp/server.py`, `services/engine/tests/mcp`,
`docs/MCP_COMPATIBILITY.md`; PR #11.

## MCP Inspector CLI, 2.9.0

**Goal:** an independent check of the server, written by someone else in another language:
`tools/list`, `tools/call`, `resources/read`, and refusal of a wrong token.

**Worked well:** `--cli` mode prints JSON that is easy to keep as proof
(`docs/release/inspector.json`). `--strict` found two real schema warnings: `DiffEntry.old`
and `new` in `explain_decision` accept any value. We kept them on purpose, because typing
them would change the frozen contract.

**Friction:** with a wrong bearer token in a non-interactive shell, the Inspector tried to
start interactive OAuth and failed with "Interactive OAuth requires a TTY…", so the
server's `401` never appeared. Severity 2: it made a passing security check look broken.

**Workaround:** add `--stored-auth-only`; the `401` body then shows.

**Requested fix:** don't start OAuth when the user passed an `Authorization` header, or
print the `401` before trying.

**Would use again?** Yes. It is the quickest way to show that a server works for clients
other than its own.

**Evidence:** `docs/MCP_COMPATIBILITY.md` (validation results), `docs/release/inspector.json`.

## Amazon Bedrock (Converse API through `boto3` 1.43.112)

Called live since 2026-10-21: `us.anthropic.claude-sonnet-4-6` from `us-east-2` on a new
account. The adapter was first built and tested against botocore's service model, before
any credentials existed.

**Goal:** draft a decision proposal from the user's words with one Converse call that must
answer through a single forced tool (`toolChoice`) whose input schema mirrors the proposal.
Code then checks every quote and date against the user's text before anything is shown.

**Onboarding:** from a new AWS account to the first valid draft took MFA, a budget alert,
a least-privilege IAM user, the one-time Anthropic use-case form, and a CLI profile, all
in one sitting. The adapter needed no code changes: the request shape tested against the stubbed
service model was accepted by the real service on the first call.

**Worked well:** forced tool use is reliable. 15 of 15 live drafts were valid on the first
attempt, and all 95 quotes were exact spans of the input, so grounding dropped nothing.
p50 latency was 3.8 s, with about 2.4k input and 0.5k output tokens per draft. botocore's
`Stubber` validates each request against the real Bedrock Runtime service model, so a
mistake in the `toolConfig` shape fails a unit test with no credentials and no cost. `usage` and `stopReason` in the response give token counts and a
clear "answered in text instead of the tool" signal. The adapter handles throttling, access
denied and timeouts as one safe "unavailable" error.

**Friction:** the docs don't say clearly which JSON Schema features `toolSpec.inputSchema`
accepts across models. To be safe, we inline Pydantic's `$defs`/`$ref` output into one
self-contained schema before sending it (checked by `test_tool_schema_is_self_contained`).
Severity 2. Three more from the live setup:
- A new account on the free plan is limited to one region (ours is `us-east-2`), and the
  Bedrock console just says other regions are "unavailable". The US cross-region inference
  profile still worked from there. Severity 2.
- `list-inference-profiles` showed the newest Claude profiles as `ACTIVE`, but calling them
  returned `AccessDeniedException: … not available for this account`. We found a working
  model by trying each one. Severity 2.
- The model sometimes returns a link the user clearly stated ("since my presentation is
  Friday") without quoting it. Our grounding then kept it as only "suggested", so the demo's
  change raised nothing. That is our policy's strictness meeting normal model variation,
  not a Bedrock defect; the fix is in our grounding code (see the friction log).

**Workaround:** inline `$ref`s in code; use `us-east-2` with a US inference profile; probe
models with a one-token `converse` call; in grounding, treat an assumption quoted inside a
stated reason as a stated dependency. A deterministic demo mode, labelled
`deterministic_demo`, still lets the product run without Bedrock.

**Requested fix:** one page listing which JSON Schema features `toolSpec.inputSchema`
supports per model (`$ref`, `anyOf`, `maxItems`), and an error that names an unsupported
one. In the profile listing, mark which profiles this account may actually invoke.

**Would use again?** Yes. Once a callable model was found, every live call worked, and
the stub-tested adapter needed no changes.

**Evidence:** `services/engine/app/services/bedrock.py`,
`services/engine/tests/unit/test_bedrock_adapter.py`, `docs/release/bedrock-smoke.jsonl`,
`docs/release/bedrock-journey.jsonl`; PR #5.

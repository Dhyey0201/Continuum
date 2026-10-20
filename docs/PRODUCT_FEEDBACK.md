# Product feedback

Ancy's side. Dhyey's Bedrock/AWS and Python MCP SDK feedback belongs in his own section
below, or in `docs/MCP_COMPATIBILITY.md` / `docs/DEPLOYMENT.md`, where some of it already
lives. Each entry follows the master spec §17.5 template. Honest answers, not a sales pitch.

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

## General note on AWS/Bedrock and the Python MCP SDK

Both are Dhyey's side of the stack. His feedback on `mcp` 2.3.0 (the rename of `isError`/
`structuredContent` to snake_case between SDK versions, and `ToolError`'s message prefix) is
in `docs/FRICTION_LOG.md`. Bedrock feedback is blocked on the same open item named in
`docs/RELEASE.md`: AWS credentials that actually work locally. Neither is restated here to
avoid two people describing the same tool differently in two documents.

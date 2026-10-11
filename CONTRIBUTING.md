# Contributing

## Ownership

| Area | Owner | Reviewer |
|---|---|---|
| `apps/web`, frontend tests, UX/evaluation/demo docs | Ancy | Dhyey |
| `services/engine`, DB/migrations, MCP server, Bedrock, deployment | Dhyey | Ancy |
| `packages/contracts` | Both — breaking changes need an issue and approval from both | |

Don't edit files the other person owns without coordinating first.

## Workflow

- Branch from `main`, open a PR, merge only after CI passes and the other owner has reviewed.
- Commit under your own GitHub identity. Use Conventional Commits (`feat(engine): ...`, `docs(demo): ...`).
- Credit AI coding assistance where it was used. No backdated or fabricated history.
- Before pushing engine changes: `make lint test`.
- Log real issues in `docs/WORK_LOG.md` and tool friction in `docs/FRICTION_LOG.md` with accurate dates.

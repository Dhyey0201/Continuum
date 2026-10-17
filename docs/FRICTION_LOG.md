# Friction log

`date | owner | tool_version | attempted_task | steps_to_reproduce | expected | actual | severity(1–5) | workaround | requested_fix | evidence_url`

| date | owner | tool_version | attempted_task | steps_to_reproduce | expected | actual | severity | workaround | requested_fix | evidence_url |
|---|---|---|---|---|---|---|---|---|---|---|
| 2026-10-16 | Dhyey | @modelcontextprotocol/inspector 2.9.0 (CLI) | Check that a wrong bearer token is rejected | `npx @modelcontextprotocol/inspector@2.9.0 --cli http://localhost:8000/mcp --transport http --header "Authorization: Bearer wrong" --method tools/list` in a non-interactive shell | Report the server's 401 | Tried to start interactive OAuth and failed with "Interactive OAuth requires a TTY…", hiding the 401 | 2 | Add `--stored-auth-only`; the 401 body is then shown | Don't start OAuth when the user supplied an Authorization header, or print the 401 first | docs/MCP_COMPATIBILITY.md |
| 2026-10-16 | Dhyey | MCP Python SDK 2.3.0 | Read tool results in a client test | Use `result.isError` / `result.structuredContent` as in 1.x examples | Fields available | `AttributeError`; 2.x renamed them to `is_error` / `structured_content` | 1 | Use the snake_case names | Mention the rename prominently in the 2.x migration notes | services/engine/tests/mcp |

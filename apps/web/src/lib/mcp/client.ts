/**
 * Server-only: calls the real `services/engine` MCP server over Streamable HTTP, using the
 * official MCP TypeScript SDK as an independent client — the same endpoint and tools Dhyey
 * validated with MCP Inspector (see docs/MCP_COMPATIBILITY.md), not a REST shortcut dressed up
 * as MCP. The bearer token is read from a server-side env var only (see engine-proxy.ts).
 */
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js";

export type McpTrace = {
  tool: string;
  args: Record<string, unknown>;
  status: "ok" | "error";
  startedAt: string;
  latencyMs: number;
  protocolVersion: string | null;
  output?: unknown;
  error?: string;
};

function extractErrorText(content: unknown): string {
  if (Array.isArray(content)) {
    const text = content.find(
      (item): item is { type: string; text: string } =>
        typeof item === "object" && item !== null && (item as { type?: string }).type === "text",
    );
    if (text) return text.text;
  }
  return "The tool call failed.";
}

export async function callMcpTool(
  tool: string,
  args: Record<string, unknown>,
): Promise<McpTrace> {
  const baseUrl = process.env.ENGINE_BASE_URL ?? "http://localhost:8000";
  const token = process.env.DEMO_API_TOKEN;
  const startedAt = new Date();
  const start = performance.now();

  const client = new Client({ name: "continuum-web", version: "0.1.0" });
  const transport = new StreamableHTTPClientTransport(new URL(`${baseUrl}/mcp`), {
    requestInit: { headers: token ? { Authorization: `Bearer ${token}` } : {} },
  });

  try {
    await client.connect(transport);
    const result = await client.callTool({ name: tool, arguments: args });
    const latencyMs = Math.round(performance.now() - start);
    const isError = result.isError === true;
    return {
      tool,
      args,
      status: isError ? "error" : "ok",
      startedAt: startedAt.toISOString(),
      latencyMs,
      protocolVersion: transport.protocolVersion ?? null,
      output: isError ? undefined : (result.structuredContent ?? result.content),
      error: isError ? extractErrorText(result.content) : undefined,
    };
  } catch (err) {
    return {
      tool,
      args,
      status: "error",
      startedAt: startedAt.toISOString(),
      latencyMs: Math.round(performance.now() - start),
      protocolVersion: transport.protocolVersion ?? null,
      error: err instanceof Error ? err.message : "Couldn't reach the MCP server.",
    };
  } finally {
    await client.close().catch(() => {});
  }
}

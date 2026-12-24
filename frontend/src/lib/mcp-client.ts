import { createMCPClient, type MCPClient } from "@ai-sdk/mcp";

export function getBackendMcpUrl(): string {
  const configured = process.env.BACKEND_MCP_URL?.trim();
  if (configured) {
    return configured.replace(/\/+$/, "");
  }
  const apiBase = process.env.BACKEND_API_URL?.trim() || "http://localhost:8000";
  return `${apiBase.replace(/\/+$/, "")}/mcp`;
}

export interface GenieMcpConnection {
  tools: Awaited<ReturnType<MCPClient["tools"]>>;
  close: () => Promise<void>;
}

/**
 * Opens a per-request Streamable HTTP MCP client forwarding the user's Bearer JWT
 * and server-signed X-Genie-* headers. Callers MUST invoke `close()` inside
 * `onFinish` / `finally` on every execution path.
 */
export async function openGenieMcpClient(options: {
  bearerToken: string;
  genieHeaders: Record<string, string>;
}): Promise<GenieMcpConnection> {
  const client = await createMCPClient({
    transport: {
      type: "http",
      url: getBackendMcpUrl(),
      headers: {
        Authorization: `Bearer ${options.bearerToken}`,
        ...options.genieHeaders,
      },
    },
  });

  let closed = false;
  const close = async (): Promise<void> => {
    if (closed) return;
    closed = true;
    try {
      await client.close();
    } catch {
      // Never mask primary response errors during teardown.
    }
  };

  try {
    const tools = await client.tools();
    return { tools, close };
  } catch (err) {
    await close();
    throw err;
  }
}

// POST /mcp — SAINHE MCP server (Streamable HTTP, stateless JSON-RPC; logic in edge/core.js)
import { handleMcp, assetStore } from "../edge/core.js";

export const onRequest = ({ request, env }) => handleMcp(request, assetStore(env, request));

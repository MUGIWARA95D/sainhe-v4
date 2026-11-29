// Shared by the API routes: Cloudflare's edge cache for GET responses (2 minutes, per host), so a
// burst of agent requests reads the facts files once. MCP calls are POST and are never cached here.
import { handleApi, assetStore } from "./core.js";

export async function cachedApi(ctx) {
  const { request, env } = ctx;
  const cache = request.method === "GET" && typeof caches !== "undefined" ? caches.default : null;
  if (cache) {
    const hit = await cache.match(request);
    if (hit) return hit;
  }
  const res = await handleApi(request, assetStore(env, request));
  if (cache && res.status === 200) ctx.waitUntil(cache.put(request, res.clone()));
  return res;
}

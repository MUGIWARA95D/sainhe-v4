// The test address (branch `night`) as its own Cloudflare Worker, so that its key cannot reach sainhe.com (Hugo, 24 Dec 2026).
// Same routes as functions/ (Cloudflare Pages, which still serves sainhe.com): a route added there is added here,
// tests_front/test_worker.mjs says so. Every other address is a file of output/, served without running this code.
import { cachedApi } from "./cached.js";
import { handleMcp, assetStore } from "./core.js";
import { handleMe } from "./accounts.js";

export async function route(request, env, ctx) {
  const path = new URL(request.url).pathname;
  if (/^\/api\/me(\/|$)/.test(path)) return handleMe(request, env);
  if (/^\/api(\/|$)/.test(path)) return cachedApi({ request, env, waitUntil: (p) => ctx.waitUntil(p) });
  if (/^\/mcp\/?$/.test(path)) return handleMcp(request, assetStore(env, request));
  return env.ASSETS.fetch(request);
}

export default {
  async fetch(request, env, ctx) {
    const r = await route(request, env, ctx), h = new Headers(r.headers);
    h.set("X-Robots-Tag", "noindex");                       // a test address never goes to search engines (Pages did it by itself)
    return new Response(r.body, { status: r.status, statusText: r.statusText, headers: h });
  },
};

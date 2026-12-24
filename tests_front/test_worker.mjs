/* The test address as a Worker (edge/worker.js) sends each address where Cloudflare Pages does (functions/), keeps out of search engines,
 * and its settings name nothing of sainhe.com.   node tests_front/test_worker.mjs */
import { readFileSync, readdirSync } from "node:fs";
import worker from "../edge/worker.js";
let bad = 0; const ok = (c, name, more = "") => { bad += !c; console.log((c ? "ok   " : "FAIL ") + name + (c ? "" : " " + JSON.stringify(more))); };

const asked = [], env = { ASSETS: { fetch: async (r) => { asked.push(new URL(r.url).pathname); return new Response("{}", { status: 404 }); } } }, ctx = { waitUntil() {} };
const go = async (path, init) => { asked.length = 0; const r = await worker.fetch(new Request("https://night.test" + path, init), env, ctx); return { r, body: await r.text(), files: [...asked] }; };

{ const m = await go("/api/me"); ok(m.r.status === 503 && !m.files.length, "/api/me is the account, closed without its database", m); }
{ const m = await go("/api/me/export"); ok(m.r.status === 503 && !m.files.length, "/api/me/… too", m); }
{ const m = await go("/api/companies"); ok(m.files.every((f) => f.startsWith("/data/facts/")) && m.files.length, "/api/… reads the facts", m.files); }
{ const m = await go("/api/mexico"); ok(!/Accounts/.test(m.body), "/api/me is not a prefix of other names", m.body); }
{ const m = await go("/mcp", { method: "OPTIONS" }); ok(m.r.status === 204 && !m.files.length, "/mcp answers", m.r.status); }
for (const p of ["/apix", "/mcpx", "/mcp/x", "/learn"]) { const m = await go(p); ok(m.files.length === 1 && m.files[0] === p, p + " is a file of the site", m.files); }
for (const p of ["/api", "/mcp", "/learn"]) ok((await go(p)).r.headers.get("x-robots-tag") === "noindex", p + " stays out of search engines");

const routes = (d) => readdirSync(new URL(d, import.meta.url), { withFileTypes: true }).flatMap((e) => e.isDirectory() ? routes(d + e.name + "/") : [d.replace("../functions/", "") + e.name]).sort();
ok(JSON.stringify(routes("../functions/")) === JSON.stringify(["api/[[route]].js", "api/index.js", "api/me/[[path]].js", "mcp.js"]), "no route in functions/ that edge/worker.js does not know: add it to both", routes("../functions/"));
const conf = JSON.parse(readFileSync(new URL("../wrangler.night.jsonc", import.meta.url), "utf8").replace(/^\s*\/\/.*$|,?\s+\/\/ .*$/gm, (x) => (x.trimStart().startsWith(",") ? "," : "")));
ok(conf.name === "night" && !("routes" in conf) && !("route" in conf) && !/sainhe\.com/.test(JSON.stringify(conf)), "the settings publish the Worker night and no address of sainhe.com", conf);
process.exit(bad ? 1 : 0);

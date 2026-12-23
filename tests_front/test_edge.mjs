// tests_front/test_edge.mjs — the API and MCP server (edge/core.js) against the facts registry of a build.
//
//   node tests_front/test_edge.mjs [output_dir]        (default: ./output, after `python render_html.py`)
//
// 1. MCP protocol: initialize / version negotiation, tools/list, notifications, batch, errors, GET → 405.
// 2. REST contract: index, OpenAPI, 404 with suggestions, envelope (data, as_of, stale, disclaimer).
// 3. Twenty questions an agent would ask, each answer checked against the SOURCE files the pages draw
//    (valuation_map.json, the company reports, macro.json, portfolio.json, sectors.json) — not against the
//    registry itself, so a registry bug cannot hide behind its own output.
import { readFileSync, existsSync } from "node:fs";
import { join, resolve } from "node:path";
import { makeStore, clearMemo, handleMcp, handleApi, TOOLS, PROTOCOL_VERSIONS } from "../edge/core.js";

const OUT = resolve(process.argv[2] || "output");
if (!existsSync(join(OUT, "data/facts/manifest.json"))) {
  console.error(`No facts registry in ${OUT}/data/facts — run render_html.py first.`);
  process.exit(1);
}
const read = (p) => JSON.parse(readFileSync(join(OUT, p), "utf8"));
const store = makeStore(async (p) => (!existsSync(join(OUT, p)) ? null : p.endsWith(".md") ? readFileSync(join(OUT, p), "utf8") : read(p)), 0);
const manifest = read("data/facts/manifest.json");
const NOW = Date.parse(manifest.generated);

let pass = 0, fail = 0;
const ok = (cond, name, detail = "") => {
  if (cond) pass++; else { fail++; console.log(`✗ ${name} ${detail}`); }
};
const close = (a, b, tol = 1e-6) => typeof a === "number" && typeof b === "number" && Math.abs(a - b) <= tol * Math.max(1, Math.abs(b));
// a value missing at the source must be missing (null, "N/D") in the answer — never a number
const same = (f, b, tol) => (b === null || b === undefined) ? (f.value === null && f.display === "N/D") : close(f.value, b, tol);

let rpcId = 0;
async function rpc(method, params, { raw = false } = {}) {
  const body = raw ? params : { jsonrpc: "2.0", id: ++rpcId, method, ...(params ? { params } : {}) };
  const r = await handleMcp(new Request("https://sainhe.com/mcp", { method: "POST", body: JSON.stringify(body),
    headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream" } }), store, NOW);
  return { status: r.status, body: r.status === 202 ? null : await r.json() };
}
async function tool(name, args = {}) {
  const { body } = await rpc("tools/call", { name, arguments: args });
  return body.result;
}
async function api(path) {
  const r = await handleApi(new Request("https://sainhe.com" + path), store, NOW);
  return { status: r.status, body: await r.json() };
}

// ───────── 1. MCP protocol ─────────
{
  const { body } = await rpc("initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "test", version: "0" } });
  ok(body.result.protocolVersion === "2025-06-18", "initialize echoes a supported version");
  ok(body.result.capabilities.tools && body.result.serverInfo.name === "sainhe", "initialize: tools capability, serverInfo");
  ok(/as_of/.test(body.result.instructions), "initialize: instructions mention as_of");
  const v = await rpc("initialize", { protocolVersion: "1999-01-01", capabilities: {} });
  ok(v.body.result.protocolVersion === PROTOCOL_VERSIONS[0], "initialize: unknown version → latest supported");
  const n = await rpc(null, { jsonrpc: "2.0", method: "notifications/initialized" }, { raw: true });
  ok(n.status === 202, "notification → 202 Accepted, no body");
  const t = await rpc("tools/list");
  ok(t.body.result.tools.length === TOOLS.length && TOOLS.length === 10, "tools/list returns the 10 tools");
  ok(t.body.result.tools.every((x) => x.annotations.readOnlyHint && x.inputSchema.type === "object"), "every tool is read-only with a schema");
  ok((await rpc("ping")).body.result !== undefined, "ping");
  ok((await rpc("nope/nope")).body.error.code === -32601, "unknown method → -32601");
  ok((await rpc("tools/call", { name: "drop_tables" })).body.error.code === -32602, "unknown tool → -32602");
  const pe = await handleMcp(new Request("https://sainhe.com/mcp", { method: "POST", body: "{not json" }), store, NOW);
  ok(pe.status === 400 && (await pe.json()).error.code === -32700, "malformed JSON → -32700");
  const g = await handleMcp(new Request("https://sainhe.com/mcp", { headers: { Accept: "text/event-stream" } }), store, NOW);
  ok(g.status === 405, "GET /mcp asking for a stream → 405 (stateless, no SSE, as the MCP spec requires)");
  const gp = await handleMcp(new Request("https://sainhe.com/mcp", { headers: { Accept: "text/html,*/*" } }), store, NOW);
  const gpt = await gp.text();
  ok(gp.status === 200 && /text\/html/.test(gp.headers.get("Content-Type")) && gpt.includes('rel="canonical" href="https://sainhe.com/mcp"')
     && (gpt.match(/<li><code>/g) || []).length === 10, "GET /mcp from a browser or crawler → 200 page with the 10 tools (no 4xx for search engines)");
  const gb = await handleMcp(new Request("https://sainhe.com/mcp"), store, NOW);
  ok(gb.status === 200, "GET /mcp without Accept (crawler default) → 200");
  const o = await handleMcp(new Request("https://sainhe.com/mcp", { method: "OPTIONS" }), store, NOW);
  ok(o.status === 204 && o.headers.get("Access-Control-Allow-Origin") === "*", "CORS preflight");
  const b = await rpc(null, [{ jsonrpc: "2.0", id: 1, method: "ping" }, { jsonrpc: "2.0", method: "notifications/x" },
    { jsonrpc: "2.0", id: 2, method: "tools/list" }], { raw: true });
  ok(Array.isArray(b.body) && b.body.length === 2, "batch: answers requests, skips notifications");
}

// ───────── 2. REST contract ─────────
{
  const i = await api("/api");
  ok(i.status === 200 && i.body.endpoints.length >= 10 && i.body.disclaimer, "GET /api index");
  const oa = await api("/api/openapi.json");
  ok(oa.body.openapi === "3.1.0" && Object.keys(oa.body.paths).length >= 10, "OpenAPI 3.1 with every path");
  const nf = await api("/api/companies/ZZZZ");
  ok(nf.status === 404 && Array.isArray(nf.body.companies), "unknown company → 404 with the list");
  const x = await api("/api/nothing");
  ok(x.status === 404, "unknown route → 404");
  const post = await handleApi(new Request("https://sainhe.com/api/companies", { method: "POST" }), store, NOW);
  ok(post.status === 405, "POST on the API → 405 (read-only)");
  const c = await api("/api/companies/aapl");
  ok(c.status === 200 && ["data", "as_of", "stale", "disclaimer", "generated"].every((k) => k in c.body), "envelope keys");
  ok(c.body.data.facts.every((f) => f.as_of !== undefined && f.source && f.display), "every fact carries as_of, source, display");
  ok(!JSON.stringify(c.body).includes("sparkline"), "no raw price series served");
}

// ───────── 3. Twenty questions, answers checked against the source files ─────────
const vmap = read("data/stock/valuation_map.json");
const row = (t) => vmap.rows.find((r) => r.ticker === t);
const report = (t) => read(`data/stock/${t}_report.json`);
const macro = read("data/macro.json").data;
const port = read("data/portfolio.json").data.tickers;
const sectors = read("data/sectors.json").data.secteurs;
const fact = (res, key) => res.structuredContent.data.facts.find((f) => f.id.endsWith("." + key));
const anyT = (pred, fallback) => (vmap.rows.find(pred) || {}).ticker || fallback;

const Q = [];
const q = (name, fn) => Q.push([name, fn]);

q("Q1 What growth does ASML's price imply?", async () => {
  const r = await tool("get_company", { ticker: "ASML" });
  const f = fact(r, "valuation.implied_growth");
  return close(f.value, row("ASML").implied_growth) && f.unit === "fraction" && /%$/.test(f.display);
});
q("Q2 What is Apple's WACC?", async () => close(fact(await tool("get_company", { ticker: "AAPL" }), "valuation.wacc").value, row("AAPL").wacc));
q("Q3 US 10-year yield on the Dashboard?", async () => {
  const r = await tool("get_indicator", { id: "us_10y" });
  return same(r.structuredContent.data.fact, macro.us_10y.value) && r.structuredContent.data.fact.unit === "percent";
});
q("Q4 Which US 10-year does Stock Analysis use, and is it labelled as such?", async () => {
  const usd = vmap.rows.find((x) => x.rf_currency === "USD" && !x.rf_proxy);
  const r = await tool("get_indicator", { id: "rate.USD.10y.at_valuation" });
  const f = r.structuredContent.data.fact;
  return close(f.value, usd.rf * 100, 1e-4) && f.as_of === vmap.as_of && r.structuredContent.data.related_rates.some((x) => x.id === "rate.USD.10y.latest");
});
q("Q5 ASML price: two listings, two facts, each with its currency", async () => {
  const r = await tool("get_company", { ticker: "ASML" });
  const pv = fact(r, "price.valuation"), pw = fact(r, "price.watchlist");
  const w = port.find((x) => x.ticker === "ASML");
  return close(pv.value, (row("ASML").price ?? row("ASML").prix)) && pv.currency === row("ASML").currency
    && (!w || !w.close || (close(pw.value, w.close) && pw.currency === w.native_devise && /Different security/.test(pw.note || "")));
});
q("Q6 TSMC is valued in TWD on its home listing", async () => {
  const f = fact(await tool("get_company", { ticker: "TSMC" }), "price.valuation");
  return f.currency === row("TSM").currency && f.listing === report("TSM").meta.quote_ticker;
});
q("Q7 VIX level", async () => same((await tool("get_indicator", { id: "vix" })).structuredContent.data.fact, macro.vix.value));
q("Q8 US high-yield spread, in basis points", async () => {
  const f = (await tool("get_indicator", { id: "macro.hy_oas_us" })).structuredContent.data.fact;
  return same(f, macro.hy_oas_us.value) && f.unit === "bps" && (f.value === null || /bp$/.test(f.display));
});
q("Q9 What is a reverse DCF? (alias lookup)", async () => (await tool("explain_term", { term: "reverse dcf" })).structuredContent.data.term.term === "implied_growth");
q("Q10 Is the Dashboard 'erp' the equity risk premium?", async () => {
  const t = (await tool("explain_term", { term: "fed model" })).structuredContent.data.term;
  return t.term === "earnings_yield_gap" && /not the implied ERP/.test(t.definition);
});
q("Q11 Europe tech ETF and its 1-month return", async () => {
  const s = sectors.find((x) => x.regions && x.regions.EU);
  if (!s) return true; // no sector data in this build
  const r = (await tool("list_sectors", { region: "Europe", sector: s.nom })).structuredContent.data.sectors[0].regions.EU;
  return r.etf === s.regions.EU.ticker && close(r.returns.ret_1m, s.regions.EU.ret_1m);
});
q("Q12 Compare Apple and Microsoft", async () => {
  const d = (await tool("compare_companies", { tickers: ["AAPL", "MSFT"] })).structuredContent.data;
  return d.rows.length === 2 && close(d.rows[1]["valuation.wacc"].value, row("MSFT").wacc) && d.rows[0]["price.valuation"].currency === row("AAPL").currency;
});
q("Q13 Unknown company → error with the covered list, not an invention", async () => {
  const r = await tool("get_company", { ticker: "Pets.com" });
  return r.isError && r.structuredContent.companies.length === vmap.rows.length;
});
q("Q14 Gold ETF → out of scope, with the reason", async () => {
  const k = Object.keys(vmap.out_of_scope || {})[0];
  if (!k) return true;
  const r = await tool("get_company", { ticker: k });
  return r.isError && r.structuredContent.error.includes(vmap.out_of_scope[k]);
});
q("Q15 Company by name (Nestlé)", async () => (await tool("get_company", { ticker: "Nestlé" })).structuredContent.data.ticker === "NESN.SW");
q("Q16 Freshness: fresh one hour after the data, stale ten days later", async () => {
  // tests the mechanism on the build's own as_of, so late source data never fails the deploy
  const d = manifest.datasets.market.as_of, t0 = Date.parse(d.length === 10 ? d + "T23:59:59Z" : d);   // a plain date counts to the end of the day, as in edge/core.js
  const at = async (t) => (await (await handleMcp(new Request("https://sainhe.com/mcp", { method: "POST", body: JSON.stringify({
    jsonrpc: "2.0", id: 99, method: "tools/call", params: { name: "get_data_freshness", arguments: {} } }) }), store, t)).json()).result.structuredContent;
  const a = await at(t0 + 3600e3), b = await at(t0 + 10 * 86400e3);
  return a.data.datasets.market.stale === false && a.data.datasets.market.age_hours === 1 && b.stale === true && b.data.datasets.market.stale === true;
});
q("Q17 A figure missing in the source stays N/D (never 0)", async () => {
  const t = anyT((r) => r.implied_growth === "N/D" || r.implied_growth === null);
  if (!t) return true;
  const f = fact(await tool("get_company", { ticker: t }), "valuation.implied_growth");
  return f.value === null && f.display === "N/D";
});
q("Q18 Sustainable growth not meaningful → n/m, with the reason", async () => {
  const t = anyT((r) => r.sgr_status === "n/m");
  if (!t) return true;
  const f = fact(await tool("get_company", { ticker: t }), "valuation.sgr");
  return f.value === null && /^n\/m/.test(f.display) && /n\/m:/.test(f.note);
});
q("Q19 ASML revenue with its XBRL tag and filing", async () => {
  const sm = report("ASML").drill_down.source_map_per_tag.revenue;
  const r = await tool("get_company", { ticker: "ASML", sections: ["all"], fields: ["financials.revenue"] });
  const f = r.structuredContent.data.financials[0];
  return close(f.value, sm.value) && f.xbrl_tag === sm.xbrl_tag && f.accession === sm.accession && f.source_url === sm.edgar_filing_url;
});
q("Q20 Watchlist momentum label comes with its definition", async () => {
  const d = (await tool("get_watchlist", {})).structuredContent.data;
  const src = port.find((x) => x.signal && x.signal !== "N/A");
  const mine = src && d.rows.find((x) => x.ticker === src.ticker);
  return /not a recommendation/.test(d.momentum_label_definition) && (!src || mine.momentum_label === src.signal[0] + src.signal.slice(1).toLowerCase());
});

for (const [name, fn] of Q) {
  let r = false;
  try { r = await fn(); } catch (e) { console.log(`  (${name}: ${e.message})`); }
  ok(r, name);
}

// Each response repeats the disclaimer and an as_of
{
  const r = await tool("list_companies", {});
  ok(r.structuredContent.disclaimer && r.structuredContent.as_of, "responses carry as_of and the disclaimer");
}
clearMemo();
console.log(`edge (API + MCP): ${pass} passed, ${fail} failed — ${Q.length} questions`);
process.exit(fail ? 1 : 0);

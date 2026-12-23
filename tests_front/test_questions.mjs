// tests_front/test_questions.mjs — questions as people write them, asked to the MCP server (23 Dec 2026).
//   node tests_front/test_questions.mjs [output_dir | https://address]
// Found that day on sainhe.com: 16 of 43 failed and 5 answered something else (« RSI » → the yield curve).
import { readFileSync, existsSync } from "node:fs";
import { join, resolve } from "node:path";
const where = process.argv[2] || "output"; let send;
if (/^https?:/.test(where)) send = async (body) => (await fetch(where.replace(/\/$/, "") + "/mcp", { method: "POST", body: JSON.stringify(body),
  headers: { "content-type": "application/json", accept: "application/json, text/event-stream", "user-agent": "Mozilla/5.0" } })).json();
else {
  const { makeStore, handleMcp } = await import("../edge/core.js"), out = resolve(where);
  const store = makeStore(async (p) => !existsSync(join(out, p)) ? null : p.endsWith(".md") ? readFileSync(join(out, p), "utf8") : JSON.parse(readFileSync(join(out, p), "utf8")), 0);
  send = async (body) => (await handleMcp(new Request("https://sainhe.com/mcp", { method: "POST", body: JSON.stringify(body) }), store)).json();
}
let id = 0, bad = 0, n = 0;
const ask = async (name, args) => (await send({ jsonrpc: "2.0", id: ++id, method: "tools/call", params: { name, arguments: args } })).result ?? { isError: true, content: [], structuredContent: {} };   // a tool this site does not have = a wrong answer, not a crash
const ok = (c, what, got) => { n++; if (!c) { bad++; console.log("✗", what, "→", JSON.stringify(got)?.slice(0, 220)); } };
const each = (list, f) => Promise.all(list.map(f));

await each([["Coca-Cola", "KO"], ["coca cola", "KO"], ["Ferrari", "RACE"], ["nestle", "NESN.SW"], ["Nestlé", "NESN.SW"], ["microsoft", "MSFT"], ["Aramco", "2222.SR"], ["hermes", "RMS.PA"],
  ["asml", "ASML"], ["ko", "KO"], ["Rheinmetall", "RHM.DE"], ["NESN", "NESN.SW"], ["tsmc", "TSM"]],
  async ([q, t]) => { const r = await ask("get_company", { ticker: q }); ok(r.structuredContent.data?.ticker === t, `company ${q}`, r.structuredContent); });
await each([["VIX", "macro.vix"], ["S&P 500", "index.^GSPC"], ["sp500", "index.^GSPC"], ["EUR/USD", "fx.EUR"], ["USDJPY", "fx.JPY"], ["usd chf", "fx.CHF"], ["EUR", "fx.EUR"],
  ["US 10 year yield", "macro.us_10y"], ["10-year Treasury yield", "macro.us_10y"], ["what is the US 10y today", "macro.us_10y"], ["CAPE", "macro.cape_us"], ["M2", "macro.us_m2_yoy"],
  ["Fed balance sheet", "macro.fed_balance_sheet"], ["Nikkei", "index.^N225"], ["DAX", "index.^GDAXI"], ["CAC 40", "index.^FCHI"], ["yield curve", "macro.yield_curve_10y_3m"], ["inflation", "macro.us_breakeven_10y"],
  ["dollar index", "macro.dxy"], ["credit spread", "macro.hy_oas_us"], ["rate.USD.10y.latest", "rate.USD.10y.latest"], ["^GSPC", "index.^GSPC"], ["swiss market index", "index.^SSMI"], ["German Bund", "macro.bund_10y"]],
  async ([q, t]) => { const r = await ask("get_indicator", { id: q }); ok(r.structuredContent.data?.fact?.id === t, `indicator ${q}`, r.structuredContent); });
await each([["Bitcoin", "BTC-USD"], ["gazprom", "GAZP"], ["btc", "BTC-USD"], ["SpaceX", "SPCX"], ["anthropic", "ANT"], ["NVDA", "NVDA"]],
  async ([q, t]) => { const r = await ask("get_watchlist", { ticker: q }); ok(r.structuredContent.data?.rows?.[0]?.ticker === t && r.structuredContent.data.rows.length === 1, `watchlist ${q}`, r.structuredContent); });
await each([["Sharpe ratio", "sharpe_ratio"], ["Sortino", "sortino_ratio"], ["beta", "beta"], ["volatility", "volatility"], ["golden cross", "golden_cross"], ["MFI", "mfi"], ["OBV", "obv"], ["drawdown", "max_drawdown"],
  ["correlation", "correlation"], ["reverse DCF", "implied_growth"], ["EPV", "epv"], ["yield curve", "yield_curve"], ["inflation", "inflation"], ["market cap", "market_cap"], ["free cash flow", "fcf_adj"], ["ETF", "etf"],
  ["risk-free rate", "risk_free_rate"], ["breadth", "breadth"], ["alpha", "alpha"], ["what is the WACC", "wacc"]],
  async ([q, t]) => { const r = await ask("explain_term", { term: q }); ok(r.structuredContent.data?.term?.term === t, `term ${q}`, r.structuredContent.data?.term?.term ?? r.structuredContent); });
// what SAINHE does not publish is said, with a way on, never replaced by a neighbour
await each([["explain_term", { term: "RSI" }], ["get_indicator", { id: "gold" }], ["get_indicator", { id: "oil" }], ["get_watchlist", { ticker: "Netflix" }], ["get_company", { ticker: "Netflix" }], ["search_pages", { query: "zzqx" }]],
  async ([tool, a]) => { const r = await ask(tool, a); ok(r.isError && Object.keys(r.structuredContent).length > 1, `${tool} ${Object.values(a)}: absent, said so`, r.structuredContent); });
await each([["fees", "learn"], ["golden rules", "learn"], ["Allocation Lab", "stock-analysis"]],
  async ([q, page]) => { const r = await ask("search_pages", { query: q }); ok(r.structuredContent.data?.sections?.some((s) => s.page === page && s.text.length > 80), `pages: ${q}`, r.structuredContent); });
{ const r = await ask("get_news", {}); ok(Object.values(r.structuredContent.data?.regions || {}).flat().every((x) => x.headline && /^https:/.test(x.link)) && Object.keys(r.structuredContent.data?.regions || {}).length > 0, "news", r.structuredContent); }
{ const r = await ask("get_news", { region: "Europe" }); ok(Object.keys(r.structuredContent.data?.regions || {}).join() === "EU", "news Europe", r.structuredContent); }
{ const r = (await send({ jsonrpc: "2.0", id: ++id, method: "resources/list" })).result.resources; ok(r.length === 4, "4 pages listed", r);
  const t = (await send({ jsonrpc: "2.0", id: ++id, method: "resources/read", params: { uri: r[2].uri } })).result; ok(t?.contents?.[0]?.text?.length > 20000, "a page can be read whole", t); }
{ const r = await send(Array.from({ length: 50 }, () => ({ jsonrpc: "2.0", id: 1, method: "ping" }))); ok(r.error, "50 messages in one request are refused", r); }
{ const t = (await send({ jsonrpc: "2.0", id: ++id, method: "tools/list" })).result.tools; ok(!/additionalProperties|\$ref|oneOf|anyOf/.test(JSON.stringify(t)), "schemas use only what every client reads", ""); }
console.log(`questions: ${n - bad}/${n}`); process.exit(bad ? 1 : 0);

/*
 * edge/core.js — SAINHE read-only API and MCP server, shared by functions/api and functions/mcp
 * (Cloudflare Pages Functions, deployed with the site by `wrangler pages deploy output`).
 *
 * Rules (plan of 29 Nov 2026):
 *  - reads ONLY the facts registry (/data/facts/*.json, written by facts.py at the same build,
 *    so the API and the pages can never be from two different versions);
 *  - computes nothing: it selects facts, and adds `stale` by comparing each dataset's as_of with
 *    its stale_after_hours from the manifest;
 *  - every response carries as_of, stale and the disclaimer; daily price series are not served.
 */

export const SERVER = { name: "sainhe", title: "SAINHE — investment-analysis facts", version: "1.0.0" };
export const PROTOCOL_VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"];
const SITE = "https://sainhe.com";
const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Accept, Authorization, Mcp-Session-Id, MCP-Protocol-Version, Last-Event-ID",
  "Access-Control-Expose-Headers": "Mcp-Session-Id, MCP-Protocol-Version",
};
const DEFAULT_COMPARE = ["price.valuation", "valuation.implied_growth", "valuation.sgr", "valuation.roic_latest",
  "valuation.roic_years_above_wacc", "valuation.wacc", "valuation.epv_vs_price", "consensus.target_median"];

// ───────────────────────────── data access ─────────────────────────────
const MEMO = new Map(); // per isolate, 60 s: a new deployment starts new isolates anyway
export function assetStore(env, request) {
  return makeStore(async (path) => {
    const r = await env.ASSETS.fetch(new Request(new URL(path, request.url)));
    if (!r.ok) return null;
    return r.json();
  });
}
export function makeStore(fetchJSON, ttlMs = 60000) {
  return {
    async get(path) {
      const hit = MEMO.get(path);
      if (hit && Date.now() - hit.t < ttlMs) return hit.v;
      let v = null;
      try { v = await fetchJSON(path); } catch (_) { v = null; }
      if (v !== null) MEMO.set(path, { t: Date.now(), v });
      return v;
    },
  };
}
export function clearMemo() { MEMO.clear(); }

class UserError extends Error {
  constructor(message, extra = {}) { super(message); this.extra = extra; }
}

// ───────────────────────────── freshness ─────────────────────────────
function parseTime(s) {
  if (!s) return null;
  const t = Date.parse(/^\d{4}-\d{2}-\d{2}$/.test(s) ? s + "T23:59:59Z" : s);
  return Number.isFinite(t) ? t : null;
}
function ageHours(asOf, now) {
  const t = parseTime(asOf);
  return t === null ? null : Math.round(((now - t) / 3.6e6) * 10) / 10;
}
async function manifest(store) {
  const m = await store.get("/data/facts/manifest.json");
  if (!m) throw new UserError("The facts registry is not available on this deployment.");
  return m;
}
function datasetStale(m, name, now) {
  const d = (m.datasets || {})[name];
  if (!d) return { as_of: null, stale: true, age_hours: null };
  const age = ageHours(d.as_of, now);
  return { as_of: d.as_of, age_hours: age, stale_after_hours: d.stale_after_hours, stale: age === null || age > d.stale_after_hours };
}
function envelope(m, data, { dataset, as_of, stale, now, extra = {} }) {
  const fr = dataset ? datasetStale(m, dataset, now) : { as_of, stale: !!stale };
  return {
    data,
    as_of: as_of || fr.as_of,
    stale: stale === undefined ? fr.stale : !!stale,
    ...extra,
    source: "SAINHE facts registry, " + SITE + "/data/facts/manifest.json",
    generated: m.generated,
    disclaimer: m.disclaimer,
  };
}

// ───────────────────────────── resolution helpers ─────────────────────────────
const norm = (s) => String(s || "").trim().toLowerCase();
async function resolveTicker(store, q) {
  const list = (await store.get("/data/facts/companies.json")) || { companies: [], out_of_scope: {} };
  const n = norm(q);
  if (!n) throw new UserError("ticker is required", { companies: list.companies.map((c) => c.ticker) });
  let hit = list.companies.find((c) => norm(c.ticker) === n)
    || list.companies.find((c) => norm(c.price_listing) === n)
    || list.companies.find((c) => norm(c.ticker).split(".")[0] === n);
  if (!hit) {
    const byName = list.companies.filter((c) => norm(c.name).includes(n));
    if (byName.length === 1) hit = byName[0];
    else if (byName.length > 1) throw new UserError(`"${q}" matches several companies`, { candidates: byName.map((c) => `${c.ticker} (${c.name})`) });
  }
  if (!hit) {
    const oos = Object.entries(list.out_of_scope || {}).find(([k]) => norm(k) === n);
    if (oos) throw new UserError(`${oos[0]} is outside the valuation scope: ${oos[1]}`);
    throw new UserError(`Unknown company "${q}". SAINHE covers ${list.companies.length} companies.`,
      { companies: list.companies.map((c) => `${c.ticker} (${c.name})`) });
  }
  return hit;
}
function pickFacts(facts, fields) {
  if (!fields || !fields.length) return facts;
  const want = fields.map(norm);
  return facts.filter((f) => want.some((w) => norm(f.id).endsWith("." + w) || norm(f.id) === w));
}

// ───────────────────────────── operations (shared by REST and MCP) ─────────────────────────────
export const ops = {
  async freshness(store, _args, now = Date.now()) {
    const m = await manifest(store);
    const datasets = {};
    for (const k of Object.keys(m.datasets || {})) datasets[k] = datasetStale(m, k, now);
    return envelope(m, { datasets, n_facts: m.n_facts, consistency: m.consistency }, {
      as_of: m.generated, stale: Object.values(datasets).some((d) => d.stale), now,
    });
  },

  async list_companies(store, args = {}, now = Date.now()) {
    const m = await manifest(store);
    const c = (await store.get("/data/facts/companies.json")) || { companies: [] };
    let rows = c.companies;
    if (args.sector) rows = rows.filter((r) => norm(r.sector).includes(norm(args.sector)));
    return envelope(m, { companies: rows, out_of_scope: c.out_of_scope,
      note: "Prices and per-share values are in each company's own accounts currency; returns are written out as percentages." },
      { dataset: "valuation", now });
  },

  async get_company(store, args = {}, now = Date.now()) {
    const m = await manifest(store);
    const hit = await resolveTicker(store, args.ticker);
    const c = await store.get(hit.url);
    if (!c) throw new UserError(`No fact file for ${hit.ticker}`);
    const sections = (args.sections || ["summary"]).map(norm);
    const all = sections.includes("all");
    const data = {
      ticker: c.ticker, name: c.name, sector: c.sector, currency: c.currency, accounts: c.accounts, as_of: c.as_of,
      facts: pickFacts(c.facts, args.fields),
      flags: c.flags,
      links: { page: c.page, markdown: c.markdown, audit_trail: c.audit_trail, filings_index: c.filings_index },
    };
    if (all || sections.includes("financials")) data.financials = pickFacts(c.financials, args.fields);
    const fr = datasetStale(m, "valuation", now);
    const staleFin = !!(c.facts.find((f) => f.id.endsWith(".stale_financials")) || {}).value;
    return envelope(m, data, { as_of: c.as_of.valuation, stale: fr.stale || staleFin, now,
      extra: { stale_reason: fr.stale ? "valuation older than " + fr.stale_after_hours + " h" : staleFin ? "accounts older than 15 months" : null } });
  },

  async compare_companies(store, args = {}, now = Date.now()) {
    const m = await manifest(store);
    const tickers = (args.tickers || []).slice(0, 10);
    if (tickers.length < 2) throw new UserError("Give 2 to 10 tickers.");
    const metrics = args.metrics && args.metrics.length ? args.metrics : DEFAULT_COMPARE;
    const rows = [];
    for (const t of tickers) {
      const hit = await resolveTicker(store, t);
      const c = await store.get(hit.url);
      const row = { ticker: c.ticker, name: c.name, currency: c.currency };
      for (const k of metrics) {
        const f = c.facts.find((x) => x.id === `company.${c.ticker}.${k}`);
        row[k] = f ? { value: f.value, display: f.display, unit: f.unit, currency: f.currency, as_of: f.as_of } : null;
      }
      rows.push(row);
    }
    const ccys = [...new Set(rows.map((r) => r.currency))];
    return envelope(m, { metrics, rows, note: ccys.length > 1
      ? `Amounts are in each company's own currency (${ccys.join(", ")}): compare percentages directly, convert amounts first.`
      : "All amounts in " + ccys[0] + "." }, { dataset: "valuation", now });
  },

  async get_indicator(store, args = {}, now = Date.now()) {
    const m = await manifest(store);
    const mk = await store.get("/data/facts/market.json");
    const all = [...mk.indicators, ...mk.rates, ...mk.fx, ...mk.indices];
    const q = norm(args.id);
    if (!q) {
      return envelope(m, { ids: { indicators: m.indicators, rates: m.rates, fx: m.fx, indices: m.indices },
        hint: "Pass one id, e.g. macro.vix, rate.USD.10y.latest, fx.EUR, index.^GSPC (short forms like vix, us_10y, EUR, ^GSPC work too)." },
        { dataset: "market", now });
    }
    const f = all.find((x) => norm(x.id) === q)
      || all.find((x) => ["macro.", "fx.", "index.", "rate."].some((p) => norm(x.id) === p + q))
      || (q.includes("10y") ? all.find((x) => norm(x.id) === `rate.${q.replace(/[^a-z]/g, "").replace("y", "")}.10y.latest`) : null);
    if (!f) {
      const near = all.filter((x) => norm(x.id).includes(q) || norm(x.label).includes(q)).map((x) => x.id).slice(0, 15);
      throw new UserError(`Unknown indicator "${args.id}"`, near.length ? { did_you_mean: near } : { ids: m.indicators });
    }
    const related = f.id.startsWith("rate.") || ["macro.us_10y", "macro.bund_10y"].includes(f.id)
      ? mk.rates.filter((x) => x.id !== f.id).map((x) => ({ id: x.id, display: x.display, as_of: x.as_of })) : undefined;
    return envelope(m, { fact: f, ...(related ? { related_rates: related,
      note: "latest = Dashboard; at_valuation = the rate used in Stock Analysis on its valuation date. Different dates, both true." } : {}) },
    { dataset: "market", as_of: f.as_of, now });
  },

  async list_sectors(store, args = {}, now = Date.now()) {
    const m = await manifest(store);
    const s = await store.get("/data/facts/sectors.json");
    const region = args.region ? String(args.region).toUpperCase().replace("WORLD", "MONDE").replace("EUROPE", "EU").replace("ASIA", "ASIE") : null;
    let sectors = s.sectors;
    if (args.sector) sectors = sectors.filter((x) => norm(x.sector).includes(norm(args.sector)));
    if (region) sectors = sectors.map((x) => ({ sector: x.sector, regions: { [region]: (x.regions || {})[region] ?? null } }));
    return envelope(m, { regions: { MONDE: "world", USA: "United States", EU: "Europe", ASIE: "Asia" }, returns_unit: s.returns_unit,
      sectors, breadth: s.breadth, regime: s.regime, source: s.source }, { dataset: "sectors", now });
  },

  async get_watchlist(store, args = {}, now = Date.now()) {
    const m = await manifest(store);
    const w = await store.get("/data/facts/watchlist.json");
    let rows = w.rows;
    if (args.ticker) rows = rows.filter((r) => norm(r.ticker) === norm(args.ticker));
    return envelope(m, { rows, returns_unit: w.returns_unit, momentum_label_definition: w.momentum_label_definition, note: w.note },
      { dataset: "watchlist", now });
  },

  async explain_term(store, args = {}, now = Date.now()) {
    const m = await manifest(store);
    const g = await store.get("/data/facts/glossary.json");
    const q = norm(args.term);
    if (!q) return envelope(m, { terms: g.terms.map((t) => ({ term: t.term, name: t.name })) }, { as_of: m.generated, stale: false, now });
    const score = (t) => (norm(t.term) === q || norm(t.name) === q ? 3
      : (t.aliases || []).some((a) => norm(a) === q) ? 2
        : norm(t.name).includes(q) || (t.aliases || []).some((a) => norm(a).includes(q) || q.includes(norm(a))) ? 1 : 0);
    const hits = g.terms.map((t) => [score(t), t]).filter(([s]) => s > 0).sort((a, b) => b[0] - a[0]).map(([, t]) => t);
    if (!hits.length) throw new UserError(`No glossary entry for "${args.term}"`, { terms: g.terms.map((t) => t.term) });
    return envelope(m, { term: hits[0], also: hits.slice(1, 4).map((t) => t.term) }, { as_of: m.generated, stale: false, now });
  },
};

// ───────────────────────────── MCP tool definitions ─────────────────────────────
const RO = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false };
export const TOOLS = [
  { name: "get_company", title: "Company facts",
    description: "Every published fact for one company in SAINHE's Stock Analysis: price used in the valuation (home listing, accounts currency) and the Dashboard watchlist price (may be another listing), implied growth from a reverse DCF, sustainable growth, ROIC vs WACC, EPV, residual earnings, consensus, balance-sheet health, flags. Each fact has value, unit, display, as_of and source. Use sections=['all'] to add the filed figures with their XBRL tags and filings.",
    inputSchema: { type: "object", properties: {
      ticker: { type: "string", description: "Ticker or company name, e.g. ASML, 2222.SR, Nestlé" },
      sections: { type: "array", items: { type: "string", enum: ["summary", "financials", "all"] }, description: "summary (default) or all" },
      fields: { type: "array", items: { type: "string" }, description: "Optional fact keys to keep, e.g. ['valuation.implied_growth','price.valuation']" } },
    required: ["ticker"], additionalProperties: false }, annotations: { title: "Company facts", ...RO } },
  { name: "list_companies", title: "List companies",
    description: "The companies covered by Stock Analysis, one summary row each (price, implied growth, sustainable growth, WACC, EPV vs price, flags), plus the watchlist names outside the valuation scope and why.",
    inputSchema: { type: "object", properties: { sector: { type: "string", description: "Optional sector filter, e.g. Energy" } }, additionalProperties: false },
    annotations: { title: "List companies", ...RO } },
  { name: "compare_companies", title: "Compare companies",
    description: "Side-by-side facts for 2 to 10 companies. Default metrics: price.valuation, valuation.implied_growth, valuation.sgr, valuation.roic_latest, valuation.roic_years_above_wacc, valuation.wacc, valuation.epv_vs_price, consensus.target_median. Amounts stay in each company's currency.",
    inputSchema: { type: "object", properties: {
      tickers: { type: "array", items: { type: "string" }, minItems: 2, maxItems: 10 },
      metrics: { type: "array", items: { type: "string" }, description: "Fact keys, e.g. valuation.wacc" } },
    required: ["tickers"], additionalProperties: false }, annotations: { title: "Compare companies", ...RO } },
  { name: "get_indicator", title: "Market indicator",
    description: "One macro indicator, interest rate, FX rate or index level with its unit, date and source (e.g. macro.vix, macro.hy_oas_us, rate.USD.10y.latest, rate.USD.10y.at_valuation, fx.EUR, index.^GSPC). Without id, lists every id.",
    inputSchema: { type: "object", properties: { id: { type: "string", description: "Fact id or short form (vix, us_10y, EUR, ^GSPC)" } }, additionalProperties: false },
    annotations: { title: "Market indicator", ...RO } },
  { name: "list_sectors", title: "Sector ETFs",
    description: "16 sectors × 4 regions (MONDE = world, USA, EU, ASIE): the sector ETF, its returns (unit: fraction), position vs its 200-day average, alpha vs its region, plus market breadth.",
    inputSchema: { type: "object", properties: { region: { type: "string", description: "MONDE/WORLD, USA, EU/EUROPE, ASIE/ASIA" },
      sector: { type: "string" } }, additionalProperties: false }, annotations: { title: "Sector ETFs", ...RO } },
  { name: "get_watchlist", title: "Watchlist",
    description: "The Dashboard watchlist: last close (with listing and date), returns, position vs the 200-day average, and the momentum label with its mechanical definition (not a recommendation).",
    inputSchema: { type: "object", properties: { ticker: { type: "string" } }, additionalProperties: false }, annotations: { title: "Watchlist", ...RO } },
  { name: "explain_term", title: "Explain a term",
    description: "Definition and formula, as SAINHE's code computes it, of a term used on the site (implied growth, SGR, ROIC, WACC, EPV, ERP, earnings yield gap, home listing vs ADR, momentum label, N/D, n/m…). Without term, lists the glossary.",
    inputSchema: { type: "object", properties: { term: { type: "string" } }, additionalProperties: false }, annotations: { title: "Explain a term", ...RO } },
  { name: "get_data_freshness", title: "Data freshness",
    description: "When each dataset was last updated, whether it is stale, and the consistency report of the last build (differences of date, listing or source between pages, each explained).",
    inputSchema: { type: "object", properties: {}, additionalProperties: false }, annotations: { title: "Data freshness", ...RO } },
];
const TOOL_OPS = { get_company: "get_company", list_companies: "list_companies", compare_companies: "compare_companies",
  get_indicator: "get_indicator", list_sectors: "list_sectors", get_watchlist: "get_watchlist", explain_term: "explain_term",
  get_data_freshness: "freshness" };
const INSTRUCTIONS = "SAINHE publishes measurements computed from public filings and market data; it never forecasts or recommends. "
  + "Quote facts with their as_of date and source, and prefer the `display` string (units: fraction 0.061 = 6.1%, percent 4.94 = 4.94%). "
  + "One id = one value: the same concept at two dates or on two listings has two ids (rate.USD.10y.latest vs rate.USD.10y.at_valuation; "
  + "company.ASML.price.watchlist vs company.ASML.price.valuation). N/D = not in the source, never estimated. Check `stale` before quoting.";

// ───────────────────────────── responses ─────────────────────────────
export function json(obj, status = 200, headers = {}) {
  return new Response(JSON.stringify(obj), {
    status, headers: { "Content-Type": "application/json; charset=utf-8", "X-Content-Type-Options": "nosniff", ...CORS, ...headers },
  });
}

// ───────────────────────────── MCP (Streamable HTTP, JSON responses, stateless) ─────────────────────────────
async function mcpOne(msg, store, now) {
  const isReq = msg && typeof msg === "object" && "id" in msg && msg.id !== null;
  const err = (code, message, data) => ({ jsonrpc: "2.0", id: isReq ? msg.id : null, error: { code, message, ...(data ? { data } : {}) } });
  if (!msg || msg.jsonrpc !== "2.0" || typeof msg.method !== "string") return err(-32600, "Invalid Request");
  if (!isReq) return null; // notification (notifications/initialized, cancelled…): nothing to answer
  const ok = (result) => ({ jsonrpc: "2.0", id: msg.id, result });
  const p = msg.params || {};
  switch (msg.method) {
    case "initialize": {
      const asked = p.protocolVersion;
      return ok({ protocolVersion: PROTOCOL_VERSIONS.includes(asked) ? asked : PROTOCOL_VERSIONS[0],
        capabilities: { tools: { listChanged: false } }, serverInfo: SERVER, instructions: INSTRUCTIONS });
    }
    case "ping": return ok({});
    case "tools/list": return ok({ tools: TOOLS });
    case "resources/list": return ok({ resources: [] });
    case "resources/templates/list": return ok({ resourceTemplates: [] });
    case "prompts/list": return ok({ prompts: [] });
    case "tools/call": {
      const op = TOOL_OPS[p.name];
      if (!op) return err(-32602, `Unknown tool: ${p.name}`, { tools: TOOLS.map((t) => t.name) });
      try {
        const out = await ops[op](store, p.arguments || {}, now);
        return ok({ content: [{ type: "text", text: JSON.stringify(out) }], structuredContent: out, isError: false });
      } catch (e) {
        const body = { error: e.message, ...(e.extra || {}) };
        if (!(e instanceof UserError)) body.error = "Internal error reading the facts registry";
        return ok({ content: [{ type: "text", text: JSON.stringify(body) }], structuredContent: body, isError: true });
      }
    }
    default: return err(-32601, `Method not found: ${msg.method}`);
  }
}

/* GET /mcp from a browser or a search engine. The endpoint used to answer every GET with 405, as the MCP
   spec allows for a server without an SSE stream; Google reads a 405 as « blocked by another 4xx error »
   (Search Console, 10 Dec 2026). An MCP client asks for a stream (Accept: text/event-stream) and still gets the
   405 the spec requires; anyone else gets this page: what the endpoint is, its tools, how to connect. */
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export function mcpPage() {
  const tools = TOOLS.map((t) => `<li><code>${esc(t.name)}</code> — ${esc(t.description)}</li>`).join("");
  const cfg = esc(JSON.stringify({ mcpServers: { sainhe: { type: "http", url: SITE + "/mcp" } } }, null, 2));
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SAINHE MCP server — read-only investment-analysis facts</title>
<meta name="description" content="Connect an AI agent to SAINHE: a read-only MCP server (Streamable HTTP) with ${TOOLS.length} tools over the facts published on sainhe.com.">
<link rel="canonical" href="${SITE}/mcp">
<style>body{margin:0;background:#F5F0E6;color:#3B3428;font:16px/1.6 Georgia,serif}main{max-width:760px;margin:0 auto;padding:48px 20px}
h1{font-weight:400;color:#1C1710;font-size:34px;margin:0 0 6px}h2{font-weight:400;color:#1C1710;margin:32px 0 8px}
code,pre{font:14px/1.5 ui-monospace,Menlo,Consolas,monospace}pre{background:#FDFAF4;border:1px solid #DDD5C4;border-radius:8px;padding:14px;overflow:auto}
a{color:#9E7A2E}li{margin:4px 0}small{color:#8A7E6E}</style></head><body><main>
<h1>SAINHE MCP server</h1><p><small>Endpoint <code>${SITE}/mcp</code> · Streamable HTTP · stateless JSON-RPC (POST) · read-only · no key</small></p>
<p>${esc(INSTRUCTIONS)}</p>
<h2>Connect</h2><pre>${cfg}</pre>
<h2>${TOOLS.length} tools</h2><ul>${tools}</ul>
<h2>Also</h2><p><a href="${SITE}/llms.txt">llms.txt</a> (overview for AI agents) · <a href="${SITE}/api">REST API</a> ·
<a href="${SITE}/data/facts/manifest.json">facts registry</a> · <a href="${SITE}/">sainhe.com</a></p>
<p><small>Informational only, not investment advice.</small></p></main></body></html>`;
}

export async function handleMcp(request, store, now = Date.now()) {
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
  if ((request.method === "GET" || request.method === "HEAD") && !/text\/event-stream/i.test(request.headers.get("Accept") || "")) {
    return new Response(request.method === "HEAD" ? null : mcpPage(), { status: 200, headers: {
      "Content-Type": "text/html; charset=utf-8", "X-Content-Type-Options": "nosniff", "Cache-Control": "public, max-age=3600", ...CORS } });
  }
  if (request.method === "GET" || request.method === "DELETE") {
    return json({ error: "This MCP endpoint is stateless: POST JSON-RPC messages (no SSE stream, no session).",
      server: SERVER, docs: SITE + "/llms.txt" }, 405, { Allow: "POST, OPTIONS" });
  }
  if (request.method !== "POST") return json({ error: "Method not allowed" }, 405, { Allow: "POST, OPTIONS" });
  let body;
  try { body = await request.json(); } catch (_) {
    return json({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "Parse error" } }, 400);
  }
  if (Array.isArray(body)) {
    if (!body.length) return json({ jsonrpc: "2.0", id: null, error: { code: -32600, message: "Invalid Request" } }, 400);
    const out = (await Promise.all(body.map((m) => mcpOne(m, store, now)))).filter(Boolean);
    return out.length ? json(out) : new Response(null, { status: 202, headers: CORS });
  }
  const out = await mcpOne(body, store, now);
  return out ? json(out) : new Response(null, { status: 202, headers: CORS });
}

// ───────────────────────────── REST ─────────────────────────────
const list = (s) => (s ? String(s).split(",").map((x) => x.trim()).filter(Boolean) : undefined);
export const ROUTES = [
  ["GET /api", "this index"],
  ["GET /api/openapi.json", "OpenAPI 3.1 description"],
  ["GET /api/freshness", "as_of and stale flag of every dataset, consistency report of the last build"],
  ["GET /api/companies[?sector=]", "one summary row per company"],
  ["GET /api/companies/{ticker}[?sections=all&fields=a,b]", "every fact for one company"],
  ["GET /api/compare?tickers=A,B[&metrics=a,b]", "side-by-side facts"],
  ["GET /api/indicators", "every market fact id"],
  ["GET /api/indicators/{id}", "one indicator, rate, FX rate or index"],
  ["GET /api/sectors[?region=&sector=]", "sector ETFs by region, breadth"],
  ["GET /api/watchlist[?ticker=]", "watchlist with momentum labels and their definition"],
  ["GET /api/glossary", "glossary terms"],
  ["GET /api/glossary/{term}", "one term with its formula"],
];

export async function handleApi(request, store, now = Date.now()) {
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
  if (request.method !== "GET" && request.method !== "HEAD") return json({ error: "Read-only API: GET only" }, 405, { Allow: "GET, OPTIONS" });
  const url = new URL(request.url);
  const parts = url.pathname.replace(/\/+$/, "").split("/").slice(2).map(decodeURIComponent); // after /api
  const q = (k) => url.searchParams.get(k);
  const cache = { "Cache-Control": "public, max-age=120" };
  try {
    const [a, b] = parts;
    let out;
    if (!a) {
      const m = await manifest(store);
      return json({ name: SERVER.title, version: SERVER.version, endpoints: ROUTES.map(([r, d]) => ({ route: r, what: d })),
        mcp: SITE + "/mcp", openapi: SITE + "/api/openapi.json", generated: m.generated, disclaimer: m.disclaimer }, 200, cache);
    }
    if (a === "openapi.json") return json(openapi(), 200, cache);
    if (a === "freshness") out = await ops.freshness(store, {}, now);
    else if (a === "companies" && !b) out = await ops.list_companies(store, { sector: q("sector") }, now);
    else if (a === "companies") out = await ops.get_company(store, { ticker: b, sections: list(q("sections")), fields: list(q("fields")) }, now);
    else if (a === "compare") out = await ops.compare_companies(store, { tickers: list(q("tickers")), metrics: list(q("metrics")) }, now);
    else if (a === "indicators") out = await ops.get_indicator(store, { id: b }, now);
    else if (a === "sectors") out = await ops.list_sectors(store, { region: q("region"), sector: q("sector") }, now);
    else if (a === "watchlist") out = await ops.get_watchlist(store, { ticker: q("ticker") }, now);
    else if (a === "glossary") out = await ops.explain_term(store, { term: b }, now);
    else return json({ error: "Not found", endpoints: ROUTES.map(([r]) => r) }, 404);
    return json(out, 200, cache);
  } catch (e) {
    if (e instanceof UserError) return json({ error: e.message, ...e.extra }, 404);
    return json({ error: "Internal error reading the facts registry" }, 500);
  }
}

export function openapi() {
  const p = (name, where, desc, required = false) => ({ name, in: where, required, description: desc, schema: { type: "string" } });
  const ok = (d) => ({ 200: { description: d + ". Envelope: { data, as_of, stale, source, generated, disclaimer }.",
    content: { "application/json": { schema: { $ref: "#/components/schemas/Envelope" } } } }, 404: { description: "Unknown id, with suggestions" } });
  return {
    openapi: "3.1.0",
    info: { title: "SAINHE facts API", version: SERVER.version,
      description: "Read-only facts from sainhe.com: macro indicators, rates, FX, indices, sector ETFs, watchlist and the Stock Analysis "
        + "valuation of each company, every value with unit, display, as_of and source. Nothing is computed at request time. "
        + "Informational only, not investment advice. MCP server: " + SITE + "/mcp" },
    servers: [{ url: SITE }],
    paths: {
      "/api/freshness": { get: { operationId: "getFreshness", summary: "Dataset freshness and consistency report", responses: ok("Freshness") } },
      "/api/companies": { get: { operationId: "listCompanies", summary: "Companies covered", parameters: [p("sector", "query", "Sector filter")], responses: ok("Companies") } },
      "/api/companies/{ticker}": { get: { operationId: "getCompany", summary: "Every fact for one company",
        parameters: [p("ticker", "path", "Ticker or name, e.g. ASML, 2222.SR", true), p("sections", "query", "summary (default) or all"),
          p("fields", "query", "Comma-separated fact keys, e.g. valuation.wacc")], responses: ok("Company") } },
      "/api/compare": { get: { operationId: "compareCompanies", summary: "Side-by-side facts",
        parameters: [p("tickers", "query", "Comma-separated, 2 to 10", true), p("metrics", "query", "Comma-separated fact keys")], responses: ok("Comparison") } },
      "/api/indicators": { get: { operationId: "listIndicators", summary: "Every market fact id", responses: ok("Ids") } },
      "/api/indicators/{id}": { get: { operationId: "getIndicator", summary: "One indicator, rate, FX rate or index",
        parameters: [p("id", "path", "e.g. macro.vix, rate.USD.10y.latest, fx.EUR, index.^GSPC", true)], responses: ok("Indicator") } },
      "/api/sectors": { get: { operationId: "listSectors", summary: "Sector ETFs by region",
        parameters: [p("region", "query", "MONDE, USA, EU, ASIE"), p("sector", "query", "Sector filter")], responses: ok("Sectors") } },
      "/api/watchlist": { get: { operationId: "getWatchlist", summary: "Watchlist with momentum labels", parameters: [p("ticker", "query", "One ticker")], responses: ok("Watchlist") } },
      "/api/glossary": { get: { operationId: "listGlossary", summary: "Glossary terms", responses: ok("Terms") } },
      "/api/glossary/{term}": { get: { operationId: "explainTerm", summary: "One term with its formula", parameters: [p("term", "path", "e.g. wacc, implied_growth", true)], responses: ok("Term") } },
    },
    components: { schemas: {
      Fact: { $ref: SITE + "/data/facts/facts.schema.json" },
      Envelope: { type: "object", required: ["data", "as_of", "stale", "disclaimer"], properties: {
        data: { type: "object" }, as_of: { type: ["string", "null"] }, stale: { type: "boolean" }, source: { type: "string" },
        generated: { type: "string" }, disclaimer: { type: "string" } } },
    } },
  };
}

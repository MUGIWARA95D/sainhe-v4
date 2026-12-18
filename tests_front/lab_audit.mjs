/* Allocation Lab audit (QA of 14 Dec 2026, kept as a tool): random portfolios, the page against an independent
 * calculation.   node tests_front/lab_audit.mjs [url] [--n 20] [--seed 20261219]
 *
 * A real Chrome moves the real sliders, picks the currency and reads the seven tiles. The expected values are
 * computed here from the same lab_data.json with separate code (nothing imported from the site): daily
 * rebalancing, a company without a price that day left out and the others rescaled, risk-free = 10-year yield of the
 * measuring currency. Also fires 300 slider moves in a row: no request, no error, few redraws. Exit 1 on any gap. */
import { openChrome } from "./content_contract.mjs";

const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? +process.argv[i + 1] : d; };
const SITE = (process.argv[2] && /^https?:/.test(process.argv[2]) ? process.argv[2] : "https://sainhe.com").replace(/\/$/, "");
const N = arg("--n", 20), SEED = arg("--seed", +new Date().toISOString().slice(0, 10).replace(/-/g, ""));
let st = SEED >>> 0; const rnd = () => { st = (st + 0x6d2b79f5) >>> 0; let t = Math.imul(st ^ (st >>> 15), 1 | st); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const json = async (f) => { const r = await fetch(`${SITE}/data/stock/${f}?v=${Date.now()}`); if (!r.ok) throw new Error(f + " HTTP " + r.status); return r.json(); };
const [lab, vm] = await Promise.all([json("lab_data.json"), json("valuation_map.json")]);
const { dates, r: RET, fx_usd: FX } = lab.main, H = lab.holdings, T = dates.length;

/* ── independent calculation ── */
const rf = (c) => { const g = (x) => vm.rows.find((r) => r.rf_currency === x && !r.rf_proxy && typeof r.rf === "number")?.rf; return g(c === "HKD" ? "USD" : c) ?? g("USD"); };
function series(t, cur, R) { const q = (c, i) => (c === "USD" ? 1 : FX[c]?.[i] ?? NaN), out = [NaN];
  for (let i = 1; i < T; i++) { const v = RET[t][i]; out.push(v == null ? NaN : (1 + v / 1e5) * (q(cur, i) / q(R, i)) / (q(cur, i - 1) / q(R, i - 1)) - 1); } return out; }
function expected({ cur, pts }) {
  const used = H.filter((h) => pts[h.t]), S = used.map((h) => series(h.t, h.cur || "USD", cur)), W = used.map((h) => pts[h.t]), p = [];
  for (let i = 1; i < T; i++) { let a = 0, b = 0; S.forEach((s, k) => { if (Number.isFinite(s[i])) { a += W[k] * s[i]; b += W[k]; } }); p.push(b ? a / b : 0); }
  const mean = (x) => x.reduce((u, v) => u + v, 0) / x.length, m = mean(p), sd = Math.sqrt(mean(p.map((v) => (v - m) ** 2))), f = rf(cur);
  let c = 1, top = 1, dd = 0; for (const v of p) { c *= 1 + v; top = Math.max(top, c); dd = Math.min(dd, c / top - 1); }
  const yrs = (Date.parse(dates[T - 1]) - Date.parse(dates[0])) / 864e5 / 365.25, srt = [...p].sort((x, y) => x - y);
  const B = series(RET.ACWI ? "ACWI" : "SPY", "USD", cur).slice(1), ok = B.map((v, i) => [v, p[i]]).filter(([v]) => Number.isFinite(v)), mx = mean(ok.map((x) => x[0])), my = mean(ok.map((x) => x[1]));
  const beta = ok.reduce((u, [x, y]) => u + (x - mx) * (y - my), 0) / ok.reduce((u, [x]) => u + (x - mx) ** 2, 0), down = Math.sqrt(mean(p.map((v) => Math.min(0, v - f / 252) ** 2)));
  return { "return a year": [100 * (c ** (1 / yrs) - 1), 1], volatility: [100 * sd * Math.sqrt(252), 1], "worst drawdown": [100 * dd, 1], "1-day loss, 95%": [-100 * srt[Math.max(0, Math.floor(0.05 * srt.length) - 1)], 2],
    beta: [beta, 2], "sharpe ratio": [(m * 252 - f) / (sd * Math.sqrt(252)), 2], "sortino ratio": [(m * 252 - f) / (down * Math.sqrt(252)), 2] };
}
const ports = Array.from({ length: N }, () => { const pool = H.map((h) => h.t), pts = {}, k = 2 + Math.floor(rnd() * 11);
  for (let i = 0; i < k; i++) pts[pool.splice(Math.floor(rnd() * pool.length), 1)[0]] = 1 + Math.floor(rnd() * 40);
  return { cur: lab.currencies_display[Math.floor(rnd() * lab.currencies_display.length)], pts }; });

/* ── the page ── */
async function inPage(P) {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), frames = async () => { for (let i = 0; i < 3; i++) await new Promise((r) => requestAnimationFrame(r)); };
  document.getElementById("sa-sec-lab").scrollIntoView(); const end = Date.now() + 30000;
  while (!document.querySelector("#sa-rows .sa-row") && Date.now() < end) await sleep(100);
  const rows = [...document.querySelectorAll("#sa-rows .sa-row")], fire = (i, v) => { i.value = v; i.dispatchEvent(new Event("input", { bubbles: true })); };
  const read = () => Object.fromEntries([...document.querySelectorAll("#sa-metrics .sa-m")].map((m) => [m.querySelector(".sa-m-l").textContent.trim().toLowerCase(), m.querySelector(".sa-m-v").textContent.trim()])), out = [];
  for (const p of P) { document.querySelector(`#sa-lens [data-cur="${p.cur}"]`).click(); rows.forEach((r) => fire(r.querySelector("input[type=range]"), p.pts[r.dataset.t] || 0)); await frames(); out.push(read()); }
  let draws = 0; const mo = new MutationObserver(() => draws++); mo.observe(document.getElementById("sa-metrics"), { childList: true });
  const net = performance.getEntriesByType("resource").filter((e) => /\/(data|api)\//.test(e.name)).length;
  for (let i = 0; i < 300; i++) fire(rows[i % rows.length].querySelector("input[type=range]"), (i * 37) % 100); await frames(); await sleep(400); mo.disconnect();
  return { out, burst: { draws, requests: performance.getEntriesByType("resource").filter((e) => /\/(data|api)\//.test(e.name)).length - net } };
}
const ch = await openChrome(), errors = []; let res;
try {
  const { targetId } = await ch.send("Target.createTarget", { url: "about:blank" }), { sessionId: s } = await ch.send("Target.attachToTarget", { targetId, flatten: true });
  ch.on((m) => { if (m.sessionId === s && m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text); });
  await ch.send("Page.enable", {}, s); await ch.send("Runtime.enable", {}, s); await ch.send("Emulation.setFocusEmulationEnabled", { enabled: true }, s);
  const loaded = new Promise((ok) => ch.on((m) => m.sessionId === s && m.method === "Page.loadEventFired" && ok()));
  await ch.send("Page.navigate", { url: SITE + "/stock-analysis" }, s); await loaded;
  const r = await ch.send("Runtime.evaluate", { expression: `(${inPage})(${JSON.stringify(ports)})`, awaitPromise: true, returnByValue: true }, s);
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); res = r.result.value;
} finally { await ch.close(); }

let n = 0, gaps = 0;
ports.forEach((p, i) => Object.entries(expected(p)).forEach(([k, [v, d]]) => { n++;
  const key = Object.keys(res.out[i]).find((x) => x.startsWith(k)), shown = parseFloat((res.out[i][key] || "").replace("−", "-")), mine = +v.toFixed(d);
  if (!(Math.abs(shown - mine) <= 10 ** -d * 1.01)) { gaps++; console.log(`  GAP portfolio ${i + 1} (${p.cur}) ${k}: page ${res.out[i][key]} · independent ${mine}`); } }));
const b = res.burst, badBurst = b.requests > 0 || b.draws > 30;
console.log(`Lab audit on ${SITE} (seed ${SEED}): ${N} random portfolios, ${n - gaps}/${n} values identical · 300 fast moves: ${b.draws} redraws, ${b.requests} requests · ${errors.length} script errors`);
errors.slice(0, 5).forEach((e) => console.log("  JS ERROR " + e.split("\n")[0]));
process.exitCode = gaps || errors.length || badBurst ? 1 : 0;

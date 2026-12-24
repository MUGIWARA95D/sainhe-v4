/* Compare a company with its largest listed rival (23 Dec 2026, owner: « seulement pour le plus gros concurrent direct »).
 * One tap in the company file, the same days and the same currency for both, every figure recomputed here from
 * lab_data.json without the page's own functions, and nothing shown for accounts SAINHE does not read.
 *   node tests_front/test_rival.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, "");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const LAB = await (await fetch(`${URL0}/data/stock/lab_data.json`)).json();
const MAP = await (await fetch(`${URL0}/data/stock/rivals/rivals_map.json`)).json(), isNum = (v) => typeof v === "number";
const RIVAL = Object.fromEntries(MAP.rows.map((r) => [r.ticker, r]));
let fails = 0;
const ok = (c, name, why = "") => { fails += !c; console.log(c ? "✓" : "✗", name, c ? "" : why); };

/* independent recomputation: value of 100 day by day, in currency R, on the days both companies have prices */
function expected(a, b, R) {
  const M = LAB.main, n = M.dates.length, cur = {};
  LAB.holdings.forEach((h) => { cur[h.t] = h.cur; }); Object.values(LAB.competitors).forEach((c) => { cur[c.t] = c.cur; });
  const usd = (c, i) => (c === "USD" ? 1 : M.fx_usd[c][i]);
  const daily = (t, c) => M.dates.map((_, i) => (i === 0 || M.r[t][i] == null ? null
    : (1 + M.r[t][i] / 1e5) * (usd(c, i) / usd(R, i)) / (usd(c, i - 1) / usd(R, i - 1)) - 1));
  const A = daily(a, cur[a]), B = daily(b, cur[b]), W = daily("ACWI", "USD");
  let from = 1, to = n - 1;
  while (A[from] == null || B[from] == null) from++;
  while (A[to] == null || B[to] == null) to--;
  const one = (s) => {
    const x = s.slice(from, to + 1).map((v) => v ?? 0), w = W.slice(from, to + 1), N = x.length;   // closed exchange: no move that day
    let v = 100, top = 100, dd = 0; for (const r of x) { v *= 1 + r; top = Math.max(top, v); dd = Math.min(dd, v / top - 1); }
    const m = x.reduce((p, r) => p + r, 0) / N, sd = Math.sqrt(x.reduce((p, r) => p + (r - m) ** 2, 0) / N);
    const years = (Date.parse(M.dates[to]) - Date.parse(M.dates[from - 1])) / 864e5 / 365.25;
    const k = x.map((r, i) => [r, w[i]]).filter((p) => p[1] != null), mx = k.reduce((p, r) => p + r[0], 0) / k.length, mw = k.reduce((p, r) => p + r[1], 0) / k.length;
    const beta = k.reduce((p, r) => p + (r[0] - mx) * (r[1] - mw), 0) / k.reduce((p, r) => p + (r[1] - mw) ** 2, 0);
    const loss = -[...x].sort((p, q) => p - q)[Math.max(0, Math.floor(0.05 * N) - 1)];
    return { "Return a year": ((v / 100) ** (1 / years) - 1) * 100, "100 at the start": v, "Volatility": sd * Math.sqrt(252) * 100,
      "Worst drawdown": dd * 100, "1-day loss, 95%": loss * 100, "Beta vs": beta };
  };
  return { from: M.dates[from - 1], to: M.dates[to], fig: [one(A), one(B)] };
}

/* the accounts of both sides, straight from the published files: [label, company, rival, unit, field] */
const REASON = ["accounts.operating_margin", "accounts.net_margin", "accounts.net_debt_ebitda", "accounts.total_debt", "accounts.cash", "implied_growth", "wacc", "no_growth_multiple", "epv_vs_price_pct"];
async function accounts(A, R) {
  const rep = await (await fetch(`${URL0}/data/stock/${encodeURIComponent(A)}_report.json`)).json(), y = rep.fiscal_year, T = rep.drill_down.three_statement_10y, n = rep.drill_down.net_debt_detail;
  const own = (await (await fetch(`${URL0}/data/stock/valuation_map.json`)).json()).rows.find((r) => r.ticker === A), a = R.accounts, x = (k) => T[k]?.[y];
  return [["Operating margin", x("ebit") / x("revenue") * 100, a.operating_margin * 100, "%"], ["Net margin", x("net_income") / x("revenue") * 100, a.net_margin * 100, "%"],
    ["Net debt / EBITDA", rep.bloc_E_health.net_debt_ebitda, a.net_debt_ebitda, "×"], ["Total debt", n.lt_debt + n.st_debt, a.total_debt, "amount"], ["Cash", x("cash"), a.cash, "amount"],
    ["Implied growth", own.implied_growth * 100, R.implied_growth * 100, "%"], ["WACC", own.wacc * 100, R.wacc * 100, "%"], ["No-growth multiple", own.no_growth_multiple, R.no_growth_multiple, "×"],
    ["No-growth value (EPV)", own.epv_vs_price_pct * 100, R.epv_vs_price_pct * 100, "%"]].map((r, i) => [...r, own.currency, R.currency, R.reasons?.[REASON[i]]]);
}

async function run(name, w, h, touch, pairs) {
  const Ch = await openChrome(), errs = [];
  try {
    const { targetId } = await Ch.send("Target.createTarget", { url: "about:blank" }), { sessionId: X } = await Ch.send("Target.attachToTarget", { targetId, flatten: true });
    Ch.on((m) => { if (m.sessionId === X && m.method === "Runtime.exceptionThrown") errs.push(m.params.exceptionDetails.exception?.description?.slice(0, 200) || m.params.exceptionDetails.text); });
    const s = (m, p) => Ch.send(m, p, X); await s("Runtime.enable"); await s("Page.enable");
    await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch });
    if (touch) await s("Emulation.setTouchEmulationEnabled", { enabled: true });
    await s("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" });
    const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)];${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
    const until = async (e, n = 150) => { for (let i = 0; i < n; i++) { if (await js(`return !!(${e})`).catch(() => false)) return true; await sleep(100); } return false; };
    const open = async (hash) => { await s("Page.navigate", { url: "about:blank" }); await s("Page.navigate", { url: `${URL0}/stock-analysis${hash}` }); await until(`q("#sa-pick [data-pick]") && q("#sa-head .sa-name")`); await sleep(500); };
    const cols = () => js(`return a("#sa-fcmp thead .sa-tk").map(e=>e.textContent).join()`);
    const hash = () => js(`return decodeURIComponent(location.hash)`);
    const priced = `a("#sa-fcmp tbody th").some(e=>e.textContent.startsWith("Return a year"))`;
    const settled = `q("#sa-fcmp")&&!q("#sa-fcmp").hidden&&!/Loading/.test(q("#sa-fcmp").textContent)`;
    const tidy = async () => {
      ok(await js(`return !a("#sa-fcmp tbody td").some(e=>/^(N\\/D|—|)$/.test(e.textContent.trim()))`), "no blank cell, and no N/D without its cause");
      const txt = await js(`return q("#sa-fcmp").innerText`);
      ok(/not a ranking/.test(txt) && !/\b(buy|sell|better|best|worse|winner|cheaper|stronger|weaker|safer|should|recommend)\b/i.test(txt), "facts only: not a ranking, no word that prefers one");
      ok(await js(`return document.documentElement.scrollWidth<=innerWidth+1&&a("#sa-fcmp .sa-tbl-wrap").every(e=>e.scrollWidth<=e.clientWidth+1)`), "nothing runs off the side");
      ok(await js(`return !a("#sa-fcmp td,#sa-fcmp td *").some(e=>/badge-(red|green)|sa-up|sa-dn/.test(e.className))`), "no colour that means good or bad");
    };
    /* every account figure of both sides equal to the files; an empty one says the cause the engine wrote */
    const filed = async (A, B, R = RIVAL[B]) => {
      const wrong = [], cell = (l, i) => js(`const r=a("#sa-fcmp tbody tr").find(r=>r.querySelector("th").textContent.trim().startsWith(${JSON.stringify(l)}));return r?(r.querySelectorAll("td")[${i}]?.innerText||""):null`);
      for (const [label, x, y, unit, cx, cy, cause] of await accounts(A, R)) for (const [i, v, c] of [[0, x, cx], [1, y, cy]]) {
        const t = await cell(label, i); if (t == null) { wrong.push(`${label}: no row`); continue; }
        const z = /[A-Z]{3} |/.exec(t)[0], m = /-?\d+(?:\.\d+)?/.exec(t.replace("−", "-").replace(/,/g, ""));
        if (!Number.isFinite(v)) { if (!t.startsWith("N/D") || (i && !t.includes(cause) && !t.includes("same cause"))) wrong.push(`${label} ${i}: ${t} instead of N/D and its cause`); continue; }
        const k = unit === "amount" ? { tn: 1e12, bn: 1e9, m: 1e6 }[/\d (tn|bn|m)\b/.exec(t)?.[1]] || 1 : 1, dec = m?.[0].includes(".") ? m[0].split(".")[1].length : 0;
        if (!m || Math.abs(+m[0] * k - v) > 0.5 * k * 10 ** -dec + 1e-6 || (unit === "amount" && z.trim() !== c)) wrong.push(`${label} ${i}: page ${t}, file ${v} ${c}`);
      }
      ok(!wrong.length, `${A} and ${B}: the accounts of both equal the files, each amount in its own currency`, wrong.join(" | "));
      const src = [await cell("Accounts", 0), await cell("Accounts", 1)];
      ok(src.every((t) => /FY end \d{4}-\d\d-\d\d/.test(t)) && src[1].includes(R.fiscal_year_end) && (/Yahoo/.test(R.source) ? /secondary/i.test(src[1]) : true), "each side names its source and its year end", src.join(" | "));
    };
    const same = async (A, B) => {
      const R = await js(`return SAINHE_CUR`), E = expected(A, B, R), wrong = [];
      for (const i of [0, 1]) for (const [label, v] of Object.entries(E.fig[i])) {
        const t = await js(`const r=a("#sa-fcmp tbody tr").find(r=>r.querySelector("th").textContent.trim().startsWith(${JSON.stringify(label)}));return r?r.querySelectorAll("td")[${i}]?.textContent:null`);
        const m = t && /-?\d+(?:\.\d+)?/.exec(t.replace("−", "-").replace(/,/g, "")), dec = m && m[0].includes(".") ? m[0].split(".")[1].length : 0;
        if (!m || Math.abs(+m[0] - v) > 0.5 * 10 ** -dec + 1e-6) wrong.push(`${[A, B][i]} ${label}: page ${t}, recomputed ${v.toFixed(3)}`);
      }
      ok(!wrong.length, `${A} and ${B}: twelve figures equal to the recomputation, in ${R}`, wrong.join(" | "));
      const txt = await js(`return q("#sa-fcmp").textContent`);
      ok(txt.includes(E.from) && txt.includes(E.to) && txt.includes(R) && txt.includes("Yahoo Finance"), "the period, the currency and the source are named", `${E.from} → ${E.to}`);
    };
    console.log(`── ${name} ${w}×${h}`);

    for (const [A, B, rival, market] of pairs) {
      await open(`#file=${encodeURIComponent(A)}`);
      const c = await js(`const b=q("#sa-rival-go");if(!b||!b.checkVisibility())return null;const r=b.getBoundingClientRect();return {t:b.textContent.trim(),line:q("#sa-rival").textContent,h:r.height,in:r.left>=0&&r.right<=innerWidth}`);
      ok(c && c.t === `Compare with ${rival}` && c.line.includes(market), `${A}: « Compare with ${rival} », ${market}`, JSON.stringify(c));
      if (!c) continue;
      ok(c.in && (!touch || c.h >= 44), "the control is whole on the screen" + (touch ? ", 44 px high" : ""), JSON.stringify(c));
      ok(await js(`const g=q("#sa-rival-go"),m=q("#sa-pick-cmp");return !!m&&m.checkVisibility()&&!!(g.compareDocumentPosition(m)&4)`), "picking any companies comes second, and is still there");
      await js(`q("#sa-rival-go").click()`);
      ok(await until(priced), "one tap opens the comparison");
      ok((await cols()) === `${A},${B}`, "the two companies, the one on screen first", await cols());
      ok((await hash()) === `#compare=${A},${B}`, "the address is the link of the pair", await hash());
      await sleep(2500);
      ok(await js(`const r=q("#sa-fcmp-card").getBoundingClientRect();return r.top>=-5&&r.top<innerHeight*.4`), "the comparison is at the top of the screen", String(await js(`return Math.round(q("#sa-fcmp-card").getBoundingClientRect().top)+" of "+innerHeight`)));
      await same(A, B); await until(settled); await tidy();
      const txt = await js(`return q("#sa-fcmp").innerText`), said = txt.split(`does not read the accounts of ${rival}`).length - 1;
      if (RIVAL[B].status === "not read") ok(said === 1 && !/Operating margin/.test(txt), "one sentence says whose accounts are not read");
      else { ok(said === 0, "nothing says its accounts are not read"); await filed(A, B); }
      ok(await js(`const c=q("#sa-fcmp canvas");return !!c&&c.width>0&&(c.getAttribute("aria-label")||"").includes(${JSON.stringify(rival)})`), "both lines on one chart, described in words");
    }

    const [A, B] = pairs[0];
    await open(`#file=${A}`); await js(`q("#sa-rival-go").click()`); await until(priced);
    await js(`history.back()`); await sleep(700);
    ok((await hash()) === `#file=${A}` && await js(`return q("#sa-fcmp").hidden&&!!q("#sa-rival-go")`), "the back button closes the comparison and stays on the company", await hash());
    await js(`history.forward()`); await until(priced);
    ok((await cols()) === `${A},${B}`, "forward opens it again", await cols());
    await js(`q('#sa-pick [data-pick="XOM"]').click()`); await sleep(500);
    ok(await js(`return q("#sa-fcmp").hidden&&q("#sa-rival-go").textContent.includes("Chevron")`) && (await hash()) === "#file=XOM", "another company: its own rival is offered, the old pair is gone", await hash());

    await open(`#compare=${A},${B}`); await until(priced);
    ok((await cols()) === `${A},${B}` && await js(`return q("#sa-head").textContent.includes("Coca-Cola")`), "the link opens the same pair for anyone", await cols());
    await js(`_sainheSetCurrency(SAINHE_CUR==="CHF"?"EUR":"CHF")`); await sleep(500); await same(A, B);
    await js(`_sainheSetCurrency("USD")`); await sleep(200);
    await js(`q('#sa-fcmp [data-uncmp="${B}"]').click()`); await sleep(300);
    ok(await js(`return q("#sa-fcmp").hidden&&document.activeElement===q("#sa-rival-go")`), "✕ closes the pair, the keyboard is back on the control");

    await open(`#file=${A}`); await js(`q("#sa-rival-go").focus()`);
    for (const type of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : undefined });
    ok(await until(priced) && await js(`return q("#sa-fcmp-card").contains(document.activeElement)`), "Enter opens it and the keyboard follows into the comparison");

    /* mostly empty: one sentence, not a wall of N/D */
    await open("#compare=ECL,VIE.PA"); await until(priced); await until(settled); await tidy();
    const nd = Object.values(RIVAL["VIE.PA"].accounts).concat(["implied_growth", "sgr", "wacc", "epv_vs_price_pct", "no_growth_multiple", "roic_years_above_wacc"].map((k) => RIVAL["VIE.PA"][k])).filter((v) => v === "N/D").length;
    if (nd > 7) ok(await js(`const t=q("#sa-fcmp .sa-thin")?.textContent||"";return t.includes("Veolia")&&t.includes("WACC")&&t.includes(${JSON.stringify(RIVAL["VIE.PA"].reasons.wacc.replace(/^not shown, /, ""))})&&!a("#sa-fcmp td").some(e=>/^N\\/D/.test(e.textContent))&&a("#sa-fcmp th").some(e=>e.textContent.startsWith("Operating margin"))`), "Veolia: one sentence for what is not shown and why, what is known stays");

    /* the weekly job brings the accounts: the page must switch by itself. Made-up rows, in this test only. */
    const made = (t, name, source) => ({ ...RIVAL["005930.KS"], ticker: t, name, source, currency: "USD", fiscal_year_end: "2025-12-27", filing_url: "https://www.sec.gov/x", accounts: { ...RIVAL["005930.KS"].accounts, leases_in_debt: true, net_debt_ebitda: "N/D" }, reasons: { "accounts.net_debt_ebitda": "a made-up cause" } });
    const fake = [made("PEP", "PepsiCo", "SEC EDGAR 10-K"), made("CCJ", "Cameco", "SEC EDGAR 40-F"), { ...made("NOVN.SW", "Novartis", "SEC EDGAR 20-F"), status: "kept", status_note: "a made-up note" }];
    const { identifier } = await s("Page.addScriptToEvaluateOnNewDocument", { source: `{const f=window.fetch,N=${JSON.stringify(fake)};window.fetch=async(u,...x)=>{const r=await f(u,...x);if(!String(u).includes("rivals_map.json"))return r;const d=await r.json();d.rows=d.rows.map(o=>N.find(n=>n.ticker===o.ticker)||o);return new Response(JSON.stringify(d))}}` });
    for (const [x, y, form] of [["KO", "PEP", "10-K"], ["KAP.IL", "CCJ", "40-F"], ["ROP.SW", "NOVN.SW", "20-F"]]) {
      await open(`#compare=${x},${y}`); await until(priced); await until(settled); await tidy(); await filed(x, y, fake.find((n) => n.ticker === y));
      const t = await js(`return a("#sa-fcmp tbody tr").find(r=>r.querySelector("th").textContent.startsWith("Accounts")).querySelectorAll("td")[1].innerText`);
      ok(t.toUpperCase().includes(form) && !/does not read/.test(await js(`return q("#sa-fcmp").innerText`)), `${y}: read as soon as the file holds it, its form named (${form})`, t);
      if (y === "NOVN.SW") ok(/last read on/.test(t) && t.includes("a made-up note"), "accounts kept from an earlier run: the day and the cause", t);
    }
    await s("Page.removeScriptToEvaluateOnNewDocument", { identifier });

    await open("#file=AAPL"); ok(await js(`return !performance.getEntriesByType("resource").some(e=>e.name.includes("rivals_map"))`), "the accounts of the rivals load only with a comparison");
    await open("#compare=KO,MSFT"); await sleep(500); ok(await js(`return !performance.getEntriesByType("resource").some(e=>e.name.includes("rivals_map"))`), "nor with two companies that are not rivals");
    ok((await fetch(`${URL0}/data/stock/rivals/005930.KS_report.json`)).headers.get("content-type")?.includes("json") !== true, "the report of a rival is not published, only the map");

    await open("#compare=PEP"); ok((await cols()) === "", "a rival alone opens nothing", await cols());
    await open("#compare=AAPL,PEP"); ok((await cols()) === "AAPL", "a rival comes only with its own competitor", await cols());
    await open("#compare=GLD,IAU"); ok((await cols()) === "" && await js(`return !a("#sa-rival button").some(b=>!b.textContent.trim())`), "gold is not a company: no comparison, no empty control", await cols());
    ok(await js(`const V=JSON.parse(q("#sa-vmap").textContent).rows,out=[];for(const r of V){q('#sa-pick [data-pick="'+r.ticker+'"]').click();const b=q("#sa-rival-go"),on=!!b&&b.checkVisibility();if(on!==!!r.rival||(on&&!b.textContent.includes(r.rival.name)))out.push(r.ticker)}window._bad=out;return !out.length&&V.length>20`), "every company offers its own rival, and nothing when it has none", String(await js(`return window._bad`)));
    ok(errs.length === 0, "no script error", errs.join(" | "));
  } finally { await Ch.close?.(); }
}
const KO = ["KO", "PEP", "PepsiCo", "soft drinks"], RACE = ["RACE", "P911.DE", "Porsche AG", "luxury sports cars"];
if (process.env.ONLY !== "phone") await run("desktop", 1440, 900, false, [KO, ["AAPL", "005930.KS", "Samsung Electronics", "smartphones"], ["ROP.SW", "NOVN.SW", "Novartis", "pharmaceuticals"], RACE]);
if (process.env.ONLY !== "desktop") await run("phone", 390, 844, true, [KO, ["AAPL", "005930.KS", "Samsung Electronics", "smartphones"], RACE]);
console.log(`rival: ${fails ? fails + " to fix" : "all good"}`);
process.exit(fails ? 1 : 0);

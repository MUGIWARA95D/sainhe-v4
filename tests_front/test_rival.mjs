/* Compare a company with its largest listed rival (23 Dec 2026, owner: « seulement pour le plus gros concurrent direct »).
 * One tap in the company file, the same days and the same currency for both, every figure recomputed here from
 * lab_data.json without the page's own functions, and nothing shown for accounts SAINHE does not read.
 *   node tests_front/test_rival.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.pages.dev").replace(/\/$/, "");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const LAB = await (await fetch(`${URL0}/data/stock/lab_data.json`)).json();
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
      await same(A, B);
      ok(await js(`return !a("#sa-fcmp tbody td").some(e=>/^(N\\/D|—|)$/.test(e.textContent.trim()))`), "no blank cell");
      const txt = await js(`return q("#sa-fcmp").innerText`);
      ok(txt.split(`does not read the accounts of ${rival}`).length === 2, "one sentence says whose accounts are not read");
      ok(/not a ranking/.test(txt) && !/\b(buy|sell|better|best|worse|winner|cheaper|stronger|weaker|safer|should|recommend)\b/i.test(txt), "facts only: not a ranking, no word that prefers one");
      ok(await js(`return document.documentElement.scrollWidth<=innerWidth+1&&q("#sa-fcmp .sa-tbl-wrap").scrollWidth<=q("#sa-fcmp .sa-tbl-wrap").clientWidth+1`), "nothing runs off the side");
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

    await open("#compare=PEP"); ok((await cols()) === "", "a rival alone opens nothing", await cols());
    await open("#compare=AAPL,PEP"); ok((await cols()) === "AAPL", "a rival comes only with its own competitor", await cols());
    await open("#compare=GLD,IAU"); ok((await cols()) === "" && await js(`return !a("#sa-rival button").some(b=>!b.textContent.trim())`), "gold is not a company: no comparison, no empty control", await cols());
    ok(await js(`const V=JSON.parse(q("#sa-vmap").textContent).rows,out=[];for(const r of V){q('#sa-pick [data-pick="'+r.ticker+'"]').click();const b=q("#sa-rival-go"),on=!!b&&b.checkVisibility();if(on!==!!r.rival||(on&&!b.textContent.includes(r.rival.name)))out.push(r.ticker)}window._bad=out;return !out.length&&V.length>20`), "every company offers its own rival, and nothing when it has none", String(await js(`return window._bad`)));
    ok(errs.length === 0, "no script error", errs.join(" | "));
  } finally { await Ch.close?.(); }
}
const KO = ["KO", "PEP", "PepsiCo", "soft drinks"], RACE = ["RACE", "P911.DE", "Porsche AG", "luxury sports cars"];
await run("desktop", 1440, 900, false, [KO, ["AAPL", "005930.KS", "Samsung Electronics", "smartphones"], ["ROP.SW", "NOVN.SW", "Novartis", "pharmaceuticals"], RACE]);
await run("phone", 390, 844, true, [KO, RACE]);
console.log(`rival: ${fails ? fails + " to fix" : "all good"}`);
process.exit(fails ? 1 : 0);

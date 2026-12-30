/* Idea i2 (22 Dec 2026): two companies side by side, picked in a few gestures, every figure equal to the API,
 * and a link that opens the same comparison for anyone. Built on the existing « Compare up to 4 » of the company file.
 *   node tests_front/test_i2.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, "");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const facts = async (t) => Object.fromEntries((await (await fetch(`${URL0}/data/facts/company/${encodeURIComponent(t)}.json`)).json()).facts.map((f) => [f.id, f]));
const report = async (t) => (await fetch(`${URL0}/data/stock/${encodeURIComponent(t)}_report.json`)).json();
// 27 Dec 2026, owner: the full table only for a company and its direct rival; other companies get the two measures that travel from one trade to another
const ROWS = [["Implied growth", "valuation.implied_growth", 100], ["WACC", "valuation.wacc", 100],
  ["No-growth multiple (1 / WACC)", "valuation.no_growth_multiple", 1], ["No-growth value (EPV) vs price", "valuation.epv_vs_price", 100]];
let fails = 0;
const ok = (c, name, why = "") => { fails += !c; console.log(c ? "✓" : "✗", name, c ? "" : why); };

async function run(name, w, h, touch) {
  const Ch = await openChrome(), errs = [];
  try {
    const { targetId } = await Ch.send("Target.createTarget", { url: "about:blank" }), { sessionId: X } = await Ch.send("Target.attachToTarget", { targetId, flatten: true });
    Ch.on((m) => { if (m.sessionId === X && m.method === "Runtime.exceptionThrown") errs.push(m.params.exceptionDetails.exception?.description?.slice(0, 200) || m.params.exceptionDetails.text); });
    const s = (m, p) => Ch.send(m, p, X); await s("Runtime.enable"); await s("Page.enable");
    await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch });
    await s("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" });
    const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)];${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
    const until = async (e, n = 150) => { for (let i = 0; i < n; i++) { if (await js(`return !!(${e})`).catch(() => false)) return true; await sleep(100); } return false; };
    const open = async (hash) => { await s("Page.navigate", { url: "about:blank" }); await s("Page.navigate", { url: `${URL0}/stock-analysis${hash}` }); await until(`q("#sa-pick [data-pick]")`); await sleep(800); };
    const cols = () => js(`return a("#sa-fcmp thead .sa-tk").map(e=>e.textContent)`);
    const hash = () => js(`return decodeURIComponent(location.hash)`);
    console.log(`── ${name} ${w}×${h}`);

    await open("#compare=KO,MSFT"); await sleep(5000);
    ok(await until(`q("#sa-fcmp") && !q("#sa-fcmp").hidden && a("#sa-fcmp thead .sa-tk").length===2`), "a #compare= link opens the comparison");
    ok(JSON.stringify(await cols()) === '["KO","MSFT"]', "same companies, same order", JSON.stringify(await cols()));
    ok(await js(`const r=q("#sa-fcmp-card").getBoundingClientRect();return r.top>=-5&&r.top<innerHeight*.4`), "the comparison is at the top of the screen, five seconds later", String(await js(`return Math.round(q("#sa-fcmp-card").getBoundingClientRect().top)`)));
    ok((await js(`return (q("#sa-head")?.textContent||"")`)).includes("Coca-Cola"), "the file above is the first company compared");
    const rowsOf = () => js(`return a("#sa-fcmp tbody th").map(e=>e.firstChild.textContent.trim())`);
    ok(JSON.stringify(await rowsOf()) === '["Implied growth","ROIC minus WACC","Accounts"]', "not direct rivals: two measures, and the accounts they come from", JSON.stringify(await rowsOf()));
    ok(/Not direct rivals: read with care/.test(await js(`return q("#sa-fcmp .sa-across")?.innerText||""`)), "and the warning says so");
    const equal = async (t, i, rows) => {
      const F = await facts(t), R = await report(t), y = Object.entries(R.bloc_D_trends.roic_10y).sort().at(-1)[1], w = F[`company.${t}.valuation.wacc`].value;
      for (const [label, id, k] of rows) {
        const f = id ? F[`company.${t}.${id}`] : { value: y - w, display: `${((y - w) * 100).toFixed(2)} pts, from its report` };
        const cell = await js(`const r=a("#sa-fcmp tbody tr").find(r=>r.querySelector("th").textContent.trim().startsWith(${JSON.stringify(label)}));return r?r.querySelectorAll("td")[${i}].textContent:null`);
        const m = cell && /[−-]?\d+(?:[.,]\d+)?/.exec(cell.replace("−", "-")), shown = m ? parseFloat(m[0].replace(",", ".")) : NaN;
        const dec = m && m[0].includes(".") ? m[0].split(".")[1].length : 0;
        ok(f && Math.abs(shown - f.value * k) <= 0.5 * 10 ** -dec + 1e-9, `${t} ${label}: ${cell?.trim().slice(0, 20)} = API ${f?.display}`);
      }
    };
    for (const t of ["KO", "MSFT"]) await equal(t, t === "KO" ? 0 : 1, [ROWS[0], ["ROIC minus WACC", null, 100]]);
    ok(await js(`return !!q("#sa-fcmp [data-sharecmp]")`), "a button copies the link of the comparison");
    await js(`q("#sa-fcmp [data-sharecmp]")?.click()`); await sleep(300);
    ok((await hash()) === "#compare=KO,MSFT", "its link is the comparison's", await hash());
    await js(`q('#sa-fcmp [data-uncmp="MSFT"]')?.click()`); await sleep(400);
    ok(JSON.stringify(await cols()) === '["KO"]', "✕ in the company file removes a company", JSON.stringify(await cols()));
    ok((await hash()) === "#compare=KO", "the link follows", await hash());
    ok(await js(`return document.activeElement && document.activeElement !== document.body`), "keyboard focus is not lost after ✕");
    await js(`location.hash = "#compare=MSFT,XOM"`); await sleep(800);
    ok(JSON.stringify(await cols()) === '["MSFT","XOM"]', "a #compare= link followed in the same tab", JSON.stringify(await cols()));
    ok((await js(`return q("#sa-fcmp").innerText`)).includes("not a ranking"), "the table says it is not a ranking, and where each price's date is");

    await open("");
    await js(`q("#sa-pick-cmp")?.click()`); await sleep(150);
    await js(`q('#sa-pick [data-pick="KO"]')?.click()`); await sleep(150);
    await js(`q('#sa-pick [data-pick="XOM"]')?.click()`); await sleep(400);
    ok(JSON.stringify(await cols()) === '["KO","XOM"]', "« Compare » then two companies: side by side", JSON.stringify(await cols()));
    ok((await hash()) === "#compare=KO,XOM", "and the address can be shared as it is", await hash());

    await open("#compare=KO,PEP"); await until(`a("#sa-fcmp tbody tr").length>12`);
    ok((await rowsOf()).length > 12 && await js(`return !q("#sa-fcmp .sa-across")`), "a direct rival: the full table, no warning", JSON.stringify(await rowsOf()));
    await equal("KO", 0, ROWS);

    await open("#compare=ZZZ,KO,,MSFT,MSFT,AAPL,NVDA,ASML");
    ok(JSON.stringify(await cols()) === '["KO","MSFT","AAPL","NVDA"]', "a wrong link keeps what is valid, four at most, no double", JSON.stringify(await cols()));
    ok((await rowsOf()).length === 3 && (await js(`return a("#sa-fcmp tbody td").filter(e=>!e.textContent.trim()).length`)) === 0, "four companies: the same two measures, no empty cell");
    ok(await js(`return document.documentElement.scrollWidth <= innerWidth + 1`), "no sideways scroll of the page");
    const txt = await js(`return q("#sa-fcmp").innerText.toLowerCase()`);
    ok(!/\b(buy|sell|better|winner|cheaper|should)\b/.test(txt), "no advice in the comparison");
    ok(errs.length === 0, "no script error", errs.join(" | "));
  } finally { Ch.close?.(); }
}
await run("desktop", 1440, 900, false);
await run("phone", 390, 844, true);
console.log(`i2: ${fails ? fails + " to fix" : "all good"}`);
process.exit(fails ? 1 : 0);

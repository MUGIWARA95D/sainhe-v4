/* Stock Analysis in the new design (task stock-refonte, from 22 Dec 2026): every shared link still opens what it
 * opened, and the card of each company opens from the coverage table (until 24 Dec 2026: from a band of 28 cards).
 *   node tests_front/test_stock_links.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, "");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const N = (await (await fetch(`${URL0}/data/facts/companies.json`)).json()).companies.length;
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
    const open = async (hash) => { await s("Page.navigate", { url: "about:blank" }); await s("Page.navigate", { url: `${URL0}/stock-analysis${hash}` }); await until(`q("#sa-pick [data-pick]")`); await sleep(1500); };
    // the page glides to its target for up to 2 s: look until it is there, 4 s at most (22 Dec 2026: a look taken during the glide failed one time in four)
    const inView = (sel) => js(`for(let i=0;i<40;i++){const r=q(${JSON.stringify(sel)})?.getBoundingClientRect();if(r&&r.top<innerHeight*.6&&r.bottom>0)return true;await new Promise(z=>setTimeout(z,100))}return false`);
    console.log(`── ${name} ${w}×${h}`);

    // the links people already share
    await open("#file=KO");
    ok((await js(`return q("#sa-head")?.textContent||""`)).includes("Coca-Cola") && await inView("#sa-sec-file"), "#file=KO opens Coca-Cola's file, in view");
    await open("#route=TSM&stop=3");
    ok(/TSMC|Taiwan/.test(await js(`return q("#rs h3")?.textContent||""`)) && /Volume/.test(await js(`return q("#rs h3")?.textContent||""`)), "#route=TSM&stop=3 opens TSMC at the third stop");
    await open("#compare=KO,MSFT");
    ok((await js(`return a("#sa-fcmp thead .sa-tk").map(e=>e.textContent).join()`)) === "KO,MSFT", "#compare=KO,MSFT opens the comparison");
    await open("#lab=USD|KO~50,XOM~50|");
    ok(await until(`q("#sa-sec-lab") && q("#sa-sec-lab").getBoundingClientRect().top < innerHeight*.6`, 100), "#lab= opens the Lab, in view");

    // the card of a company opens where its name is clicked (24 Dec 2026, asked by the owner: the band of 28 cards took a whole screen)
    const row = async (t) => { await js(`const r=q('#sa-tbl tr[data-t="${t}"]');r.scrollIntoView({block:"center",behavior:"instant"});r.click()`); return until(`q("#sa-drawer.open #sa-card .dk-card")&&/What the price implies/.test(q("#sa-dr-body").textContent)`); };
    const card = `q("#sa-card .dk-card")`;
    await open("");
    ok(await js(`return !q("#nav-codeck")&&!q("#cd")`), "the band of 28 cards is gone from the page");
    ok(await js(`return /Click a company/.test(q("#sa-tbl-card .card-h").innerText)`), "the table says that a company opens");
    const T = await js(`return a("#sa-tbl tr[data-t]").map(r=>r.dataset.t)`); let missing = [];
    ok(T.length === N, `the table has every company (${N})`, String(T.length));
    for (const t of T) { if (!(await row(t)) || (await js(`return ${card}.dataset.id`)) !== "c:" + t) missing.push(t); }
    ok(!missing.length, "each one opens its own card, above its audit trail", missing.join());
    ok(await js(`const c=${card}.getBoundingClientRect(),d=q("#sa-drawer").getBoundingClientRect();return c.left>=d.left&&c.right<=d.right&&c.top>=d.top&&c.bottom<=innerHeight`), "the whole card is on screen");
    await js(`${card}.querySelector("[data-flip]").click()`); await sleep(500);
    ok(await js(`return ${card}.classList.contains("flip")&&!${card}.querySelector(".dk-b").inert`), "it turns to show where its figures come from");
    // both implied growths (24 Dec 2026): the last fiscal year and the last four quarters, the same figures in the table, the card and the comparison
    const map = (await (await fetch(`${URL0}/data/stock/valuation_map.json`)).json()).rows, p1 = (x) => (x * 100).toFixed(1) + "%";
    const cells = await js(`return Object.fromEntries(a("#sa-tbl tr[data-t]").map(r=>[r.dataset.t,r.querySelector(".sa-q")?.textContent||""]))`);
    const off = map.filter((r) => { const g = r.last_quarters.implied_growth; return cells[r.ticker].replace("· ", "").replace("−", "-") !== (g === "N/D" ? g : p1(g)); });
    ok(!off.length, "the table gives the growth on the last four quarters, or N/D", off.map((r) => r.ticker + " " + cells[r.ticker] + " / " + r.last_quarters.implied_growth).join(", "));
    for (const r of [map.find((r) => r.last_quarters.why?.includes("below zero")), map.find((r) => typeof r.last_quarters.implied_growth === "number")].filter(Boolean)) {
      await row(r.ticker); const c = await js(`return [${card}.querySelector(".q").textContent,q("#sa-dr-body").textContent]`), g = r.last_quarters;
      ok(c[0].includes(g.why || p1(g.implied_growth)) && c[1].includes(g.why || (g.implied_growth * 100).toFixed(2) + "%"), `${r.ticker}: its card and its audit trail say ${g.why ? "why it is N/D" : "it too"}`, c[0]);
    }
    await js(`localStorage.removeItem("sainhe_desk")`); await row("KO"); await js(`${card}.querySelector("[data-pin]").click()`);
    ok(await js(`return JSON.parse(localStorage.sainhe_desk||"[]").includes("c:KO")&&${card}.classList.contains("pinned")&&/your desk/.test(q("#sa-card .rt-say").textContent)`), "its star keeps it on the desk, and says so");
    await js(`document.dispatchEvent(new CustomEvent("sainhe:currency"))`); await sleep(500);
    ok(await js(`return !!${card}`), "the card is still there after a change of currency");
    await js(`${card}.querySelector("[data-flip]").click()`); await sleep(300);
    await js(`[...${card}.querySelectorAll(".dk-b a")].find(x=>/#file=/.test(x.href)).click()`); await sleep(1500);
    ok(await js(`return !q("#sa-drawer").classList.contains("open")&&q("#sa-pick .sa-chip.on")?.dataset.pick==="KO"`) && await inView("#sa-sec-file"), "« Open its file » closes the panel and shows the file");
    await row("TSM"); await js(`${card}.querySelector("[data-flip]").click()`); await sleep(300);
    await js(`[...${card}.querySelectorAll(".dk-b a")].find(x=>/#route=/.test(x.href)).click()`); await sleep(1500);
    ok(await js(`return !q("#sa-drawer").classList.contains("open")&&q("#rt select").value==="TSM"`) && await inView("#nav-route"), "« Walk its route » closes the panel and walks the route");
    ok(await js(`return document.documentElement.scrollWidth <= innerWidth + 1`), "no sideways scroll of the page");
    ok(errs.length === 0, "no script error", errs.join(" | "));
  } finally { Ch.close?.(); }
}
if (process.env.ONLY !== "phone") await run("desktop", 1440, 900, false);
if (process.env.ONLY !== "desktop") await run("phone", 390, 844, true);
console.log(`stock links: ${fails ? fails + " to fix" : "all good"}`);
process.exit(fails ? 1 : 0);

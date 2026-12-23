/* Stock Analysis in the new design (task stock-refonte, from 22 Dec 2026): every shared link still opens what it
 * opened, and the « Every company, one deck » band of the approved mockup (MAQUETTES_V4/v2.html) is there and usable.
 *   node tests_front/test_stock_links.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.pages.dev").replace(/\/$/, "");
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

    // the deck of every company (approved mockup)
    await open("");
    ok(await js(`return !!q("#nav-codeck h2") && /Every company/.test(q("#nav-codeck h2").textContent)`), "the band « Every company, one deck »");
    await until(`a("#cd .dk-card").length >= ${N}`, 100);
    ok((await js(`return a("#cd .dk-card").length`)) === N, `one card per company (${N})`, String(await js(`return a("#cd .dk-card").length`)));
    const tk = await js(`return q("#cd .dk-card")?.dataset.id.slice(2)`);
    await js(`q("#cd .dk-card [data-flip]")?.click()`); await sleep(500);
    ok(await js(`return !!q("#cd .dk-card")?.classList.contains("flip")`), "a card turns to show where its figures come from");
    await js(`[...(q("#cd .dk-card .dk-b")?.querySelectorAll("a")||[])].find(x=>/#file=/.test(x.href))?.click()`); await sleep(1500);
    ok(await js(`return q("#sa-pick .sa-chip.on")?.dataset.pick===${JSON.stringify(tk)}`), `« Open its file » opens ${tk}'s file`, await js(`return q("#sa-pick .sa-chip.on")?.dataset.pick`));
    await open("");
    await until(`a("#cd .dk-card").length >= ${N}`, 100);
    await js(`const c=a("#cd .dk-card")[3];c?.querySelector("[data-flip]").click()`); await sleep(400);
    const t4 = await js(`return a("#cd .dk-card")[3]?.dataset.id.slice(2)`);
    await js(`[...(a("#cd .dk-card")[3]?.querySelectorAll(".dk-b a")||[])].find(x=>/#route=/.test(x.href))?.click()`); await sleep(1500);
    ok((await js(`return q("#rt select")?.value`)) === t4, `« Walk its route » walks ${t4}'s route`, await js(`return q("#rt select")?.value`));
    ok(await js(`return document.documentElement.scrollWidth <= innerWidth + 1`), "no sideways scroll of the page");
    if (touch) ok(await js(`const r=q("#cd");return r.scrollWidth>r.clientWidth&&getComputedStyle(r).overflowX!=="visible"`), "on a phone the deck is one row that scrolls, not 28 cards stacked");
    ok(errs.length === 0, "no script error", errs.join(" | "));
  } finally { Ch.close?.(); }
}
if (process.env.ONLY !== "phone") await run("desktop", 1440, 900, false);
if (process.env.ONLY !== "desktop") await run("phone", 390, 844, true);
console.log(`stock links: ${fails ? fails + " to fix" : "all good"}`);
process.exit(fails ? 1 : 0);

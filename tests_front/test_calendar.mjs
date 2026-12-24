/* « Coming up », beside the headlines: official dates and results in one list, and the link that puts every date in Apple or Google.
 *   node tests_front/test_calendar.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, "");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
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
    console.log(`── ${name} ${w}×${h}`);

    await s("Page.navigate", { url: `${URL0}/` }); await until(`q("#ag-list .ag-e")`); await sleep(500);
    const host = new URL(URL0).host, files = {};
    for (const f of ["all", "companies", "institutions"]) { const r = await fetch(`${URL0}/calendar/${f}.ics`); files[f] = r.ok ? await r.text() : ""; }
    const count = (f) => (files[f].match(/BEGIN:VEVENT/g) || []).length, R = await (await fetch(`${URL0}/data/stock/results.json`)).json();
    ok(count("all") > 0 && count("all") === count("companies") + count("institutions"), "the three calendar files are published and add up", JSON.stringify([count("all"), count("companies"), count("institutions")]));
    ok(count("companies") === R.results.length, "every date the companies gave is in the file", `${count("companies")} of ${R.results.length}`);
    const L = await js(`return a("#ag-add a").map(x=>[x.textContent.trim(),x.href])`);
    ok(L[0]?.[1] === `webcal://${host}/calendar/all.ics`, "Apple: the link opens the Calendar app on this very site", JSON.stringify(L));
    const g = new URL(L[1]?.[1] || "http://x"); ok(g.host === "calendar.google.com" && g.searchParams.get("cid") === `webcal://${host}/calendar/all.ics`, "Google: the link hands over the same address", L[1]?.[1]);
    ok(L[2]?.[1].endsWith("/calendar/all.ics"), "the file can be downloaded too");
    const today = new Date().toISOString().slice(0, 10), D = await (await fetch(`${URL0}/data/stock/results.json`)).json(), co = D.results.filter((r) => r.date >= today).length;
    const see = () => js(`return a("#ag-list .ag-e").map(e=>[e.closest(".ag-day").querySelector("time").dateTime,e.dataset.k,e.innerText,e.href,e.title])`), tab = async (k) => { await js(`q('#ag-tabs [data-k="${k}"]').click()`); await sleep(120); }, more = async () => { await js(`q("#ag-list .ag-more")?.click()`); await sleep(120); };
    const first = await see();
    ok(first.length > 4 && first.every((e, i) => e[0] >= today && (!i || e[0] >= first[i - 1][0])), `the nearest dates first, none in the past (${first.length})`, JSON.stringify(first.slice(0, 3)));
    ok(first.every((e) => e[2].split("\n").length === 2 && e[3].startsWith("https://") && /^Date given by .+, read on 20/.test(e[4])), "each line: who, what, a link to its source and the day it was read", JSON.stringify(first.find((e) => !e[3].startsWith("https://"))));
    await more(); const full = await see(), n = (k) => full.filter((e) => e[1] === k).length;
    ok(n("company") === co && n("economy") > 20, "opened, it holds every date to come", JSON.stringify([n("company"), co, n("economy")]));
    await tab("company"); await more(); const c = await see(); await tab("economy"); await more(); const e = await see();
    ok(c.length === co && c.every((x) => x[1] === "company") && e.length === n("economy") && e.every((x) => x[1] === "economy"), "the companies alone, then the economy alone", JSON.stringify([c.length, e.length]));
    ok(!(await js(`return q("#ag-list .ag-none")`)), "the economy alone: no word about companies without a date");
    await tab(""); ok(!(await js(`return q("#ag-list details").open`)), "the companies without a date stay folded"); await js(`q("#ag-list summary").click()`); await sleep(120);
    ok(D.none.length > 0 && await js(`return a("#ag-list details a,#ag-list details p span").length`) === D.none.length && /N\/D/.test(await js(`return q("#ag-list details").innerText`)), `they are named, with the reason (${D.none.length})`);
    ok(await js(`return a("#ag a,#ag button,#ag summary").every(x=>{const r=x.getBoundingClientRect();return r.height>=24||!r.height})`), "every link is easy to touch");
    ok(!(await js(`return q("#liq-strip .cal-add")||/Next official dates|Next results/.test(q("#liq-strip")?.textContent||"")`)), "nothing left of it under the macro figures");
    const box = await js(`const r=x=>q(x).getBoundingClientRect(),n=r("#news-scroll"),g=r("#ag");return[n.right<=g.left+1,n.bottom<=g.top+1]`); ok(touch ? box[1] : box[0], touch ? "under the headlines" : "beside the headlines", JSON.stringify(box));
    ok(await js(`return document.documentElement.scrollWidth <= innerWidth + 1`), "no sideways scroll of the page");
    ok(errs.length === 0, "no script error", errs.join(" | "));
  } finally { Ch.close?.(); }
}
if (process.env.ONLY !== "phone") await run("desktop", 1440, 900, false);
if (process.env.ONLY !== "desktop") await run("phone", 390, 844, true);
console.log(`calendar: ${fails ? fails + " to fix" : "all good"}`);
process.exit(fails ? 1 : 0);

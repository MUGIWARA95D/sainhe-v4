/* The calendar of the Dashboard: the next results of the companies, and the link that puts every date in Apple or Google.
 *   node tests_front/test_calendar.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.pages.dev").replace(/\/$/, "");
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

    await s("Page.navigate", { url: `${URL0}/` }); await until(`q("#liq-strip .cal-add")`); await sleep(500);
    const host = new URL(URL0).host, files = {};
    for (const f of ["all", "companies", "institutions"]) { const r = await fetch(`${URL0}/calendar/${f}.ics`); files[f] = r.ok ? await r.text() : ""; }
    const count = (f) => (files[f].match(/BEGIN:VEVENT/g) || []).length, R = await (await fetch(`${URL0}/data/stock/results.json`)).json();
    ok(count("all") > 0 && count("all") === count("companies") + count("institutions"), "the three calendar files are published and add up", JSON.stringify([count("all"), count("companies"), count("institutions")]));
    ok(count("companies") === R.results.length, "every date the companies gave is in the file", `${count("companies")} of ${R.results.length}`);
    const L = await js(`return a(".cal-add a").map(x=>[x.textContent.trim(),x.href])`);
    ok(L[0]?.[1] === `webcal://${host}/calendar/all.ics`, "Apple: the link opens the Calendar app on this very site", JSON.stringify(L));
    const g = new URL(L[1]?.[1] || "http://x"); ok(g.host === "calendar.google.com" && g.searchParams.get("cid") === `webcal://${host}/calendar/all.ics`, "Google: the link hands over the same address", L[1]?.[1]);
    ok(L[2]?.[1].endsWith("/calendar/all.ics"), "the file can be downloaded too");
    const C = await js(`return a("#next-results .liq-card").map(c=>[c.querySelector(".liq-card-label").textContent,c.querySelector(".liq-card-val").textContent,c.querySelector("a")?.href||""])`);
    ok(C.length > 0 && C.length <= 6 && C.every((c) => /\d/.test(c[1]) && c[2].startsWith("https://")), `the next results, one card each, with their source (${C.length})`, JSON.stringify(C));
    ok(!(await js(`return q("#next-results details").open`)), "the full list stays closed");
    await js(`q("#next-results summary").click()`); await sleep(300);
    const all = await js(`return q("#next-results details").innerText`), today = new Date().toISOString().slice(0, 10);
    ok(R.results.filter((r) => r.date >= today).length === await js(`return a("#next-results .cal-row").length`), "opened, it holds every date to come");
    ok(R.none.length > 0 && await js(`return a("#next-results .cal-none a").length`) === R.none.length && /N\/D/.test(all), `the companies without a date are named, with the reason (${R.none.length})`);
    ok(await js(`return a("#next-results a,.cal-add a").every(x=>{const r=x.getBoundingClientRect();return r.height>=24||!r.height})`), "every link is easy to touch");
    ok(await js(`return document.documentElement.scrollWidth <= innerWidth + 1`), "no sideways scroll of the page");
    ok(errs.length === 0, "no script error", errs.join(" | "));
  } finally { Ch.close?.(); }
}
if (process.env.ONLY !== "phone") await run("desktop", 1440, 900, false);
if (process.env.ONLY !== "desktop") await run("phone", 390, 844, true);
console.log(`calendar: ${fails ? fails + " to fix" : "all good"}`);
process.exit(fails ? 1 : 0);

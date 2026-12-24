/* The News section: the world of the last 24 hours, and « Coming up », the next days that open into a month where every date is on its day.
 *   node tests_front/test_calendar.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, "");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let fails = 0;
const ok = (c, name, why = "") => { fails += !c; console.log(c ? "✓" : "✗", name, c ? "" : why); };

async function run(name, w, h, touch, busy = 0) {
  const Ch = await openChrome(), errs = [];
  try {
    const { targetId } = await Ch.send("Target.createTarget", { url: "about:blank" }), { sessionId: X } = await Ch.send("Target.attachToTarget", { targetId, flatten: true });
    Ch.on((m) => { if (m.sessionId === X && m.method === "Runtime.exceptionThrown") errs.push(m.params.exceptionDetails.exception?.description?.slice(0, 200) || m.params.exceptionDetails.text); });
    const s = (m, p) => Ch.send(m, p, X); await s("Runtime.enable"); await s("Page.enable");
    await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch });
    await s("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" });
    const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)];${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
    const until = async (e, n = 150) => { for (let i = 0; i < n; i++) { if (await js(`return !!(${e})`).catch(() => false)) return true; await sleep(100); } return false; };
    console.log(`── ${name} ${w}×${h}${busy ? `, ${busy} results on one day` : ""}`);
    if (busy) {      // results season: the same page, with that many invented results on the day of the third date
      await s("Fetch.enable", { patterns: [{ urlPattern: "*/js/*.js", requestStage: "Response" }] });
      Ch.on(async (m) => { if (m.sessionId !== X || m.method !== "Fetch.requestPaused") return; const id = m.params.requestId, b = await s("Fetch.getResponseBody", { requestId: id });
        const t = (b.base64Encoded ? Buffer.from(b.body, "base64").toString() : b.body).replace(/const A = (\{"events".*?\}), \$ = s/s, (_, j) => { const A = JSON.parse(j), d = A.events[2]; for (let i = 0; i < busy; i++) A.events.splice(3, 0, { ...d, kind: "company", name: "Company " + i }); return `const A = ${JSON.stringify(A)}, $ = s`; });
        await s("Fetch.fulfillRequest", { requestId: id, responseCode: 200, responseHeaders: [{ name: "Content-Type", value: "text/javascript" }], body: Buffer.from(t).toString("base64") }); });
      await s("Page.navigate", { url: `${URL0}/` }); await until(`q("#ag-next .ag-n")`); await js(`q("#ag-open").click()`); await sleep(500);
      const at = `a("#ag-grid button.ag-b").sort((x,y)=>parseInt(y.querySelector(".ag-k").textContent)-parseInt(x.querySelector(".ag-k").textContent))[0]`, n = await js(`return parseInt(${at}.querySelector(".ag-k").textContent)`);
      ok(n > busy, `the day holds its ${n} dates`); if (!touch) ok(await js(`const c=${at}.parentElement;return c.querySelectorAll(".ag-e").length+parseInt(c.querySelector(".ag-plus").textContent)`) === n, "names in the square, then how many more");
      await js(`${at}.click()`); await sleep(200); ok(await js(`return a("#ag-list .ag-e").length`) === n, "a click names them all under the month");
      ok(await js(`return document.documentElement.scrollWidth<=innerWidth+1&&a("#ag-cal a,#ag-cal button").every(e=>{const r=e.getBoundingClientRect();return !r.width||(r.right<=innerWidth&&r.left>=0)})`), "nothing out of the screen"); ok(!errs.length, "no script error", errs.join(" | ")); return;
    }

    await s("Page.navigate", { url: `${URL0}/` }); await until(`q("#ag-next .ag-n")`); await sleep(500);
    // the world
    const lab = (z) => js(`return +q('.nw-lab[data-r="${z}"] .nw-n').textContent`), rows = () => js(`return a("#news-scroll .news-item").length`);
    for (const [z, t] of [["USA", "usa"], ["EU", "eu"], ["ASIE", "asie"], ["GLOBAL", "global"]]) {
      await js(`q("#news-tab-${t}").click();q("#news-scroll .nw-more")?.click()`); const n = await lab(z), shown = await rows();
      ok(n <= shown && (!n || await js(`return ${z === "GLOBAL"}||q('.nw-land[data-r="${z}"]').classList.contains("on")`)), `${z}: the map counts ${n}, the list shows ${shown}`);
    }
    const chip = await js(`const b=q("#nw-places button");if(!b)return null;const n=+b.querySelector("span").textContent;b.click();q("#news-scroll .nw-more")?.click();const r=[n,a("#news-scroll .news-item").length,q("#nw-places [aria-pressed=true]")?.textContent];q("#nw-places [aria-pressed=true]").click();return r`);
    ok(!chip || chip[0] === chip[1], chip ? `a place shows its own headlines (${chip[2]})` : "no place named today", JSON.stringify(chip));
    ok(await js(`return a(".nw-pts circle").every(c=>+c.getAttribute("cx")>100&&+c.getAttribute("cx")<930)`), "every circle is on the map");
    // the calendar
    ok(await js(`return q("#ag-cal").hidden&&q("#ag-next").offsetHeight>0`), "closed: the next days in a few squares"); const tall = await js(`return q("#nw-main").offsetHeight`);
    await js(`q("#ag-open").click()`); await sleep(600);
    ok(await js(`return !q("#ag-cal").hidden&&q("#ag-open").getAttribute("aria-expanded")==="true"&&q("#nw-main").offsetHeight<2&&q("#nw-main").inert`) && tall > 300, "a click: the calendar takes the place of the headlines");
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
    const days = `a("#ag-grid .ag-c .ag-b[data-d]")`, tab = async (k) => { await js(`q('#ag-tabs [data-k="${k}"]').click()`); await sleep(80); };
    /* every month from the first: each date of the grid, with the names of its square, and the list of a day chosen */
    const read = () => js(`const L=[];while(!q("#ag-prev").disabled)q("#ag-prev").click();for(let i=0;i<30;i++){for(const d of ${days}.map(b=>b.dataset.d)){q('#ag-grid [data-d="'+d+'"]').click();const n=+q('#ag-grid [data-d="'+d+'"] .ag-k').textContent;a("#ag-list .ag-e").forEach(e=>L.push([q("#ag-list time").dateTime,e.dataset.k,e.innerText,e.href,e.title,n,d]));q('#ag-grid [data-d="'+d+'"]').click()}if(q("#ag-fwd").disabled)break;q("#ag-fwd").click()}while(!q("#ag-prev").disabled)q("#ag-prev").click();return L`);
    const full = await read(), n = (k) => full.filter((e) => e[1] === k).length;
    ok(full.length > 4 && full.every((e, i) => e[0] === e[6] && e[0] >= today && (!i || e[0] >= full[i - 1][0])), `every date on its day, none in the past (${full.length})`, JSON.stringify(full.slice(0, 3)));
    ok(full.every((e) => e[2].split("\n").length === 2 && e[3].startsWith("https://") && /^Date given by .+, read on 20/.test(e[4])), "each line: who, what, a link to its source and the day it was read", JSON.stringify(full.find((e) => !e[3].startsWith("https://"))));
    ok(full.every((e) => e[5] === full.filter((x) => x[0] === e[0]).length), "the number written on a day is the number of its dates");
    ok(n("company") === co && n("economy") > 20, "month after month, it holds every date to come", JSON.stringify([n("company"), co, n("economy")]));
    await tab("company"); const c = await read(); await tab("economy"); const e = await read();
    ok(c.length === co && c.every((x) => x[1] === "company") && e.length === n("economy") && e.every((x) => x[1] === "economy"), "the companies alone, then the economy alone", JSON.stringify([c.length, e.length]));
    ok(!(await js(`return q("#ag-list details")`)), "the economy alone: no word about companies without a date");
    await tab(""); ok(!(await js(`return q("#ag-list details").open`)), "the companies without a date stay folded"); await js(`q("#ag-list summary").click()`); await sleep(120);
    ok(D.none.length > 0 && await js(`return a("#ag-list details a,#ag-list details p span").length`) === D.none.length && /N\/D/.test(await js(`return q("#ag-list details").innerText`)), `they are named, with the reason (${D.none.length})`);
    ok(await js(`return a("#ag a,#ag button,#ag summary").every(x=>{const r=x.getBoundingClientRect();return r.height>=24||!r.height})`), "every link is easy to touch");
    ok(!(await js(`return q("#liq-strip .cal-add")||/Next official dates|Next results/.test(q("#liq-strip")?.textContent||"")`)), "nothing left of it under the macro figures");
    const seen = await js(`return [a("#ag-grid .ag-in .ag-e").filter(e=>e.offsetHeight).length,a("#ag-list .ag-day .ag-e").filter(e=>e.offsetHeight).length]`);
    ok(touch ? !seen[0] && seen[1] > 0 : seen[0] > 0, touch ? "a phone: numbers in the squares, the whole month named below" : "a computer: every name in its square", JSON.stringify(seen));
    ok(await js(`return document.documentElement.scrollWidth <= innerWidth + 1`), "no sideways scroll of the page");
    await js(`q("#ag-open").focus();q("#ag-open").dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",bubbles:true}))`); await sleep(500);
    ok(await js(`return q("#ag-cal").hidden&&q("#nw-main").offsetHeight>300&&!q("#nw-main").inert`), "Escape closes it, the headlines are back");
    ok(errs.length === 0, "no script error", errs.join(" | "));
  } finally { Ch.close?.(); }
}
if (process.env.ONLY !== "phone") { await run("desktop", 1440, 900, false); await run("desktop", 1440, 900, false, 20); }
if (process.env.ONLY !== "desktop") { await run("phone", 390, 844, true); await run("phone", 390, 844, true, 20); }
console.log(`calendar: ${fails ? fails + " to fix" : "all good"}`);
process.exit(fails ? 1 : 0);

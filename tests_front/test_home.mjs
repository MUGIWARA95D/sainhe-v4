/* My desk and the decks of the Dashboard, used as a reader would: clicks, keys, swipes, on a desktop and on a phone;
 * and every figure on a card compared with the facts the site publishes.
 *   node tests_front/test_home.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const LOCAL = /127\.0\.0\.1|localhost/.test(URL0);           // a local render has no market data: figures are checked online only
let bad = 0;
const J = async (p) => (await fetch(URL0 + p)).json();
const [D, M, S, V] = await Promise.all(["/data/decks.json", "/data/facts/market.json", "/data/facts/sectors.json", "/data/stock/valuation_map.json"].map(J)).catch(() => [null]);
if (!D) { console.log("home: /data/decks.json is absent"); process.exit(1); }
{ // the cards say what the site says
  const say = (t, c, i = "") => { if (!c) bad++; console.log(`${c ? "✓" : "✗"} ${t}${c ? "" : "  → " + JSON.stringify(i)}`); }, strip = (s) => s.toLowerCase().replace(/ pts?$| per usd$/, "");
  const I = Object.fromEntries(M.indicators.map((x) => [x.id.slice(6), x]));
  const off = Object.entries(D.macro).filter(([k, c]) => strip(c.v) !== strip(I[k].display) || c.s !== I[k].source || !c.d.endsWith(I[k].observation_date || I[k].as_of.slice(0, 10)));
  say(`${Object.keys(D.macro).length} macro cards = published facts (figure, source, date)`, (LOCAL || Object.keys(D.macro).length >= 30) && !off.length, off.slice(0, 3));
  const so = D.sectors.filter((s) => { const r = S.sectors.find((x) => x.sector === s.n).regions; return Object.entries(s.r).some(([z, f]) => f.v !== r[z].returns.ret_3m || f.y !== r[z].returns.ret_1y || f.a !== r[z].above_200d_average || f.e !== r[z].etf); });
  say(`${D.sectors.length} sector cards = published facts`, (LOCAL || D.sectors.length === 16) && !so.length, so.map((x) => x.n));
  const n0 = (v) => (typeof v === "number" ? v : null);
  const co = D.companies.filter((c) => { const r = V.rows.find((x) => x.ticker === c.t); return c.p !== r.price || c.ig !== n0(r.implied_growth) || (c.sg !== null && c.sg !== r.sgr) || c.ro !== String(r.roic_years_above_wacc || "N/D"); });
  say(`${D.companies.length} company cards = valuation map`, D.companies.length === V.rows.length && !co.length, co.map((x) => x.t));
  const bare = D.companies.filter((c) => c.n === c.t).map((c) => c.t); say("every company has its name", !bare.length, bare);
  const words = JSON.stringify(D.macro).match(/\b(buy|sell|should|undervalued|overvalued)\b/i); say("no advice on a card", !words, words);
}

async function run(name, w, h, touch) {
  const C = await openChrome(), lines = [], errs = [];
  try {
    const { targetId } = await C.send("Target.createTarget", { url: "about:blank" }), { sessionId: X } = await C.send("Target.attachToTarget", { targetId, flatten: true });
    C.on((m) => { if (m.sessionId === X && m.method === "Runtime.exceptionThrown") errs.push(m.params.exceptionDetails.exception?.description?.slice(0, 200) || m.params.exceptionDetails.text); });
    const s = (m, p) => C.send(m, p, X); await s("Runtime.enable"); await s("Page.enable"); await s("Network.enable"); await s("Emulation.setFocusEmulationEnabled", { enabled: true });
    await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch }); await s("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
    await s("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" });
    const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)],vis=e=>{const b=e.getBoundingClientRect();return b.width>0&&b.height>0&&getComputedStyle(e).visibility!=="hidden"&&!e.closest("[inert]")};${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
    const ready = async () => { for (let i = 0; i < 120 && !(await js(`return !!q("#dk-decks .dk-pin,#dk-decks .dk-empty")`)); i++) await sleep(100); await sleep(500); };
    const load = async (path) => { await s("Page.navigate", { url: "about:blank" }); await s("Page.navigate", { url: URL0 + path }); await ready(); };
    const at = async (sel) => js(`const e=q(${JSON.stringify(sel)});if(!e)return null;e.scrollIntoView({block:"center",inline:"center",behavior:"instant"});await new Promise(r=>setTimeout(r,120));const b=e.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2,t=document.elementFromPoint(x,y);return{x,y,hit:!!t&&(e===t||e.contains(t))}`);
    const mouse = (type, x, y) => s("Input.dispatchMouseEvent", { type, x, y, button: "left", buttons: type === "mouseReleased" ? 0 : 1, clickCount: 1 });
    const click = async (sel) => { const p = await at(sel); if (!p) throw new Error("absent: " + sel); if (!p.hit) throw new Error("covered: " + sel); await mouse("mousePressed", p.x, p.y); await mouse("mouseReleased", p.x, p.y); await sleep(250); };
    const pick = async (k) => { if (await js(`return vis(q("#dk-tabs"))`)) await click(`[data-tab=${k}]`); };      // on a phone one deck shows at a time
    const key = async (k) => { for (const type of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type, key: k, code: k, windowsVirtualKeyCode: { Escape: 27, ArrowLeft: 37, ArrowRight: 39 }[k] }); await sleep(250); };
    const ok = (t, c, i = "") => { if (!c) bad++; lines.push(`${c ? "✓" : "✗"} ${t}${c ? "" : "  → " + JSON.stringify(i)}`); };
    const tryIt = async (t, f) => { try { await f(); } catch (e) { ok(t, false, e.message); } };
    const ids = `a("#dk-desk .dk-card").map(c=>c.dataset.id).join()`, start = D.macro.vix ? "m:vix,m:erp,m:hy_oas_us" : "";
    const layout = async (where) => { const r = await js(`return{over:document.documentElement.scrollWidth-innerWidth,small:a("#dk button,#dk a").filter(vis).filter(e=>Math.min(e.getBoundingClientRect().height,e.getBoundingClientRect().width)<43.5).map(e=>e.textContent.slice(0,20)),
      cut:a("#dk .dk-card").filter(vis).filter(c=>{const f=c.querySelector(".dk-f");return f.scrollHeight>f.clientHeight+1||[...f.querySelectorAll("*")].some(x=>x.scrollWidth>x.clientWidth+1&&getComputedStyle(x).display!=="inline"&&!x.closest(".dk-sc"))}).map(c=>c.dataset.id),bad:/undefined|NaN|null|Infinity|N of D/.test(q("#dk").textContent)}`);
      ok(`${where}: nothing overflows, is cut, too small or undefined`, r.over <= 0 && !r.small.length && !r.cut.length && !r.bad, r); };

    await load("/"); await layout("desk and decks");
    ok("six decks, three starting cards, and the seven sections still below", await js(`return a(".dk-deck").length===${D.decks.length}&&${ids}==="${start}"&&["macro","indices","news","sectors","rotation","portfolio","ownership"].every(x=>q("#nav-"+x))`), await js(`return ${ids}`));
    await tryIt("today", async () => {
      const r = await js(`return a("#today .td-row").map(e=>({h:e.getAttribute("href"),v:e.querySelector(".td-v").textContent.trim(),d:e.querySelector(".td-d")?.textContent||"",ph:e.getBoundingClientRect().height,cut:e.scrollWidth>e.clientWidth+1}))`);
      ok("today: seven sections in the order of the page, one figure each, targets of 44 px, nothing cut", r.map((x) => x.h.slice(5)).join() === "macro,indices,news,sectors,rotation,portfolio,ownership" && r.every((x) => x.v && x.ph >= 44 && !x.cut), r);
      const T = await Promise.all(["macro", "indices", "rotation", "portfolio"].map((f) => J(`/data/${f}.json`))).then((l) => l.map((x) => x.data)), n = (v) => +v.match(/[+−-]?\d+\.\d+(?=%)/)[0].replace("−", "-"), near = (v, x) => (x == null ? v === "N/D" : Math.abs(n(v) - x * 100) < .0051);
      const gs = T[1].par_region.USA.find((x) => x.ticker === "^GSPC"), b = T[2].breadth, t = T[3].tickers;
      ok("today: the figures are those of the data published with the page", LOCAL || (near(r[0].v, T[0].erp.value) && near(r[1].v, gs.chg_pct) && r[1].d === gs.change_days && r[4].v === `${b.count_above} of ${b.count_total}` && r[5].v === `${t.filter((x) => x.above_dma200 === 1).length} of ${t.length}`), r);
      const lost = []; for (const x of r) { await js(`scrollTo({top:0,behavior:"instant"})`); await click(`#today [href="${x.h}"]`); await sleep(1300); const y = await js(`return Math.round(q("${x.h}").getBoundingClientRect().top)`); if (y < -40 || y > h * .5) lost.push([x.h, y]); }
      ok("today: each row leads to its section", !lost.length, lost); await load("/"); });
    await tryIt("one deck on a phone", async () => { const seen = () => js(`return a(".dk-deck").filter(vis).map(e=>e.dataset.deck).join()`), tabs = await js(`return vis(q("#dk-tabs"))`);
      ok("decks side by side on a wide screen, one at a time on a phone", w > 680 ? !tabs && (await seen()).split(",").length === D.decks.length : tabs && (await seen()) === D.decks[0][0], await seen());
      if (w <= 680) { const f = []; for (const [k] of D.decks) { await pick(k); if ((await seen()) !== k || !(await js(`return q("[data-tab=${k}]").getAttribute("aria-pressed")==="true"&&a('#dk-tabs [aria-pressed="true"]').length===1`))) f.push(k); } ok("each button shows its deck", !f.length, f);
        ok("my desk slides sideways: every card in one row", await js(`const y=a(".dk-slot").map(e=>Math.round(e.getBoundingClientRect().top));return new Set(y).size===1&&q("#dk-desk").scrollWidth>q("#dk-desk").clientWidth`));
        const off = await js(`const f=[];for(const b of a("#dk-desk button:not(:disabled)")){b.focus();await new Promise(r=>setTimeout(r,250));const x=b.getBoundingClientRect();if(x.left<0||x.right>innerWidth)f.push(b.getAttribute("aria-label"))}return f`); ok("a button of the desk reached with the keyboard is on the screen", !off.length, off); } });
    await tryIt("deck", async () => { const k = D.decks[1][0], id = D.decks[1][2], t = () => js(`return q("[data-deck=${k}] .dk-card").dataset.id`); await pick(k); await click(`[data-deck=${k}] [data-mv="1"]`); ok("next card", (await t()) === id[1], await t()); await key("ArrowRight"); ok("arrow key on a deck turns the deck, not the page", (await t()) === id[2] && (await js("return location.pathname")) === "/", await t()); });
    await tryIt("swipe", async () => { await pick("company"); const p = await at("[data-deck=company] .dk-pile"); await mouse("mousePressed", p.x + 60, p.y); await mouse("mouseMoved", p.x - 60, p.y); await mouse("mouseReleased", p.x - 60, p.y); await sleep(400);
      ok("a swipe goes to the next card without turning it", await js(`return q("[data-deck=company] .dk-nav span").textContent.startsWith("2 of")&&!q("[data-deck=company] .dk-card.flip")&&location.pathname==="/"`)); });
    await tryIt("flip", async () => { await pick("risk"); await click("[data-deck=risk] .dk-f [data-flip]"); await sleep(700); ok("a card turns: source and date, focus follows", await js(`const c=q("[data-deck=risk] .dk-card");return c.classList.contains("flip")&&c.querySelector(".dk-f").inert&&/Source/.test(c.querySelector(".dk-b").textContent)&&c.querySelector(".dk-b").contains(document.activeElement)`)); });
    await tryIt("spread", async () => { for (const [d, , l] of D.decks) { await pick(d); await click(`[data-deck=${d}] [data-spread]`); await sleep(300); ok(`${d}: ${l.length} cards spread, one deck at a time`, await js(`return a("[data-deck=${d}] .dk-card").length===${l.length}&&a(".dk-deck.spread").length===1`)); await layout(d + " spread"); }
      ok("a company card opens its file", await js(`return q("[data-deck=company] .dk-b a").getAttribute("href").startsWith("/stock-analysis#file=")`)); await click("[data-deck=company] [data-spread]"); });
    await tryIt("desk", async () => { await pick("company"); await click("[data-deck=company] .dk-pin"); ok("a star keeps a card on the desk", (await js(`return a("#dk-desk .dk-card").length`)) === 4); const last = await js(`return a("#dk-desk .dk-card")[3].dataset.id`); await click('.dk-slot:nth-child(4) [data-sh="-1"]'); await load("/"); ok("order and cards survive a reload", (await js(`return a("#dk-desk .dk-card")[2].dataset.id`)) === last);
      for (let i = 0; i < 4; i++) await click("#dk-desk .dk-pin"); ok("an empty desk explains itself", await js(`return /star a card/.test(q("#dk-desk").textContent)&&q("[data-present]").disabled`)); await load("/"); ok("an empty desk stays empty", await js(`return !${ids}`)); await click("[data-reset]"); ok("start over", (await js(`return ${ids}`)) === start); });
    await tryIt("present", async () => { await click("[data-present]"); const n = () => js(`return q("#dk-pn").textContent`); ok("presentation opens", (await n()) === "1 of 3"); await layout("presentation"); await key("ArrowRight"); ok("arrow key inside it", (await n()) === "2 of 3" && (await js("return location.pathname")) === "/", await n()); await click("#dk-pz .dk-pin"); await click('[data-pr="1"]'); ok("taking a star off inside it does not break it", (await n()) === "3 of 3", await n()); await key("Escape"); ok("Escape closes it", await js(`return !q("#dk-pr").open`)); await click("[data-reset]"); });
    await tryIt("present, phone on its side", async () => { await s("Emulation.setDeviceMetricsOverride", { width: 844, height: 390, deviceScaleFactor: 1, mobile: true }); await click("[data-present]"); const r = await js(`const b=e=>q(e).getBoundingClientRect(),d=q("#dk-pr");d.scrollTop=0;return{top:b("#dk-pz .dk-card").top,bottom:b("#dk-pz .dk-card").bottom,close:b('[data-pr="x"]').bottom,h:innerHeight}`);
      ok("present on a phone held sideways: card, arrows and Close all on screen", r.top >= 0 && r.bottom <= r.h && r.close <= r.h, r); await key("Escape"); await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch }); });
    await tryIt("no storage", async () => { await js(`Storage.prototype.setItem=()=>{throw new Error("refused")}`); await pick("company"); await click("[data-deck=company] .dk-pin"); ok("a browser that refuses to keep the desk: said to the reader", /this visit/.test(await js(`return q("#dk-toast").textContent`))); });
    await tryIt("shared", async () => { await load("/#desk=c%3AKO,m%3Avix,x%3Azz,%E0%A4%A,m%3Atoto,m%3AtoString,s%3A__proto__,cxKO"); ok("a shared desk opens, wrong ids ignored, and says so", await js(`return ${ids}==="c:KO,m:vix"&&!q("#dk-shared").hidden&&JSON.parse(localStorage.sainhe_desk).length===3`), await js(`return ${ids}`)); await click("[data-mine]"); ok("back to my desk", await js(`return ${ids}==="${start}"&&q("#dk-shared").hidden&&!location.hash`)); });
    await tryIt("page change", async () => { await js(`window._sainheOpen(2)`); await sleep(2500); await js(`window._sainheOpen(0)`); await sleep(1500); await ready(); await pick("company"); await click('[data-deck=company] [data-mv="1"]'); ok("after leaving and coming back, one click = one card", (await js(`return q("[data-deck=company] .dk-nav span").textContent`)).startsWith("2 of")); });
    await tryIt("hostile storage", async () => { await js(`localStorage.sainhe_desk='["<img src=x onerror=window.__x=1>","m:vix",3]'`); await load("/"); ok("a damaged memory does no harm", await js(`return ${ids}==="m:vix"&&!window.__x`)); await js(`localStorage.sainhe_desk="{"`); await load("/"); ok("an unreadable one gives the starting cards", (await js(`return a("#dk-desk .dk-card").length`)) === 3); });
    await tryIt("contrast", async () => { await js(`localStorage.removeItem("sainhe_desk")`); for (const th of ["light", "dark"]) { await js(`localStorage.sainhe_theme="${th}"`); await load("/"); await pick("company"); await js(`q("[data-deck=company] [data-spread]").click()`); await sleep(400);
      const r = await js(`const L=c=>{const v=c.map(x=>{x/=255;return x<=.03928?x/12.92:((x+.055)/1.055)**2.4});return .2126*v[0]+.7152*v[1]+.0722*v[2]},n=c=>c.match(/[\\d.]+/g).map(Number),bg=e=>{for(;e;e=e.parentElement){const v=n(getComputedStyle(e).backgroundColor);if(v.length===3||v[3]===1)return v.slice(0,3)}return[255,255,255]};
        return a("#dk *").filter(e=>vis(e)&&!e.disabled&&[...e.childNodes].some(x=>x.nodeType===3&&x.nodeValue.trim())).map(e=>{const p=L(n(getComputedStyle(e).color).slice(0,3)),b=L(bg(e));return[(Math.max(p,b)+.05)/(Math.min(p,b)+.05),e.className||e.tagName,e.textContent.slice(0,24)]}).filter(x=>x[0]<4.5).slice(0,5)`); ok(`${th}: every text of the cards at 4.5:1 or more`, !r.length, r); } });
    await tryIt("no data", async () => { await s("Network.setBlockedURLs", { urls: ["*/data/decks.json*"] }); await load("/"); ok("figures unreachable: said plainly, the boxes below still work", await js(`return /could not be loaded/.test(q("#dk-decks").textContent)&&q("[data-reset]").disabled&&!!q("#nav-macro")`)); });
    ok("0 script errors", !errs.length, errs);
    console.log(`── ${name} ${w}×${h}: ${lines.filter((l) => l[0] === "✓").length}/${lines.length}\n` + lines.filter((l) => l[0] === "✗").join("\n"));
  } finally { await C.close(); }
}
await Promise.all([run("desktop", 1440, 900, false), run("phone", 390, 844, true)]);
console.log(bad ? `home: ${bad} to fix` : "home: all good"); process.exit(bad ? 1 : 0);

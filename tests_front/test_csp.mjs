/* Scripts in files, strict policy (23 Dec 2026): no script written inside a page, « script-src 'self' » and nothing looser, and a site
 * that still works under it: opened directly, after a swipe from page to page and back, on a computer and on a phone.
 *   node tests_front/test_csp.mjs [url]     serve.py sends the headers of output/_headers, as Cloudflare Pages does */
import { openChrome } from "./content_contract.mjs";

const BASE = (process.argv[2] || "http://localhost:7723").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const PAGES = ["/", "/stock-analysis", "/learn", "/contact"], SIZES = [["computer", 1440, 900], ["phone", 390, 844]];
let bad = 0; const ok = (n, c, i = "") => { if (!c) bad++; console.log(`${c ? "✓" : "✗"} ${n}${c ? "" : " — " + (typeof i === "string" ? i : JSON.stringify(i)).slice(0, 700)}`); };

/* what the browser says when something is refused or breaks */
const SPY = `try{localStorage.setItem("sainhe_onboarded","1")}catch(e){};window.__refused=[];document.addEventListener("securitypolicyviolation",e=>__refused.push(e.violatedDirective+" "+(e.blockedURI||"inline")+" "+e.sourceFile+":"+e.lineNumber));
new MutationObserver((l,o)=>{if(document.body){window.__first=document.documentElement.dataset.theme+" "+document.documentElement.dataset.ci;o.disconnect()}}).observe(document,{childList:true,subtree:true})`;
/* what a page shows once every part of it has been scrolled into view: the same after a swipe as when it is opened */
const STATE = async () => { const wait = (ms) => new Promise((r) => setTimeout(r, ms)), n = (s) => document.querySelectorAll(s).length, end = Date.now() + 40000;      // just after a publication the first reader waits longer (24 Dec 2026)
  for (let y = 0; y < document.documentElement.scrollHeight; y += 800) { scrollTo({ top: y, behavior: "instant" }); await wait(40); }
  while (document.getElementById("sa-sec-lab") && !(n("#sa-rows .sa-row") && Chart.getChart(document.getElementById("sa-mc") || "")) && Date.now() < end) await wait(100);
  while (document.getElementById("ow-sectors") && !n("#ow-sectors button") && Date.now() < end) await wait(100);      // the ownership map reads its data once it is near the screen (31 Dec 2026)
  await wait(500); scrollTo({ top: 0, behavior: "instant" });
  return { path: location.pathname, charts: [...document.querySelectorAll("#main canvas")].filter((c) => Chart.getChart(c)).length, map: n("#mm-svg circle"), outline: n("#mm-list details"), rows: n("#main tr"), buttons: n("#main button"),
    worker: document.getElementById("sa-mc") ? window._saMCWorker instanceof Worker : "none", inline: [...document.scripts].filter((s) => !s.src && !/json/.test(s.type)).length,
    handlers: [...document.querySelectorAll("*")].flatMap((e) => [...e.attributes].filter((a) => /^on/i.test(a.name) || /^\s*javascript:/i.test(a.value)).map((a) => e.tagName + " " + a.name)) }; };

/* 1. the files and the headers */
for (const p of [...PAGES, "/404"]) {
  const r = await fetch(BASE + p), h = await r.text(), csp = r.headers.get("content-security-policy") || "", src = (/(?:^|;)\s*script-src ([^;]*)/.exec(csp) || [])[1]?.trim();
  ok(`${p}: script-src is 'self' and nothing else`, src === "'self'", csp || "no policy sent");
  const files = [...h.matchAll(/<script\b[^>]*\bsrc="(\/js\/[^"]+)"[^>]*>/g)];
  ok(`${p}: its scripts are files named by their content, run in the order of the page`, files.length > 5 && files.every((m) => /\/js\/[\w-]+\.[0-9a-f]{12}\.js$/.test(m[1]) && !/\b(async|defer)\b/.test(m[0])), files.length + " files");
  const got = await Promise.all([...new Set(files.map((m) => m[1]))].map(async (u) => { const x = await fetch(BASE + u); await x.arrayBuffer(); return [u, x.status, x.headers.get("cache-control") || ""]; }));
  ok(`${p}: each file is there and kept one year`, got.length > 5 && got.every(([, s, c]) => s === 200 && /max-age=31536000/.test(c) && /immutable/.test(c)), got.filter(([, s, c]) => s !== 200 || !/immutable/.test(c)).slice(0, 4));
}

/* 2. in the browser */
const ch = await openChrome();
async function tab(w, h, before = "") {
  const { browserContextId } = await ch.send("Target.createBrowserContext"), { targetId } = await ch.send("Target.createTarget", { url: "about:blank", browserContextId }), { sessionId: S } = await ch.send("Target.attachToTarget", { targetId, flatten: true });
  const s = (m, p) => ch.send(m, p, S), said = [];
  ch.on((m) => { if (m.sessionId !== S) return; const p = m.params;
    if (m.method === "Runtime.exceptionThrown") said.push("exception " + (p.exceptionDetails.exception?.description || p.exceptionDetails.text).split("\n")[0]);
    if (m.method === "Runtime.consoleAPICalled" && /error|assert/.test(p.type)) said.push("console " + p.args.map((a) => a.value || a.description).join(" "));
    if (m.method === "Log.entryAdded" && p.entry.level === "error") said.push("log " + p.entry.text + " " + (p.entry.url || "")); });
  for (const d of ["Page", "Runtime", "Log", "Network"]) await s(d + ".enable");
  await s("Emulation.setFocusEmulationEnabled", { enabled: true }); await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: w < 800 }); await s("Emulation.setTouchEmulationEnabled", { enabled: w < 800 });
  await s("Page.addScriptToEvaluateOnNewDocument", { source: before + SPY });
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
  const until = async (e, ms = 12000) => { for (const t = Date.now(); Date.now() - t < ms; await sleep(60)) if (await js(`return !!(${e})`).catch(() => false)) return true; return false; };
  const open = async (p) => { await s("Page.navigate", { url: BASE + p }); await until(`document.readyState==="complete"&&location.pathname===${JSON.stringify(p)}`); await until(`getComputedStyle(document.getElementById("intro-ov")||document.head).display==="none"`, 5000); };
  const swipe = async (dir) => { if (w > 800) for (const type of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type, key: dir > 0 ? "ArrowRight" : "ArrowLeft", code: dir > 0 ? "ArrowRight" : "ArrowLeft", windowsVirtualKeyCode: dir > 0 ? 39 : 37 });
    else await js(`const at=(x)=>[new Touch({identifier:1,target:document.body,clientX:x,clientY:300})];document.body.dispatchEvent(new TouchEvent("touchstart",{bubbles:true,touches:at(195)}));document.body.dispatchEvent(new TouchEvent("touchend",{bubbles:true,changedTouches:at(${195 - dir * 90})}))`); };     // played in the page: Chrome's own « back » gesture would take the finger
  const arrive = (p) => until(`location.pathname===${JSON.stringify(p)}&&document.getElementById("main").style.opacity!=="0"&&getComputedStyle(document.getElementById("main")).opacity==="1"`);      // the engine sets 0 for the swap, then 1 when a new swipe is welcome
  const state = () => js(`return (${STATE})()`), quiet = async () => [...said, ...(await js("return window.__refused").catch(() => []))];
  return { s, js, until, open, swipe, arrive, state, quiet, close: () => ch.send("Target.disposeBrowserContext", { browserContextId }) };
}

async function size([name, w, h]) {
  const direct = {};
  // one page at a time, in front: a tab behind another draws nothing on a busy machine, and what waits for the screen (Lab, maps) never comes (31 Dec 2026)
  for (const p of PAGES) { const t = await tab(w, h); await t.s("Page.bringToFront"); await t.open(p); direct[p] = await t.state(); const q = await t.quiet(), d = direct[p];
    ok(`${name} ${p}: opened, nothing refused, no error`, !q.length, q); ok(`${name} ${p}: no script nor handler written in the page`, !d.inline && !d.handlers.length, [d.inline + " inline", ...d.handlers]);
    if (p === "/stock-analysis") ok(`${name}: the 5,000 paths run beside the page, not in it`, d.worker === true, d);
    if (p === "/learn") { for (const [title, sign] of [["Zoom in", 1], ["Zoom out", -1]]) { const k = `+(/scale\\(([\\d.]+)/.exec(document.querySelector("#mm-svg g").getAttribute("transform"))||[0,1])[1]`, a = await t.js(`return ${k}`); await t.js(`document.querySelector('#mm-zoom-btns [title="${title}"]').click()`); await sleep(600); const b = await t.js(`return ${k}`); ok(`${name}: « ${title} » moves the map`, (b - a) * sign > 0, [a, b]); }
      const fit = await t.js(`const g=document.querySelector("#mm-svg g"),a=g.getAttribute("transform");document.querySelector('#mm-zoom-btns [title="Zoom in"]').click();await new Promise(r=>setTimeout(r,500));document.querySelector('#mm-zoom-btns [title="Centre"]').click();await new Promise(r=>setTimeout(r,900));return[a,g.getAttribute("transform")]`), k = fit.map((x) => +/scale\(([\d.]+)/.exec(x)[1]); ok(`${name}: « Centre » brings the whole map back`, k[1] <= k[0] * 1.03, fit); }
    if (p === "/contact") { await t.js(`document.querySelector("#hdr .logo").click()`); ok(`${name}: the logo leads home`, await t.until(`location.pathname==="/"&&document.getElementById("box-macro")`)); ok(`${name}: and opens the book in full`, await t.until(`document.getElementById("intro-ov").style.display==="flex"&&/1\\.2s/.test(document.getElementById("bk-front").style.animation)`, 4000)); }
    await t.close(); }
  ok(`${name}: the pages hold what is compared`, direct["/"].charts > 5 && direct["/learn"].map > 100 && direct["/stock-analysis"].charts > 2 && direct["/"].rows > 20, direct);
  // from page to page and back, then the browser's own « back »
  const t = await tab(w, h); await t.open("/");
  for (const [dir, p] of [[1, "/stock-analysis"], [1, "/learn"], [1, "/contact"], [-1, "/learn"], [-1, "/stock-analysis"], [-1, "/"], [0, null]]) {
    if (dir) await t.swipe(dir); else { await t.js("history.back()"); await sleep(400); }
    const to = p || await t.js("return location.pathname"), there = await t.arrive(to), a = await t.state(), b = direct[to];
    ok(`${name}: ${dir ? "swiped to" : "back to"} ${to}, as when it is opened`, there && JSON.stringify(a) === JSON.stringify(b), [a, b]);
  }
  const q = await t.quiet(); ok(`${name}: seven page changes, nothing refused, no error`, !q.length, q); await t.close();
  // two pages in a hurry on a slow line: the scripts of the page left behind stay out of the next one
  const f = await tab(w, h); await f.open("/"); await sleep(2500); await f.s("Network.emulateNetworkConditions", { offline: false, latency: 250, downloadThroughput: 2e5, uploadThroughput: 1e5 });
  await f.swipe(1); await f.arrive("/stock-analysis"); await f.swipe(1); await f.arrive("/learn"); await f.swipe(1); await f.arrive("/contact"); await f.s("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 }); await sleep(2500);
  const z = await f.quiet(); ok(`${name}: three quick swipes on a slow line, no error`, !z.length && await f.js(`return location.pathname==="/contact"`), z); await f.close();
}
try {
  await Promise.all(SIZES.map(size));
  const d = await tab(1440, 900, `try{localStorage.setItem("sainhe_theme","dark");localStorage.setItem("sainhe_ci","off")}catch(e){};`);
  for (const p of PAGES) { await d.open(p); const f = await d.js("return window.__first"); ok(`${p}: dark theme and hidden (i) marks are set before anything is drawn`, f === "dark off", f); } await d.close();
} finally { await ch.close(); }
console.log(bad ? `scripts in files: ${bad} failed` : "scripts in files: all passed"); process.exit(bad ? 1 : 0);

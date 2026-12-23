/* The chart library is asked only by the pages that draw charts, and it is there before the scripts that need it, however the reader arrives
 * (task unused_code_pct, 23 Dec 2026: 217 KB were read on Contact and on Learn, which draw none).
 *   node tests_front/test_chart_lib.mjs [url]     swipe, arrow keys, links, back button; on a computer and on a phone; at once and after a rest */
import { openChrome } from "./content_contract.mjs";

const BASE = (process.argv[2] || "http://localhost:7723").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const DRAW = ["/", "/stock-analysis"], NONE = ["/learn", "/contact"], LIB = /\/chart\.umd\.min\.js/g;
let bad = 0; const ok = (n, c, i = "") => { if (!c) bad++; console.log(`${c ? "✓" : "✗"} ${n}${c ? "" : " — " + (typeof i === "string" ? i : JSON.stringify(i)).slice(0, 700)}`); };

for (const p of [...DRAW, ...NONE, "/404", "/profile"]) { const h = await (await fetch(BASE + p)).text(), n = (h.match(LIB) || []).length, want = DRAW.includes(p) ? 1 : 0; ok(`${p}: asks for the chart library ${want ? "once" : "never"}`, n === want, n + " times"); }

const C = await openChrome();
/* once every part has been scrolled into view: the charts of the page, and those that are not drawn (no chart, or nothing painted) */
const CHARTS = async () => { const wait = (ms) => new Promise((r) => setTimeout(r, ms)), end = Date.now() + 15000, get = (c) => typeof Chart === "function" && Chart.getChart(c);
  for (let y = 0; y < document.documentElement.scrollHeight; y += 700) { scrollTo({ top: y, behavior: "instant" }); await wait(40); }
  while (document.getElementById("sa-sec-lab") && !(document.querySelector("#sa-rows .sa-row") && get(document.getElementById("sa-mc") || "")) && Date.now() < end) await wait(100);
  await wait(600); scrollTo({ top: 0, behavior: "instant" });
  const L = [...document.querySelectorAll("#main canvas")], vis = L.filter((c) => c.getClientRects().length && c.width && c.height), paint = (c) => c.getContext("2d").getImageData(0, 0, c.width, c.height).data.some((v) => v);
  return { path: location.pathname, n: L.filter(get).length, seen: vis.length, blank: vis.filter((c) => !get(c) || !paint(c)).map((c) => c.id || c.className), lib: typeof Chart }; };

async function tab(w, h) {
  const { browserContextId } = await C.send("Target.createBrowserContext"), { targetId } = await C.send("Target.createTarget", { url: "about:blank", browserContextId }), { sessionId: S } = await C.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => C.send(m, p, S), said = [], touch = w < 800;
  C.on((m) => { if (m.sessionId !== S) return; const p = m.params;
    if (m.method === "Runtime.exceptionThrown") said.push("exception " + (p.exceptionDetails.exception?.description || p.exceptionDetails.text).split("\n")[0]);
    if (m.method === "Runtime.consoleAPICalled" && /error|assert/.test(p.type)) said.push("console " + p.args.map((a) => a.value || a.description).join(" "));
    if (m.method === "Log.entryAdded" && p.entry.level === "error") said.push("log " + p.entry.text + " " + (p.entry.url || "")); });
  for (const d of ["Page", "Runtime", "Log", "Network"]) await s(d + ".enable");
  await s("Emulation.setFocusEmulationEnabled", { enabled: true }); await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch }); await s("Emulation.setTouchEmulationEnabled", { enabled: touch });
  await s("Page.addScriptToEvaluateOnNewDocument", { source: `try{localStorage.setItem("sainhe_onboarded","1")}catch(e){};document.addEventListener("securitypolicyviolation",e=>console.error("refused "+e.violatedDirective+" "+(e.blockedURI||"inline")))` });
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
  const until = async (e, ms = 12000) => { for (const t = Date.now(); Date.now() - t < ms; await sleep(60)) if (await js(`return !!(${e})`).catch(() => false)) return true; return false; };
  const key = async (k, code) => { for (const type of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type, key: k, code: k, windowsVirtualKeyCode: code }); };
  return { s, js, said, open: async (p) => { await s("Page.navigate", { url: BASE + p }); await until(`document.readyState==="complete"&&location.pathname===${JSON.stringify(p)}`); },
    /* played in the page: Chrome's own « back » gesture would take the finger */
    swipe: async (d) => touch ? js(`const at=(x)=>[new Touch({identifier:1,target:document.body,clientX:x,clientY:300})];document.body.dispatchEvent(new TouchEvent("touchstart",{bubbles:true,touches:at(195)}));document.body.dispatchEvent(new TouchEvent("touchend",{bubbles:true,changedTouches:at(${195 - d * 90})}))`) : d > 0 ? key("ArrowRight", 39) : key("ArrowLeft", 37),
    link: (p) => js(`document.querySelector('.hero-chip[href="${p}"]').click()`),
    arrive: (p) => until(`location.pathname===${JSON.stringify(p)}&&getComputedStyle(document.getElementById("main")).opacity==="1"&&document.getElementById("main").style.opacity!=="0"`),
    charts: () => js(`return (${CHARTS})()`), close: () => C.send("Target.disposeBrowserContext", { browserContextId }) };
}
async function size([name, w, h]) {
  const direct = {};
  await Promise.all([...DRAW, ...NONE].map(async (p) => { const t = await tab(w, h); await t.open(p); const r = direct[p] = await t.charts();
    if (DRAW.includes(p)) ok(`${name} ${p}: opened, its ${r.n} charts are drawn`, r.n > 2 && !r.blank.length && r.lib === "function", r); else ok(`${name} ${p}: opened, no chart and no chart library run`, !r.n && r.lib === "undefined", r);
    ok(`${name} ${p}: no error`, !t.said.length, t.said); await t.close(); }));
  const same = (r, p) => r.path === p && r.n === direct[p].n && r.seen === direct[p].seen && !r.blank.length;
  const trip = async (label, from, rest, steps) => { const t = await tab(w, h); await t.open(from); await sleep(rest); const out = [];
    for (const [how, arg, p] of steps) { let to = p; if (how === "back") { await t.js("history.back()"); await sleep(400); to = await t.js("return location.pathname"); } else await t[how](arg);      // the site keeps three steps at most: back leads where the address says
      const there = await t.arrive(to), r = await t.charts(); if (!there || !same(r, to)) out.push([how, to, r, direct[to]]); }
    ok(`${name}, ${label}: every chart drawn at each stop`, !out.length, out); ok(`${name}, ${label}: no error`, !t.said.length, t.said); await t.close(); };
  await Promise.all([
    trip("from Contact, back to Home, forward again, then the back button", "/contact", 2600, [["swipe", -1, "/learn"], ["swipe", -1, "/stock-analysis"], ["swipe", -1, "/"], ["swipe", 1, "/stock-analysis"], ["swipe", 1, "/learn"], ["swipe", 1, "/contact"], ["back"], ["back"]]),
    trip("from Contact by the link to Home, at once", "/contact", 0, [["link", "/", "/"], ["back"], ["link", "/stock-analysis", "/stock-analysis"]]),
    trip("from Contact by the link to Stock Analysis, at once", "/contact", 0, [["link", "/stock-analysis", "/stock-analysis"], ["link", "/", "/"], ["back"]]),
    trip("from Learn by swipe, at once", "/learn", 0, [["swipe", -1, "/stock-analysis"], ["back"], ["link", "/", "/"]])]);
}
try { for (const z of [["computer", 1440, 900], ["phone", 390, 844]]) await size(z); } finally { await C.close(); }
console.log(bad ? `chart library: ${bad} failed` : "chart library: all passed"); process.exit(bad ? 1 : 0);

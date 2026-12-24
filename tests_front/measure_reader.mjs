/* Set B, the reader's side: words, keyboard, unusual screens, no script, no data, slow network, weight of the code.
 *   node tests_front/measure_reader.mjs [url] [path,path]     prints one JSON object {measure: {value, where: [...]}} */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const PAGES = process.argv[3]?.split(",") || ["/", "/stock-analysis", "/learn", "/contact"];
const res = {}, add = (k, l, n = 1) => { const r = (res[k] ||= { value: 0, where: [] }); r.value += n; if (l && r.where.length < 12 && !r.where.includes(l)) r.where.push(l); };
["long_sentences", "hard_reading", "unexplained_terms", "french_left", "double_words", "charts_no_source", "no_focus_ring", "keyboard_traps", "reflow_320", "tablet_overflow", "landscape_covered", "endless_motion", "words_without_script", "long_pages", "broken_without_data", "slow_network_ms", "third_parties", "cookies", "undeclared_storage", "inline_script_kb", "unused_code_pct"].forEach((k) => add(k, null, 0));
const top = (k, v, l) => { if (v > res[k].value) res[k] = { value: v, where: [l] }; };

function words() {
  const out = { long: [], fr: [], twice: [], caps: {}, text: "" }, seen = new Set();
  for (const e of document.querySelectorAll("p,li,dd,td,.lrn-panel-row-val,summary,h1,h2,h3,h4")) { if (e.closest("script,style,noscript,template,nav") || e.querySelector("p,li,dd,td,ul,table")) continue;
    const c = e.cloneNode(true); c.querySelectorAll("br").forEach((b) => b.replaceWith(" \u0001 "));          // <br> leaves no trace in textContent: « …at the end.Then… »
    const lines = c.textContent.replace(/\s+/g, " ").trim(), t = lines.replace(/ ?\u0001 ?/g, " ").replace(/ +/g, " ").trim(); if (t.length < 12 || seen.has(t)) continue; seen.add(t);
    for (const s of lines.split(/(?<=[.!?]["”»)]?) \u0001[ \u0001]*|(?<=(?:[a-z\d%)»"”]|[A-Z]{2}|N\/D)[.!?]["”»)]?) (?=[A-Z]|[a-z]+[A-Z])/).map((x) => x.replace(/[ \u0001]+/g, " "))) { const w = s.split(" ").filter((x) => /[a-z]{2}/i.test(x)); if (w.length > 35) out.long.push(`${w.length} words: ${s.slice(0, 80)}`); if (w.length > 5) out.text += s.replace(/[.!?]*$/, ". "); }
    const f = t.match(/\b(le|la|les|des|une|est|pour|avec|dans|sur|pas|vous|cette|sont|être)\b/gi); if (f && f.length > 2 && f.length / t.split(" ").length > 0.12) out.fr.push(t.slice(0, 80));
    for (const d of e.children.length ? [] : t.matchAll(/\b([a-z]{2,}) \1\b/g)) if (!/^(had|that|very)$/.test(d[1])) out.twice.push(`${d[0]} · ${t.slice(0, 60)}`); }
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);          // text by text: innerText glues neighbours together
  while (w.nextNode()) { const e = w.currentNode.parentElement; if (!e || e.closest("script,style,noscript,template") || !e.checkVisibility()) continue; for (const m of w.currentNode.nodeValue.matchAll(/(?<![\w^.])[A-Z]{3,6}(?![\w.])/g)) out.caps[m[0]] = (out.caps[m[0]] || 0) + 1; }
  // a chart stands in a block that names its source, or its date
  out.charts = [...document.querySelectorAll("svg,canvas")].filter((e) => { const b = e.getBoundingClientRect(); return b.width > 260 && b.height > 110 && e.checkVisibility(); }).filter((e) => { let x = e.parentElement; for (let i = 0; i < 6 && x; i++, x = x.parentElement) if (/source|as of|yahoo|fred|edgar|filing|updated/i.test(x.textContent)) return false; return true; }).map((e) => (e.id || e.parentElement.id || e.parentElement.className || e.tagName).toString().slice(0, 60));
  return out;
}
const syll = (w) => Math.max(1, (w.toLowerCase().replace(/(?:[^laeiouy]es|ed|[^laeiouy]e)$/, "").match(/[aeiouy]{1,2}/g) || []).length);

const C = await openChrome();
async function open(path, w, h, o = {}) {
  const { browserContextId } = await C.send("Target.createBrowserContext"), { targetId } = await C.send("Target.createTarget", { url: "about:blank", browserContextId }), { sessionId: S } = await C.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => C.send(m, p, S);
  const errs = [], hosts = new Set(), off = C.on((m) => { if (m.sessionId !== S) return; if (m.method === "Runtime.exceptionThrown") errs.push((m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).split("\n")[0].slice(0, 120)); if (m.method === "Network.requestWillBeSent") try { hosts.add(new URL(m.params.request.url).host); } catch { /* data: */ } });
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(path + ": " + r.exceptionDetails.exception?.description); return r.result.value; };
  await s("Page.enable"); await s("Runtime.enable"); await s("Network.enable"); await s("Emulation.setFocusEmulationEnabled", { enabled: true }); await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: w < 800 });
  if (!o.motion) await s("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  await s("Page.addScriptToEvaluateOnNewDocument", { source: `try{localStorage.setItem("sainhe_onboarded","1")}catch{};window.__lcp=0;new PerformanceObserver(l=>l.getEntries().forEach(e=>__lcp=e.startTime)).observe({type:"largest-contentful-paint",buffered:true})` });
  if (o.before) await o.before(s);
  await s("Page.navigate", { url: URL0 + path });
  for (let i = 0; i < (o.wait || 200) && !(await js(`return document.readyState==="complete"`).catch(() => false)); i++) await sleep(100);
  await sleep(o.settle || 1500);
  return { s, js, errs, hosts, close: async () => { off(); await C.send("Target.disposeBrowserContext", { browserContextId }); } };
}
const wide = `return document.documentElement.scrollWidth-innerWidth`, host = new URL(URL0).host;
let all = "", caps = {}, stored = new Set();

const JOBS = PAGES.flatMap((p) => [
  async () => { const t = await open(p, 1440, 900), o = await t.js(`return (${words})()`); all += o.text; o.long.forEach((x) => add("long_sentences", `${p}: ${x}`)); o.fr.forEach((x) => add("french_left", `${p}: ${x}`)); o.twice.forEach((x) => add("double_words", `${p}: ${x}`)); o.charts.forEach((x) => add("charts_no_source", `${p}: ${x}`)); for (const [k, n] of Object.entries(o.caps)) caps[k] = (caps[k] || 0) + n;
    (await t.js(`return Object.keys(localStorage).concat(Object.keys(sessionStorage))`)).forEach((k) => stored.add(k)); (await t.s("Network.getCookies", { urls: [URL0] })).cookies.forEach((c) => add("cookies", `${p}: ${c.name}`)); [...t.hosts].filter((h) => h && h !== host).forEach((h) => { if (!res.third_parties.where.includes(h)) add("third_parties", h); });
    const kb = await t.js(`return [...document.scripts].filter(s=>!s.src&&!/json/.test(s.type)).reduce((a,s)=>a+s.textContent.length,0)/1024`); add("inline_script_kb", `${p}: ${Math.round(kb)} KB`, Math.round(kb)); await t.close(); },
  async () => { const t = await open(p, 1440, 900); // Tab through the first sixty stops: each must show where it is, and none may hold the reader
    let last = null, same = 0, blind = new Map();
    for (let i = 0; i < 60; i++) { for (const type of ["keyDown", "keyUp"]) await t.s("Input.dispatchKeyEvent", { type, key: "Tab", code: "Tab", windowsVirtualKeyCode: 9 });
      const f = await t.js(`const e=document.activeElement;if(!e||e===document.body)return null;window.__n=(window.__n||0);e.__k=e.__k||++window.__n;const s=getComputedStyle(e),b=e.getBoundingClientRect(),o=s.outlineStyle!=="none"&&parseFloat(s.outlineWidth)>0,layers=()=>["::before","::after"].map(p=>{const l=getComputedStyle(e,p);return l.content!=="none"&&l.outlineStyle!=="none"&&parseFloat(l.outlineWidth)>0?l.outline:""}).join(),on=[s.boxShadow,s.borderColor,s.backgroundColor,s.color,s.textDecorationLine,layers()].join();e.blur();const t=getComputedStyle(e),off=[t.boxShadow,t.borderColor,t.backgroundColor,t.color,t.textDecorationLine,layers()].join();e.focus();return{k:e.__k,ring:o||on!==off,name:(e.id||e.className||e.tagName).toString().slice(0,40)+" "+(e.textContent||"").trim().slice(0,20)}`);
      if (!f) { last = null; continue; } if (f.k === last) { if (++same === 3) add("keyboard_traps", `${p}: ${f.name}`); } else same = 0; last = f.k; if (!f.ring) blind.set(f.k, f.name); }
    blind.forEach((n) => add("no_focus_ring", `${p}: ${n}`)); await t.close(); },
  async () => { for (const [k, w, h] of [["reflow_320", 320, 640], ["tablet_overflow", 768, 1024], ["tablet_overflow", 1024, 768]]) { const t = await open(p, w, h, { settle: 900 }), x = await t.js(wide); if (x > 1) add(k, `${p} at ${w} px: ${x} px too wide`); await t.close(); } },
  async () => { const t = await open(p, 844, 390), c = await t.js(`let a=0;for(const e of document.querySelectorAll("body *")){const s=getComputedStyle(e);if(s.position==="fixed"&&e.checkVisibility({opacityProperty:true,visibilityProperty:true})&&s.pointerEvents!=="none"){const b=e.getBoundingClientRect();if(b.width>200&&b.height>0&&b.top<innerHeight&&b.bottom>0&&b.left<innerWidth-20&&b.right>20&&!e.parentElement.closest("[data-m]")){e.dataset.m=1;a+=Math.min(b.bottom,innerHeight)-Math.max(b.top,0)}}}return Math.round(a/innerHeight*100)`); top("landscape_covered", c, `${p}: fixed bars take ${c} % of a phone held sideways`);
    (await t.js(`return document.getAnimations().filter(a=>a.playState==="running"&&a.effect?.getComputedTiming().iterations===Infinity&&a.effect.target?.checkVisibility()).map(a=>(a.animationName||"")+" "+(a.effect.target.id||a.effect.target.className||a.effect.target.tagName))`)).forEach((x) => add("endless_motion", `${p}: ${String(x).slice(0, 60)}`)); await t.close(); },
  async () => { const t = await open(p, 390, 844, { settle: 3500 }), n = await t.js(`return +(document.documentElement.scrollHeight/844).toFixed(1)`); top("long_pages", n, `${p}: ${n} phone screens`); await t.close(); },
  async () => { const t = await open(p, 1440, 900, { before: (s) => s("Emulation.setScriptExecutionDisabled", { value: true }), wait: 5, settle: 3000 }), d = await t.s("DOM.getDocument", { depth: 0 }), h = (await t.s("DOM.getOuterHTML", { nodeId: d.root.nodeId })).outerHTML.replace(/<(script|style|template)[\s\S]*?<\/\1>/g, "").replace(/<[^>]+>/g, " ").split(/\s+/).filter((x) => /[a-z]{2}/i.test(x)).length; if (h < 300) add("words_without_script", `${p}: ${h} words`); await t.close(); },
  async () => { const t = await open(p, 1440, 900, { before: (s) => s("Network.setBlockedURLs", { urls: ["*/data/*"] }), settle: 3500 }); t.errs.forEach((e) => add("broken_without_data", `${p}: ${e}`)); (await t.js(`return [...document.querySelectorAll("body *")].filter(e=>e.checkVisibility()&&!e.closest("script,style")&&[...e.childNodes].some(n=>n.nodeType===3&&/\\b(undefined|NaN|Infinity)\\b|\\[object /.test(n.nodeValue))).map(e=>e.textContent.trim().slice(0,50))`)).forEach((e) => add("broken_without_data", `${p}: shows « ${e} »`)); await t.close(); },
  async () => { const t = await open(p, 1440, 900, { settle: 2500, before: async (s) => { await s("Profiler.enable"); await s("Profiler.startPreciseCoverage", { callCount: false, detailed: true }); } }), { result } = await t.s("Profiler.takePreciseCoverage"); let tot = 0, dead = 0;
    for (const f of result) { if (!f.url.startsWith(URL0)) continue; const n = Math.max(0, ...f.functions.flatMap((x) => x.ranges.map((r) => r.endOffset))), used = new Uint8Array(n); for (const x of f.functions) for (const r of x.ranges) used.fill(r.count ? 1 : 0, r.startOffset, r.endOffset); tot += n; dead += n - used.reduce((a, b) => a + b, 0); }
    if (tot > 2000) top("unused_code_pct", Math.round(dead / tot * 100), `${p}: ${Math.round(dead / 1024)} of ${Math.round(tot / 1024)} KB of script never run`); await t.close(); },
]);
try {
  for (const p of PAGES) { const t = await open(p, 390, 844, { settle: 1500, before: (s) => s("Network.emulateNetworkConditions", { offline: false, latency: 150, downloadThroughput: 1.6e6 / 8, uploadThroughput: 75e4 / 8 }) }), v = Math.round(await t.js("return __lcp")); top("slow_network_ms", v, `${p}: main content after ${v} ms on slow 4G`); await t.close(); }
  await Promise.all([0, 1, 2, 3, 4].map(async () => { for (let j; (j = JOBS.shift()); ) await j(); }));
} finally { await C.close(); }

const W = all.split(/\s+/).filter((w) => /[a-z]/i.test(w)), n = (all.match(/\. /g) || []).length || 1;
if (W.length > 100) res.hard_reading = { value: Math.round(100 - (206.835 - 1.015 * W.length / n - 84.6 * W.reduce((a, w) => a + syll(w.replace(/[^a-z]/gi, "")), 0) / W.length)), where: [`${W.length} words, ${(W.length / n).toFixed(0)} words a sentence`] };
// a page with the script files it calls (/js/…), as when they were written in it
const whole = async (p) => { const h = await (await fetch(URL0 + p)).text(), files = [...h.matchAll(/<script\b[^>]*\bsrc="(\/js\/[^"]+)"/g)].map((m) => m[1]); return h + (await Promise.all(files.map(async (f) => `\n<script>${await (await fetch(URL0 + f)).text()}</script>`))).join(""); };
const learn = await whole("/learn").catch(() => ""), known = new Set("USA CEO CFO PDF API URL HTML CSS JSON FAQ GDP ETF USD EUR CHF JPY GBP CNY HKD KRW SAR TWD KZT RUB AUD CAD UTC THE AND FOR NOT ALL ANY NEW TOP CAC DAX FTSE SMI TSX NYSE CNBC BBC RSS SAINHE MCP REST LLM KO XOM AAPL MSFT NVDA TSLA NVIDIA TSMC ASML".split(" "));
const plain = learn.replace(/<script[\s\S]*?<\/script>/g, " ").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
// explained: « (WACC) », « WACC = », or its words in full (« European Central Bank » for ECB)
const explained = (k) => new RegExp(`\\(${k}\\)|\\b${k}\\b\\s*(?:\\(|=|—|:|is |stands|means)`).test(plain) || new RegExp("\\b" + [...k].map((c) => `[${c}${c.toLowerCase()}][a-z]+`).join("[ -](?:of |the |and )?") + "\\b").test(plain);
const tick = await fetch(URL0 + "/data/facts/watchlist.json").then((r) => r.json()).then((d) => new Set(d.rows.map((r) => r.ticker.split(".")[0]))).catch(() => new Set());
Object.entries(caps).filter(([k, c]) => c > 1 && !known.has(k) && !tick.has(k) && !explained(k)).sort((a, b) => b[1] - a[1]).forEach(([k, c]) => { if (new RegExp(`\\b${k[0]}${k.slice(1).toLowerCase()}\\b|\\b${k.toLowerCase()}\\b`).test(learn)) return; add("unexplained_terms", `${k} (${c}×)`); });      // a plain word set in capitals is no acronym
// what the browser keeps must be told on the Legal page; a key nobody described here is reported
const SAID = { sainhe_theme: /theme/i, sainhe_currency: /currency/i, sainhe_ci: /hints/i, sainhe_onboarded: /tour/i, sainhe_lab_mix: /Lab weights/i, sainhe_desk: /desk|starred|cards you/i, sm_region: /region/i, sm_tf: /period|time frame/i, sa_full_record: /full record/i, sainhe_logo_nav: /opening picture/i };
const all4 = await Promise.all(PAGES.map((p) => whole(p).catch(() => ""))), about = (all4[PAGES.indexOf("/contact")] || "").replace(/<script[\s\S]*?<\/script>/g, "").replace(/<[^>]+>/g, " "), para = (about.match(/.{0,400}local storage.{0,300}/s) || [""])[0];
for (const h of all4) for (const m of h.matchAll(/(?:local|session)Storage\.setItem\(\s*["']([^"']+)/g)) stored.add(m[1]);
[...stored].filter((k) => !(SAID[k] || /(?!)/).test(para)).forEach((k) => add("undeclared_storage", k));
console.log(JSON.stringify(res)); process.exit(0);

/* What a reader's browser shows, measured: 4 pages × phone and desktop × light and dark. Called by scripts/measure_site.py.
 *   node tests_front/measure_pages.mjs [url]     prints one JSON object {measure: {value, where: [...]}} */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://sainhe.com").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const PAGES = process.argv[3]?.split(",") || ["/", "/stock-analysis", "/learn", "/contact"], SIZES = { phone: [390, 844], desktop: [1440, 900] };

function inside(phone) {
  const cs = getComputedStyle, all = [...document.querySelectorAll("body *")].filter((e) => !e.closest("script,style,noscript,template"));
  const vis = (e) => { const b = e.getBoundingClientRect(); return b.width > 1 && b.height > 1 && e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && !e.closest("[inert],[aria-hidden=true]"); };
  const name = (e) => (e.id ? "#" + e.id : e.tagName.toLowerCase() + "." + String(e.className.baseVal ?? e.className).split(" ")[0]) + " " + (e.textContent || "").trim().replace(/\s+/g, " ").slice(0, 28);
  const own = (e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.nodeValue.trim()), shown = all.filter(vis), out = {};
  out.tiny_text = phone ? shown.filter((e) => own(e) && parseFloat(cs(e).fontSize) < 11).map(name) : [];
  // WCAG 2.2, 2.5.8: 24 px, links inside a sentence excepted
  // the dots of #ow-svg are not targets: on a phone the svg answers a tap with the nearest dot (tests_front/test_ownership.mjs, "a tap beside a dot")
  out.small_targets = phone ? shown.filter((e) => !e.matches("#ow-svg circle")).filter((e) => e.matches("a[href],button,select,input:not([type=hidden]),[role=button]") && !(e.matches("a") && cs(e).display === "inline") && !(e.matches("input") && e.closest("label"))).filter((e) => { const b = e.getBoundingClientRect(); if (Math.min(b.width, b.height) >= 23.5) return false;
    // a small drawing may sit in a larger invisible area: touch 12 px away from its centre on each side, that is what a finger gets
    e.scrollIntoView({ block: "center", inline: "center", behavior: "instant" }); const r = e.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2;
    return ![[-11.7, 0], [11.7, 0], [0, -11.7], [0, 11.7]].every(([a, c]) => { const t = document.elementFromPoint(x + a, y + c); return t && (t === e || e.contains(t)); }); }).map(name) : [];
  out.overflow = document.documentElement.scrollWidth > innerWidth + 1 ? [`${document.documentElement.scrollWidth - innerWidth} px too wide`] : [];
  out.cut_text = shown.filter((e) => own(e) && /hidden|clip/.test(cs(e).overflowX) && e.scrollWidth > e.clientWidth + 2 && !e.title).map(name);
  out.bad_words = shown.filter((e) => own(e) && [...e.childNodes].some((n) => n.nodeType === 3 && /\b(undefined|NaN|Infinity)\b|\[object |^\s*null\s*$|\{\{|\}\}/.test(n.nodeValue))).map(name);
  out.empty_charts = [...document.querySelectorAll("svg,canvas")].filter((e) => vis(e) && e.getBoundingClientRect().width > 120 && (e.tagName === "CANVAS" ? (() => { try { const x = e.getContext("2d"); return x && !x.getImageData(0, 0, e.width, e.height).data.some((v) => v); } catch { return false; } })() : !e.querySelector("path,rect,circle,line,polyline,polygon,text,use"))).map(name);
  const label = (e) => (e.getAttribute("aria-label") || e.getAttribute("title") || e.textContent || e.querySelector?.("img[alt]")?.alt || "").trim() || (e.getAttribute("aria-labelledby") && document.getElementById(e.getAttribute("aria-labelledby").split(" ")[0])?.textContent.trim());
  out.no_name = [...shown.filter((e) => e.matches("a[href],button,[role=button]") && !label(e)), ...all.filter((e) => e.matches("img:not([alt])"))].map(name);
  out.no_label = shown.filter((e) => e.matches("input:not([type=hidden]),select,textarea") && !label(e) && !e.labels?.length && !e.placeholder).map(name);
  const h = [...document.querySelectorAll("h1,h2,h3,h4,h5,h6")].filter(vis).map((e) => [+e.tagName[1], name(e)]);
  out.headings = [...h.filter((x, i) => i && x[0] > h[i - 1][0] + 1).map((x) => `h${x[0]} skips a level: ${x[1]}`), ...(document.querySelectorAll("h1").length === 1 ? [] : [`${document.querySelectorAll("h1").length} h1`])];
  const ids = {}; document.querySelectorAll("[id]").forEach((e) => { ids[e.id] = (ids[e.id] || 0) + 1; }); out.double_ids = Object.keys(ids).filter((k) => ids[k] > 1);
  return out;
}

/** visible texts under 4.5:1 (3:1 from 24 px, or 18.5 px bold: WCAG AA); decoration marked aria-hidden is left out */
function pale() {
  const L = (c) => { const v = c.map((x) => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; }, num = (c) => (c.match(/[\d.]+/g) || []).map(Number);
  const under = (e) => { const stack = []; for (; e; e = e.parentElement) { const s = getComputedStyle(e); if (s.backgroundImage.includes("gradient") || s.backgroundImage.includes("url")) return null; const v = num(s.backgroundColor); if (v.length === 3) { stack.push([...v, 1]); break; } if (v[3] > 0) stack.push(v); }
    let o = [255, 255, 255]; for (const v of stack.reverse()) o = o.map((x, i) => x * (1 - v[3]) + v[i] * v[3]); return o; };
  const found = {}; let n = 0;
  for (const e of document.querySelectorAll("body *")) { if (e.closest("script,style,noscript,template,[aria-hidden=true],[inert]") || e instanceof SVGElement || e.disabled || ![...e.childNodes].some((x) => x.nodeType === 3 && x.nodeValue.trim()) || !e.getClientRects().length || !e.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
    const s = getComputedStyle(e), b = under(e), c = num(s.color); if (!b) continue; const a = c[3] ?? 1, p = L(b.map((x, i) => x * (1 - a) + c[i] * a)), q = L(b), r = (Math.max(p, q) + .05) / (Math.min(p, q) + .05), z = parseFloat(s.fontSize);
    if (r < (z >= 24 || (z >= 18.5 && +s.fontWeight >= 700) ? 3 : 4.5) - 0.01) { n++; const k = e.tagName.toLowerCase() + "." + String(e.className).split(" ")[0]; (found[k] ||= [0, 99, e.textContent.trim().slice(0, 18)])[0]++; found[k][1] = Math.min(found[k][1], +r.toFixed(2)); } }
  return { n, l: Object.entries(found).sort((x, y) => y[1][0] - x[1][0]).slice(0, 4).map(([k, [m, r, t]]) => `${m}× ${k} ${r}:1 « ${t} »`) };
}

const C = await openChrome(), res = {}, add = (k, l, n = 1) => { const r = (res[k] ||= { value: 0, where: [] }); r.value += n; if (l && r.where.length < 12 && !r.where.includes(l)) r.where.push(l); };
const KEYS = ["contrast_light", "contrast_dark", "tiny_text", "small_targets", "overflow", "cut_text", "bad_words", "empty_charts", "no_name", "no_label", "headings", "double_ids", "js_errors", "bad_requests"]; KEYS.forEach((k) => add(k, null, 0));
const worst = { weight_kb: [0, ""], lcp_ms: [0, ""], cls: [0, ""], blocking_ms: [0, ""] };

async function look(path, size, theme, speed) {
  const at = `${path} ${size} ${theme}`, { browserContextId } = await C.send("Target.createBrowserContext"), { targetId } = await C.send("Target.createTarget", { url: "about:blank", browserContextId }), { sessionId: S } = await C.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => C.send(m, p, S);
  let bytes = 0; const urls = new Map();
  const off = C.on((m) => { if (m.sessionId !== S) return; const p = m.params;
    if (m.method === "Runtime.exceptionThrown") add("js_errors", `${at}: ${(p.exceptionDetails.exception?.description || p.exceptionDetails.text).split("\n")[0].slice(0, 120)}`);
    if (m.method === "Network.responseReceived") { urls.set(p.requestId, p.response.url); if (p.response.status >= 400) add("bad_requests", `${at}: ${p.response.status} ${p.response.url}`); }
    if (m.method === "Network.loadingFinished") bytes += p.encodedDataLength; });
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(at + ": " + r.exceptionDetails.exception?.description); return r.result.value; };
  const [w, h] = SIZES[size];
  await s("Page.enable"); await s("Runtime.enable"); await s("Network.enable"); await s("Emulation.setFocusEmulationEnabled", { enabled: true });
  await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: size === "phone" }); await s("Emulation.setTouchEmulationEnabled", { enabled: size === "phone" }); await s("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }, { name: "prefers-color-scheme", value: theme }] });
  await s("Page.addScriptToEvaluateOnNewDocument", { source: `try{localStorage.setItem("sainhe_theme","${theme}");localStorage.setItem("sainhe_onboarded","1")}catch{};window.__m={lcp:0,cls:0,tbt:0};new PerformanceObserver(l=>l.getEntries().forEach(e=>__m.lcp=e.startTime)).observe({type:"largest-contentful-paint",buffered:true});new PerformanceObserver(l=>l.getEntries().forEach(e=>{if(!e.hadRecentInput)__m.cls+=e.value})).observe({type:"layout-shift",buffered:true});new PerformanceObserver(l=>l.getEntries().forEach(e=>__m.tbt+=Math.max(0,e.duration-50))).observe({type:"longtask",buffered:true})` });
  await s("Page.navigate", { url: URL0 + path });
  for (let i = 0; i < 250 && !(await js(`return document.readyState==="complete"&&!!document.querySelector("footer")`).catch(() => false)); i++) await sleep(100);
  await sleep(1500);
  if (speed) { const m = await js("return __m"); for (const [k, v] of [["weight_kb", Math.round(bytes / 1024)], ["lcp_ms", Math.round(m.lcp)], ["cls", +m.cls.toFixed(3)], ["blocking_ms", Math.round(m.tbt)]]) if (v >= worst[k][0]) worst[k] = [v, at]; }
  else {
    await js(`const z=ms=>new Promise(r=>setTimeout(r,ms));for(let y=0;y<document.documentElement.scrollHeight;y+=700){scrollTo({top:y,behavior:"instant"});await z(50)}for(let i=0;i<120&&document.getElementById("sa-sec-lab")&&!document.querySelector("#sa-rows .sa-row");i++)await z(150);scrollTo({top:0,behavior:"instant"});await z(300)`);
    const o = theme === "light" ? await js(`return (${inside})(${size === "phone"})`) : {}; for (const [k, l] of Object.entries(o)) l.forEach((x) => add(k, `${at}: ${x}`));
    const p = await js(`return (${pale})()`); add("contrast_" + theme, null, p.n); p.l.forEach((x) => add("contrast_" + theme, `${at}: ${x}`, 0));
  }
  off(); await C.send("Target.disposeBrowserContext", { browserContextId });
}
try {
  for (const p of PAGES) await look(p, "phone", "light", true);                                    // speed: alone, or it measures the neighbours
  const jobs = PAGES.flatMap((p) => Object.keys(SIZES).flatMap((z) => ["light", "dark"].map((t) => [p, z, t])));
  await Promise.all([0, 1, 2, 3, 4].map(async () => { for (let j; (j = jobs.shift()); ) await look(...j, false); }));
} finally { await C.close(); }
for (const [k, [v, at]] of Object.entries(worst)) res[k] = { value: v, where: [at] };
console.log(JSON.stringify(res)); process.exit(0);

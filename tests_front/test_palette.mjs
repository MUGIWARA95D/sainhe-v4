/* Palette (19 Dec 2026): the site uses three families only, cream, brown and sky blue, in light and dark.
 *
 *   node tests_front/test_palette.mjs [url] [reference url]
 *
 * 1. every literal colour in the page sources; 2. every colour the browser really paints (charts and drawings
 * included), both themes; 3. no text names a colour that is no longer there; 4. with a reference, the number of texts
 * below 4.5:1 contrast may not grow. No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, ""), REF = process.argv[3]?.replace(/\/$/, "");
const PAGES = ["/", "/stock-analysis", "/learn", "/contact"], sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** null when the colour belongs to a family, else its name */
export function stranger(r, g, b) {
  const x = [r, g, b].map((v) => v / 255), M = Math.max(...x), m = Math.min(...x), d = M - m, l = (M + m) / 2, s = d === 0 ? 0 : d / (1 - Math.abs(2 * l - 1));
  if (s < 0.12 || l < 0.08 || l > 0.97 || d < 0.05) return null;                                  // black, white, greys
  const h = ((M === x[0] ? ((x[1] - x[2]) / d) % 6 : M === x[1] ? (x[2] - x[0]) / d + 2 : (x[0] - x[1]) / d + 4) * 60 + 360) % 360;
  if (h >= 190 && h <= 215) return null;                                                           // sky blue
  if (h >= 14 && h < 36) return null;                                                              // brown
  if (h >= 36 && h <= 62 && (l > 0.77 || s < 0.42 || l < 0.2)) return null;                        // cream, taupe
  return h < 14 || h >= 330 ? "red/pink" : h < 36 ? "orange" : h <= 62 ? "gold" : h < 190 ? "green" : "purple/navy";
}
const parse = (c) => { let m = /^#([0-9a-f]{6})$/i.exec(c); if (m) return [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16)); m = /rgba?\((\d+)[, ]+(\d+)[, ]+(\d+)(?:[, /]+([\d.]+))?/.exec(c); return m && (m[4] === undefined || +m[4] > 0.02) ? [+m[1], +m[2], +m[3]] : null; };
const WORDS = /\b(in|deep|dark|pale|the) (green|red|gold|amber|orange)\b(?! (price|spot|flag|light))|\((green|red|orange|gold|amber)\b(?!, copper)|(?<!-)\b(green|red|orange|gold|amber)[ -](dot|cell|border|left border|alpha)\b|\b(turns|highlighted in) (amber|gold|green|red)\b|\b(greens|reds|golds)\b|crimson|\bsage\b/gi;

function painted() {
  const seen = {}, put = (c, e) => { if (c && c !== "none" && !(c in seen)) seen[c] = e.tagName.toLowerCase() + "." + (e.className.baseVal ?? e.className).toString().split(" ")[0]; };
  const L = (c) => { const v = c.map((x) => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
  const num = (c) => (c.match(/[\d.]+/g) || []).map(Number);
  const under = (e) => { const stack = []; for (; e; e = e.parentElement) { const s = getComputedStyle(e); if (s.backgroundImage.includes("gradient")) return null; const v = num(s.backgroundColor); if (v.length === 3) { stack.push([...v, 1]); break; } if (v[3] > 0) stack.push(v); }
    let o = [255, 255, 255]; for (const v of stack.reverse()) o = o.map((x, i) => x * (1 - v[3]) + v[i] * v[3]); return o; };
  let low = 0; const worst = [];
  for (const e of document.querySelectorAll("body *")) { if (e.closest("script,style,noscript,template")) continue; const s = getComputedStyle(e); if (s.display === "none" || s.visibility === "hidden") continue;
    const text = [...e.childNodes].some((n) => n.nodeType === 3 && n.nodeValue.trim());
    if (text) put(s.color, e); put(s.backgroundColor, e);
    for (const k of ["Top", "Left", "Bottom", "Right"]) if (parseFloat(s[`border${k}Width`])) put(s[`border${k}Color`], e);
    (s.backgroundImage.match(/rgba?\([^)]+\)/g) || []).concat(s.boxShadow.match(/rgba?\([^)]+\)/g) || []).forEach((c) => put(c, e));
    if (e instanceof SVGElement) { put(s.fill, e); if (parseFloat(s.strokeWidth)) put(s.stroke, e); if (e.tagName === "stop") put(s.stopColor, e); }
    if (text && e.getClientRects().length && !(e instanceof SVGElement)) { const b = under(e), c = num(s.color); if (b) { const a = c[3] ?? 1, f = b.map((x, i) => x * (1 - a) + c[i] * a), p = L(f), q = L(b), r = (Math.max(p, q) + .05) / (Math.min(p, q) + .05); if (r < 4.5) { low++; worst.push(r.toFixed(2) + " " + e.tagName.toLowerCase() + "." + e.className); } } } }
  return { seen, low, worst: [...new Set(worst)].sort().slice(0, 4) };
}

async function look(C, base, path, theme) {
  const { browserContextId } = await C.send("Target.createBrowserContext");          // its own storage: pages side by side would change each other's theme
  const { targetId } = await C.send("Target.createTarget", { url: "about:blank", browserContextId }), { sessionId: S } = await C.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => C.send(m, p, S);
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
  await s("Page.enable"); await s("Emulation.setFocusEmulationEnabled", { enabled: true }); await s("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }, { name: "prefers-color-scheme", value: theme }] });
  await s("Page.addScriptToEvaluateOnNewDocument", { source: `try{localStorage.setItem("sainhe_theme","${theme}")}catch{}` });
  await s("Page.navigate", { url: base + path }); for (let i = 0; i < 200 && !(await js(`return document.readyState==="complete"&&!!document.querySelector("footer")`).catch(() => false)); i++) await sleep(100);
  await js(`const z=ms=>new Promise(r=>setTimeout(r,ms));document.documentElement.style.scrollBehavior="auto";if(document.documentElement.dataset.theme!=="${theme}")throw new Error("theme not applied");for(let y=0;y<document.documentElement.scrollHeight;y+=700){scrollTo(0,y);await z(50)}for(let i=0;i<150&&document.getElementById("sa-sec-lab")&&!document.querySelector("#sa-rows .sa-row");i++)await z(150);document.querySelectorAll("details").forEach(d=>d.open=true);await z(900)`);
  const out = await js(`return (${painted})()`); await C.send("Target.disposeBrowserContext", { browserContextId }); return out;
}

if (process.argv[1]?.endsWith("test_palette.mjs")) {
  let bad = 0; const no = (t) => { bad++; console.log("✗ " + t); };
  for (const p of PAGES) { const h = await (await fetch(URL0 + p)).text(), src = new Map();
    for (const m of h.matchAll(/#[0-9a-f]{6}\b|rgba?\(\d+, ?\d+, ?\d+[^)]*\)/gi)) { const c = parse(m[0]), w = c && stranger(...c); if (w) src.set(m[0], w); }
    if (src.size) no(`${p} source: ${[...src].slice(0, 12).map((x) => x.join(" ")).join(", ")}`);
    const text = h.replace(/<!--.*?-->/gs, "").replace(/^\s*(\/\/|\/\*).*$/gm, "").replace(/<[^>]+>/g, ""), w = [...new Set([...text.matchAll(WORDS)].map((m) => m[0]))]; if (w.length) no(`${p} text still names: ${w.join(", ")}`); }
  const C = await openChrome();
  try {
    const jobs = PAGES.flatMap((p) => ["light", "dark"].map((t) => [p, t])), now = await Promise.all(jobs.map(([p, t]) => look(C, URL0, p, t))), ref = REF ? await Promise.all(jobs.map(([p, t]) => look(C, REF, p, t))) : null;
    now.forEach((r, i) => { const name = jobs[i].join(" "), w = Object.entries(r.seen).map(([c, e]) => [c, e, parse(c)]).filter((x) => x[2] && stranger(...x[2])).map(([c, e, v]) => `${c} ${stranger(...v)} on ${e}`);
      if (w.length) no(`${name} paints: ${w.slice(0, 8).join(" | ")}`);
      const more = ref && r.low > ref[i].low; if (more) no(`${name} contrast: ${r.low} texts under 4.5:1, ${ref[i].low} before`); console.log(`  ${name}: ${Object.keys(r.seen).length} colours · ${r.low} texts under 4.5:1${ref ? ` (${ref[i].low} before)` : ""} · worst ${r.worst.join(", ")}`); });
  } finally { await C.close(); }
  console.log(`palette: ${bad ? bad + " to fix" : "cream, brown and sky blue only"} on ${URL0}`); process.exit(bad ? 1 : 0);
}

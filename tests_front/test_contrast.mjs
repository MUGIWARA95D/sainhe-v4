/* Every text a reader can see stands out from what is behind it (task contraste-sombre, 22 Dec 2026).
 * WCAG AA: 4.5:1, or 3:1 from 24 px. The 4 pages, light and dark, wide screen and phone, once scrolled to the end.
 *   node tests_front/test_contrast.mjs [url] [--css file]     --css: try a style sheet on the page before writing it in the templates
 * Decoration that says nothing is listed here one by one, never by a wider rule. No dependency: Node 22+ and Chrome. */
import { readFileSync } from "node:fs";
import { openChrome } from "./content_contract.mjs";

const arg = process.argv.slice(2), ci = arg.indexOf("--css"), css = ci < 0 ? "" : readFileSync(arg.splice(ci, 2)[1], "utf8");
const URL0 = (arg[0] || "https://night.sainhe.workers.dev").replace(/\/$/, "");
const DECOR = [".pl-arr",       // arrows of « Fetch → Compute → Render → Read »: the order is the reading order
  ".tp-sun", ".tp-moon"];      // the two faces of the theme switch: the button has its own label
const measure = (decor) => {
  const P = (c) => { const m = c.match(/[\d.]+/g).map(Number); return [m[0], m[1], m[2], m[3] ?? 1]; };
  const mix = (a, b) => [0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
  const L = (c) => { const f = c.slice(0, 3).map((v) => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)); return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2]; };
  const ratio = (a, b) => (Math.max(L(a), L(b)) + 0.05) / (Math.min(L(a), L(b)) + 0.05);
  const w = document.createTreeWalker(document.body, 4), bad = {}; let n = 0;
  const page = P(getComputedStyle(document.body).backgroundColor);
  while (w.nextNode()) {
    const t = w.currentNode, e = t.parentElement;
    if (!/[\p{L}\p{N}]/u.test(t.nodeValue) || (e.closest("svg") && !e.closest("#mm-svg")) || e.closest("script,style,noscript,[inert]," + decor.join()) || !e.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
    const g = document.createRange(); g.selectNodeContents(t); const r = g.getBoundingClientRect(); if (r.width < 2 || r.height < 2) continue;
    // layers behind the text; a gradient counts for each of its colours, and the worst one is kept
    const layers = []; let o = 1;
    for (let x = e; x; x = x.parentElement) { const s = getComputedStyle(x), grad = s.backgroundImage.includes("gradient") ? s.backgroundImage.match(/rgba?\([^)]*\)/g) : null;
      layers.push([P(s.backgroundColor), grad && grad.map(P)]); o *= +s.opacity; }
    let bgs = [page[3] ? page : [255, 255, 255, 1]];
    for (const [flat, grad] of layers.reverse()) { bgs = bgs.map((b) => mix(flat, b)); if (grad) bgs = grad.flatMap((c) => bgs.map((b) => mix(c, b))).slice(0, 8); }
    const s = getComputedStyle(e), f = P(e.closest("svg") ? s.fill : s.color); f[3] *= o; n++;
    const c = Math.min(...bgs.map((b) => ratio(mix(f, b), b))), need = parseFloat(s.fontSize) >= 24 ? 3 : 4.5;
    if (c < need - 0.005) { let k = e, name = ""; for (let i = 0; i < 3 && k && k !== document.body; i++, k = k.parentElement) name = (k.id ? "#" + k.id : k.tagName.toLowerCase() + [...k.classList].slice(0, 2).map((z) => "." + z).join("")) + (name ? " > " + name : "");
      const b = (bad[name] ??= { n: 0, c: 99, t: "" }); b.n++; if (c < b.c) { b.c = +c.toFixed(2); b.t = t.nodeValue.trim().slice(0, 30); } }
  }
  return { n, bad };
};
const Ch = await openChrome(); let fails = 0;
for (const page of ["/", "/stock-analysis", "/learn", "/contact"]) for (const theme of ["light", "dark"]) for (const w of [1440, 390]) {
  const { browserContextId } = await Ch.send("Target.createBrowserContext"), { targetId } = await Ch.send("Target.createTarget", { url: "about:blank", browserContextId });
  const { sessionId } = await Ch.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => Ch.send(m, p, sessionId);
  await s("Page.enable"); await s("Emulation.setDeviceMetricsOverride", { width: w, height: 900, deviceScaleFactor: 1, mobile: w < 600 });
  await s("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  await s("Page.addScriptToEvaluateOnNewDocument", { source: `try{localStorage.sainhe_onboarded='1';localStorage.sainhe_theme='${theme}'}catch(e){}` });
  await s("Page.navigate", { url: URL0 + page });
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const z=ms=>new Promise(r=>setTimeout(r,ms));${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
  for (let i = 0; i < 100 && !(await js(`return document.readyState==="complete"&&!!document.querySelector("#foot,footer")`).catch(() => false)); i++) await new Promise((r) => setTimeout(r, 100));
  await js(`document.head.insertAdjacentHTML("beforeend","<style>"+${JSON.stringify(css)}+"</style>");for(let y=0;y<document.documentElement.scrollHeight;y+=600){scrollTo({top:y,behavior:"instant"});await z(70)}for(let i=0;i<80&&document.getElementById("sa-sec-lab")&&!document.querySelector("#sa-rows .sa-row");i++)await z(150);await z(1200);`);
  const { n, bad } = await js(`return (${measure})(${JSON.stringify(DECOR)})`), rows = Object.entries(bad).sort((a, b) => b[1].n - a[1].n), k = rows.reduce((a, [, b]) => a + b.n, 0);
  fails += k; console.log(`${k || n < 60 ? "✗" : "✓"} ${page} ${theme} ${w}: ${k} of ${n} texts too pale`); if (n < 60) fails++;
  if (k) rows.slice(0, +process.env.TOP || 12).forEach(([sel, b]) => console.log(`    ${b.n}× ${b.c}:1  ${sel}  « ${b.t} »`));
  await Ch.send("Target.disposeBrowserContext", { browserContextId });
}
await Ch.close();
console.log(`contrast: ${fails ? fails + " to fix" : "all good"}`); process.exit(fails ? 1 : 0);

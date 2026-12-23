/* The idea map of Learn, read on a phone (task tiny_text, 23 Dec 2026): a name is drawn at 11 px or more or it is not drawn at all,
 * and none is lost: its branch opens with a tap or a button, a tap on any dot gives its name, the list under the map gives them all to the keyboard.
 *   node tests_front/test_map_labels.mjs [url]     the map is the same at every visit */
import { openChrome } from "./content_contract.mjs";

const BASE = (process.argv[2] || "http://localhost:7723").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let bad = 0; const ok = (n, c, i = "") => { if (!c) bad++; console.log(`${c ? "✓" : "✗"} ${n}${c ? "" : " — " + (typeof i === "string" ? i : JSON.stringify(i)).slice(0, 700)}`); };
const FIELDS = ["Asset Management", "Capital Markets", "Corporate Finance", "Quantitative Finance"];

/* the names one can see, with the size they are really drawn at: the size written × the zoom of what holds them */
const NAMES = () => { const F = document.getElementById("mm-svg").getBoundingClientRect(), out = { names: [], small: [], hit: [], cut: [] };
  const L = [...document.querySelectorAll("#mm-svg text")].filter((t) => t.checkVisibility({ opacityProperty: true, visibilityProperty: true })).map((t) => ({ n: t.textContent, px: parseFloat(getComputedStyle(t).fontSize) * t.getScreenCTM().a, b: t.getBoundingClientRect() }))
    .filter((x) => x.b.right > F.left && x.b.left < F.right && x.b.bottom > F.top && x.b.top < F.bottom);
  L.forEach((x, i) => { out.names.push(x.n); if (x.px < 11) out.small.push(`${x.n} ${x.px.toFixed(1)} px`);
    if (x.b.left < F.left - 1 || x.b.right > F.right + 1 || x.b.top < F.top - 1 || x.b.bottom > F.bottom + 1) out.cut.push(x.n);
    L.slice(i + 1).forEach((y) => { if (Math.min(x.b.right, y.b.right) - Math.max(x.b.left, y.b.left) > 1 && Math.min(x.b.bottom, y.b.bottom) - Math.max(x.b.top, y.b.top) > 2) out.hit.push(`${x.n} / ${y.n}`); }); });
  return out; };

const C = await openChrome();
async function look(name, w, h, theme, every) {
  const { browserContextId } = await C.send("Target.createBrowserContext"), { targetId } = await C.send("Target.createTarget", { url: "about:blank", browserContextId }), { sessionId: S } = await C.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => C.send(m, p, S), errs = [], touch = w < 1000;
  C.on((m) => { if (m.sessionId === S && m.method === "Runtime.exceptionThrown") errs.push((m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).slice(0, 200)); });
  await s("Page.enable"); await s("Runtime.enable"); await s("Emulation.setFocusEmulationEnabled", { enabled: true }); await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch }); await s("Emulation.setTouchEmulationEnabled", { enabled: touch });
  await s("Page.addScriptToEvaluateOnNewDocument", { source: `try{localStorage.sainhe_onboarded="1";localStorage.sainhe_theme="${theme}"}catch(e){}` });
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)];${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
  const tap = async ([x, y]) => { if (touch) { await s("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] }); await s("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] }); } else for (const type of ["mouseMoved", "mousePressed", "mouseReleased"]) await s("Input.dispatchMouseEvent", { type, x, y, button: type === "mouseMoved" ? "none" : "left", clickCount: 1 }); await sleep(40); };
  const names = () => js(`return (${NAMES})()`), clean = (r) => !r.small.length && !r.hit.length && !r.cut.length, why = (r) => ({ small: r.small.length + " " + r.small.slice(0, 3), hit: r.hit.slice(0, 4), cut: r.cut.slice(0, 4) });
  /* the middle of the dots with these names (d3 keeps each node on its circle) */
  const dots = (test) => js(`return a("#mm-svg circle").filter(c=>{const d=c.__data__;return ${test}}).map(c=>{const b=c.getBoundingClientRect();return[c.__data__.label,b.x+b.width/2,b.y+b.height/2]})`);
  try {
    await s("Page.navigate", { url: BASE + "/learn" }); for (let i = 0; i < 100 && !(await js(`return document.readyState==="complete"&&!!q("#mm-list")`).catch(() => false)); i++) await sleep(100);
    /* 280 KB of drawing library are not asked for by a reader who stays at the top (23 Dec 2026) */
    const before = await js(`return [!!window.d3,document.documentElement.scrollHeight]`); ok(`${name}: at the top of the page the drawing library is not loaded`, !before[0], before);
    await js(`document.documentElement.style.scrollBehavior="auto";q("#mm-svg").scrollIntoView({block:"center",behavior:"instant"})`);
    for (let i = 0; i < 100 && !(await js(`return a("#mm-svg circle").length>100`)); i++) await sleep(100); await sleep(3500);
    const after = await js(`return document.documentElement.scrollHeight`); ok(`${name}: the map arrives without moving the page`, Math.abs(after - before[1]) <= 1, [before[1], after]);
    const all = await names();
    ok(`${name}: the whole map: ${all.names.length} names, each at 11 px or more, none over another, none cut`, clean(all), why(all));
    ok(`${name}: the root and the four fields are named`, ["Finance", ...FIELDS].every((x) => all.names.includes(x)), all.names);
    const total = (await dots("1")).length, listed = await js(`const n=new Set(a("#mm-list summary,#mm-list b").map(e=>e.textContent.trim()));return a("#mm-svg circle").map(c=>c.__data__).filter(d=>d.type!=="Root"&&!n.has(d.label.trim())).map(d=>d.label)`);
    ok(`${name}: the ${total} ideas are all there, and in the list the keyboard opens`, total === 165 && !listed.length, [total, listed]);
    // each branch, opened as a reader does: with the finger on the map, or from the keyboard with its button
    for (const f of FIELDS) {
      if (touch) { await js(`q('#mm-zoom-btns [data-zoom=fit]').click()`); await sleep(750); const [, x, y] = (await dots(`d.label===${JSON.stringify(f)}`))[0]; await tap([x, y]); }
      else { await js(`q('[data-branch="${f}"]')?.focus()`); for (const type of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : undefined }); }
      await sleep(900);
      const r = await names(), inside = await js(`const N=a("#mm-svg circle").map(c=>c.__data__),con=N.filter(d=>d.type==="Concept"&&d.category===${JSON.stringify(f)}).map(d=>d.label),mine=N.filter(d=>con.includes(d.label)||con.includes(d.category));return mine.map(d=>[d.label,d.type])`);
      const shown = inside.filter(([l]) => r.names.some((x) => l === x || (x.endsWith("…") && l.startsWith(x.slice(0, -1))))), concepts = (L) => L.filter((x) => x[1] === "Concept").length;
      ok(`${name}: ${f} open: ${shown.length} of its ${inside.length} names (${concepts(shown)} of ${concepts(inside)} concepts), at 11 px or more, none over another, none cut`, clean(r) && shown.length >= 15 && concepts(shown) >= concepts(inside) - 2, [why(r), shown.length, concepts(shown)]);
      ok(`${name}: ${f}: its button says it is open`, (await js(`return a("[data-branch][aria-pressed=true]").map(b=>b.dataset.branch).join()`)) === f);
      if (every) { // a name that found no room: a tap on its dot
        const D = await dots(`${JSON.stringify(inside.map((x) => x[0]))}.includes(d.label)&&d.type!=="Category"`), wrong = [];
        for (const [l, x, y] of D) { await tap([x, y]); const t = await js(`const t=q("#mm-tip .mm-tip-label"),b=q("#mm-tip").getBoundingClientRect(),v=!t||!q("#mm-tip").checkVisibility()?"nothing":b.top<0||b.bottom>innerHeight||!q("#mm-tip").contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2))?"a card out of the screen":t.textContent;q(".mm-tip-close")?.click();return v`); if (t !== l) wrong.push(`${l} → ${t}`); }
        ok(`${name}: ${f}: a tap on each of its ${D.length} dots gives its name`, D.length === inside.length && !wrong.length, wrong.slice(0, 5));
      }
    }
    // closer still: more names, never a small one
    const a = (await names()).names.length; for (let i = 0; i < 2; i++) { await js(`q('#mm-zoom-btns [title="Zoom in"]').click()`); await sleep(400); } const z = await names();
    ok(`${name}: closer (${z.names.length} names in the frame, ${a} before): still at 11 px or more, none over another`, clean(z) && z.names.length > 0, why(z));
    // Learn left before the library has arrived (a slow line): the drawing gives up, without an error
    await s("Page.addScriptToEvaluateOnNewDocument", { source: `const A=Node.prototype.appendChild;Node.prototype.appendChild=function(x){return x&&/d3\\.v7/.test(x.src||"")?window.__late=x:A.call(this,x)};window.__come=()=>new Promise(r=>{const f=__late.onload;__late.onload=()=>{setTimeout(r,300);f()};A.call(document.head,__late)})` });
    await s("Page.navigate", { url: BASE + "/learn" }); for (let i = 0; i < 100 && !(await js(`return document.readyState==="complete"&&!!q("#mm-list")`).catch(() => false)); i++) await sleep(100);
    await js(`q("#mm-svg").scrollIntoView({block:"center",behavior:"instant"})`); for (let i = 0; i < 50 && !(await js("return !!window.__late")); i++) await sleep(100);
    await js(`window._sainheOpen(3)`); for (let i = 0; i < 50 && !(await js(`return location.pathname==="/contact"&&!q("#mm-svg")`)); i++) await sleep(100); await js("return __come()");
    ok(`${name}: Learn left before its drawing library arrives: it arrives for nobody`, !errs.length && await js(`return !!window.d3&&location.pathname==="/contact"`), errs);
    ok(`${name}: no script error`, !errs.length, errs);
  } finally { await C.send("Target.disposeBrowserContext", { browserContextId }); }
}
/* the library does not answer: the page says so and the list keeps the 165 ideas */
async function silent() {
  const { targetId } = await C.send("Target.createTarget", { url: "about:blank" }), { sessionId: S } = await C.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => C.send(m, p, S);
  const js = async (e) => (await s("Runtime.evaluate", { expression: `(()=>{${e}})()`, returnByValue: true })).result.value;
  await s("Network.enable"); await s("Network.setBlockedURLs", { urls: ["*d3.v7*"] }); await s("Page.navigate", { url: BASE + "/learn" }); for (let i = 0; i < 100 && !(await js(`return document.readyState==="complete"&&!!document.querySelector("#mm-list")`).catch(() => false)); i++) await sleep(100);
  await js(`document.getElementById("mm-wrap").scrollIntoView({behavior:"instant"})`); await sleep(1500);
  const r = await js(`return [/drawing did not load/.test(document.getElementById("mm-wrap").innerText),document.querySelectorAll("#mm-list summary,#mm-list b").length,[...document.querySelectorAll("#mm-wrap button")].filter(b=>b.checkVisibility()).length]`);
  ok("the library does not answer: the page says so and the list keeps the ideas, no dead button stays", r[0] && r[1] >= 164 && !r[2], r);
}
try {
  await Promise.all([silent(), look("phone light", 390, 844, "light", true), look("phone dark", 390, 844, "dark"), look("small phone", 360, 740, "light"), look("tablet", 820, 1180, "light"), look("desktop", 1440, 900, "light"), look("desktop dark", 1440, 900, "dark")]);
} finally { await C.close(); }
console.log(bad ? `map labels: ${bad} failed` : "map labels: all passed"); process.exit(bad ? 1 : 0);

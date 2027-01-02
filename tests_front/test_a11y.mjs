/* What a reader without a mouse meets (23 Dec 2026): six pages, phone and desktop.
 *   node tests_front/test_a11y.mjs [url]          No dependency: Node 22+ and Chrome. About 35 s. PAGE=/: one page alone.
 * 1. one main title, no level skipped; 2. every control and picture has a name; 3. nothing that a mouse can press is out of reach of
 * the keyboard; 4. every stop of the Tab key is seen, itself and its ring; 5. the heat map of Rotation and the table of Portfolio answer to the keyboard. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms)), T0 = Date.now();
/* pressed with a mouse, and with another way beside them: the ideas of the map (its list, #mm-list), the dots under a row that slides */
const BESIDE = "#mm-svg *,.rc-dot", FOCUS = "a[href],button,input,select,textarea,summary,[tabindex],label";
const NAMED = new Set(["button", "link", "textbox", "slider", "combobox", "checkbox", "radio", "tab", "searchbox", "switch", "image", "img"]);
const C = await openChrome(); let bad = 0, n = 0;
const ok = (t, c, info = "") => { n++; if (!c) { bad++; console.log(`✗ ${t}  → ${JSON.stringify(info).slice(0, 600)}`); } };

async function page(path, w) {
  const T = `${path} ${w}: `, { browserContextId } = await C.send("Target.createBrowserContext"), { targetId } = await C.send("Target.createTarget", { url: "about:blank", browserContextId });
  const { sessionId: S } = await C.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => C.send(m, p, S);
  for (const d of ["Page", "Runtime", "Accessibility"]) await s(d + ".enable");
  await s("Emulation.setFocusEmulationEnabled", { enabled: true }); await s("Emulation.setDeviceMetricsOverride", { width: w, height: 900, deviceScaleFactor: 1, mobile: w < 800 });
  await s("Page.addScriptToEvaluateOnNewDocument", { source: "localStorage.sainhe_onboarded='1'" }); await s("Page.navigate", { url: URL0 + path }); await sleep(5000);
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const vis=e=>{const b=e.getBoundingClientRect(),c=getComputedStyle(e);return b.width>0&&b.height>0&&c.visibility!=="hidden"&&!e.closest("[inert],[hidden],[aria-hidden=true]")};${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
  const key = async (k, code) => { for (const type of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type, key: k, code: k === " " ? "Space" : k, windowsVirtualKeyCode: code, text: type === "keyDown" && k === "Enter" ? "\r" : type === "keyDown" && k === " " ? " " : undefined }); };
  await js(`for(let y=0;y<document.body.scrollHeight;y+=900){scrollTo({top:y,behavior:"instant"});await new Promise(r=>setTimeout(r,60))}scrollTo({top:0,behavior:"instant"})`);
  const st = await js(`const H=[...document.querySelectorAll("h1,h2,h3,h4,h5,h6")].filter(vis),skip=[];H.forEach((h,i)=>{const l=+h.tagName[1],p=i?+H[i-1].tagName[1]:0;if(l>p+1)skip.push((i?H[i-1].tagName+" "+H[i-1].textContent.trim().slice(0,30):"start")+" → "+h.tagName+" "+h.textContent.trim().slice(0,40))});
    const ids={};document.querySelectorAll("[id]").forEach(e=>ids[e.id]=(ids[e.id]||0)+1);const F=${JSON.stringify(FOCUS)};
    const press=[...document.querySelectorAll("body *")].filter(e=>vis(e)&&getComputedStyle(e).cursor==="pointer"&&!e.closest(F)&&!e.querySelector(F)&&!e.matches(${JSON.stringify(BESIDE)})&&getComputedStyle(e.parentElement).cursor!=="pointer").map(e=>e.outerHTML.slice(0,110).replace(/\\s+/g," "));
    return{h1:H.filter(h=>h.tagName==="H1").length,skip,dup:Object.keys(ids).filter(k=>ids[k]>1),press:[...new Set(press)],lang:document.documentElement.lang,main:document.querySelectorAll("main").length}`);
  ok(T + "one main title", st.h1 === 1, st.h1); ok(T + "no level of title skipped", !st.skip.length, st.skip); ok(T + "language, one main part, no id twice", st.lang === "en" && st.main === 1 && !st.dup.length, [st.lang, st.main, st.dup]);
  ok(T + "nothing answers to a mouse alone", !st.press.length, st.press);
  const mute = []; for (const x of (await s("Accessibility.getFullAXTree")).nodes) if (!x.ignored && NAMED.has(x.role?.value) && !(x.name?.value || "").trim()) {
    const { object } = await s("DOM.resolveNode", { backendNodeId: x.backendDOMNodeId }); mute.push(x.role.value + " " + (await s("Runtime.callFunctionOn", { objectId: object.objectId, functionDeclaration: "function(){return (this.outerHTML||'').slice(0,110)}", returnByValue: true })).result.value); }
  ok(T + "every control and picture has a name", !mute.length, mute);
  /* a ring may be drawn on the element, or by it around its card (::after) */
  const bare = [], seen = new Set();
  for (let i = 0; i < 300; i++) { await key("Tab", 9);
    const r = await js(`const e=document.activeElement;if(!e||e===document.body)return null;const k=window.__k||(window.__k=new WeakMap());if(!k.has(e))k.set(e,window.__n=(window.__n||0)+1);const on=c=>c.outlineStyle!=="none"&&parseFloat(c.outlineWidth)>0,g=()=>{const c=getComputedStyle(e);return[c.boxShadow,c.borderColor,c.backgroundColor,c.textDecorationLine].join()};let ok=on(getComputedStyle(e))||on(getComputedStyle(e,"::after"));if(!ok){const a=g();e.blur();const b=g();e.focus({preventScroll:true});ok=a!==b}const seen=()=>e.checkVisibility({opacityProperty:true,visibilityProperty:true});for(let j=0;j<12&&!seen();j++)await new Promise(r=>setTimeout(r,100));if(!seen())ok=false;return{id:k.get(e),ok,h:e.outerHTML.slice(0,110).replace(/\\s+/g," ")}`);
    if (!r) { if (seen.size > 5) break; continue; } if (seen.has(r.id) && seen.size > 3) break; seen.add(r.id); if (!r.ok) bare.push(r.h); }
  ok(T + "every stop of the Tab key is seen", seen.size > 3 && !bare.length, [seen.size, bare]);
  if (path === "/") {
    const cell = `document.querySelector(".sm-cell[role=button]")`, open = `const z=document.querySelector(".sm-cell.zoomed");return z?z.querySelector(".sm-c-verso")!==null&&z.getAttribute("aria-expanded")+"":"shut"`;
    const has = await js(`const c=${cell};if(!c)return false;c.scrollIntoView({block:"center",behavior:"instant"});c.focus({preventScroll:true});return document.activeElement===c`); ok(T + "a square of the heat map takes the focus", has);
    if (has) { await key("Enter", 13); ok(T + "Enter opens it", (await js(open)) === "true", await js(open)); await key("Escape", 27); ok(T + "Escape closes it, the focus stays there", (await js(open)) === "shut" && await js(`return document.activeElement===${cell}`));
      const top = `return Math.round(${cell}.parentElement.getBoundingClientRect().top)`, still = async () => { for (let i = 0, was = null; i < 12; i++) { const v = await js(top); if (v === was) return v; was = v; await sleep(150); } }, y = await still(), more = `return [scrollY,document.documentElement.scrollHeight].join()`, m0 = await js(more); await key(" ", 32); await sleep(200); const r = [await js(open), y, await js(top), m0, await js(more)];
      ok(T + "Space opens it too, the page does not jump", r[0] === "true" && Math.abs(r[2] - y) < 4, r);
      const under = []; for (let i = 0; i < 8; i++) { await key("Tab", 9); const u = await js(`const e=document.activeElement;return e.closest(".sm-cell:not(.zoomed)")?e.dataset.key:""`); if (u) under.push(u); } ok(T + "a square open: Tab never goes to the squares it covers", !under.length, under);
      await js(`${cell}.focus({preventScroll:true})`); await key("Escape", 27); }
    const at = (sel) => js(`const e=document.querySelector(${JSON.stringify(sel)});if(!e)return false;e.scrollIntoView({block:"center",behavior:"instant"});e.focus({preventScroll:true});return document.activeElement===e`);
    // the whole order, not the first row: on 24 Dec 2026 the best over 3 months was also the last of the alphabet, and stayed first
    const order = () => js(`return [...document.querySelectorAll("#box-portfolio tbody tr")].map(r=>r.textContent.trim().slice(0,40)).join("|")`), was = await order(), head = await at("#th-ticker"); await key("Enter", 13);
    ok(T + "Portfolio: Enter on a header sorts, the order is said", head && (await order()) !== was && await js(`return /ending$/.test(document.querySelector("#th-ticker").getAttribute("aria-sort"))`), [head, was.slice(0, 160), (await order()).slice(0, 160)]);
    const row = await at("#box-portfolio tbody tr"); await key("Enter", 13); const shown = await js(`return !!document.querySelector(".pt-expand-row")`); await key(" ", 32);
    await key("Enter", 13); await key("Escape", 27); ok(T + "Portfolio: Enter opens the detail of a row, Space or Escape closes it", row && shown && await js(`return !document.querySelector(".pt-expand-row")`), [row, shown]);
    const n0 = await js(`return document.querySelectorAll("#box-portfolio tbody tr:not(.pt-row-hidden)").length`), more = await at(".pt-toggle-row"); await key("Enter", 13);
    ok(T + "Portfolio: Enter on « Show more » shows the others and keeps the focus", more && await js(`return document.querySelectorAll("#box-portfolio tbody tr:not(.pt-row-hidden)").length>${n0}&&document.activeElement.classList.contains("pt-toggle-row")`), [n0, more]);
    const cols = await at("#pt-ret-btn"); await key("Enter", 13); ok(T + "Portfolio: the hidden columns open with the keyboard", cols && await js(`return document.querySelector("#pt-ret-btn").getAttribute("aria-expanded")==="true"&&!document.querySelector("#pt-table").classList.contains("pt-ret-collapsed")`), cols); }
  if (path !== "/404") {
    /* the menu with the keyboard: what follows starts from the place reached */
    await js(`document.querySelector("#mb").focus()`); await key("Enter", 13); await sleep(400); const link = '#nav-panel a[href="/#nav-portfolio"]'; await js(`document.querySelector(${JSON.stringify(link)}).focus()`); await key("Enter", 13);
    if (path === "/profile") await sleep(5000);
    let at = ""; for (let i = 0; i < 40 && at !== "nav-portfolio"; i++) { await sleep(200); at = await js("return document.activeElement.id"); }
    await key("Tab", 9); const next = await js(`const e=document.activeElement,b=document.querySelector("#box-portfolio"),n=document.querySelector("#nav-portfolio");return !!n&&!!(n.compareDocumentPosition(e)&4)&&!e.closest("header,#page-dots,#onb-bar")&&Math.abs(e.getBoundingClientRect().top)<innerHeight||e.outerHTML.slice(0,120)+" top "+Math.round(e.getBoundingClientRect().top)`);
    if (path !== "/profile") ok(T + "a link of the menu, with the keyboard: the next Tab starts from its section", at === "nav-portfolio" && next === true, [at, next]); }
  await C.send("Target.disposeBrowserContext", { browserContextId });
}
const jobs = ["/", "/stock-analysis", "/learn", "/contact", "/profile", "/404"].filter((p) => !process.env.PAGE || p === process.env.PAGE).flatMap((p) => [[p, 390], [p, 1440]]);
// two pages at a time (31 Dec 2026): with four, beside two other tests, a stop was judged before the page had drawn it
try { await Promise.all([0, 1].map(async () => { for (let j; (j = jobs.shift());) await page(...j).catch((e) => ok(j.join(" "), false, e.message)); })); } finally { await C.close(); }
console.log(bad ? `a11y: ${bad} to fix of ${n}` : `a11y: all good (${n})`, `· ${((Date.now() - T0) / 1000).toFixed(0)} s`); process.exit(bad ? 1 : 0);

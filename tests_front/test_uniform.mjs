/* One currency, one arrow, one (i), one tour that lands on its target (22 Dec 2026).
   node tests_front/test_uniform.mjs [http://localhost:7741] [desktop|tablet|phone] [1|2|3]
   The last number runs one third of the work (1 Dashboard, 2 the other pages, 3 desk, tour, keyboard), to run them side by side.
   Every amount of the four pages is in the currency of the menu, for the four choices; every (i) opens its explanation
   and its Learn link exists; every arrow has the same drawing; every step of the tour lights a target on the screen;
   every corner has one of the agreed sizes. */
import { openChrome } from "./content_contract.mjs";
const URL0 = (process.argv[2] || "http://localhost:7741").replace(/\/$/, ""), ONLY = process.argv[3], PART = process.argv[4];
const SIZES = [["desktop", 1440, 900], ["tablet", 820, 1180], ["phone", 390, 844]].filter((x) => !ONLY || x[0] === ONLY);
const PAGES = ["/", "/stock-analysis#file=ASML", "/learn", "/contact"], CURS = ["USD", "EUR", "CHF", "HKD"];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)); let bad = 0;

/* in the page: every visible text that writes an amount in another currency than `cur` */
const FOREIGN = `(cur) => { const out = [], codes = "USD|EUR|CHF|HKD|GBP|JPY|CNY|SAR|TWD|KZT", re = new RegExp("(?:\\\\b(" + codes + ") ?[−-]?[0-9][0-9.,]*(?![0-9.,]| ?%))|((?:HK)?[$€£¥] ?[0-9][0-9.,]*)", "g");
  const w = document.createTreeWalker(document.querySelector("#main"), NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const t = w.currentNode, e = t.parentElement; if (!e || e.closest("script,style,.sa-dual,.sa-curline,.news-hl,.news-body,[data-fixed-cur],pre,.sr-data,details:not([open]),[hidden],.lrn-panel,svg") || !e.getClientRects().length) continue;
    for (const m of t.textContent.matchAll(re)) if (m[2] || m[1] !== cur) out.push((e.className || e.tagName) + ": " + t.textContent.trim().slice(0, 90)); }
  return [...new Set(out)]; }`;

async function run(C, name, w, h) {
  const touch = w < 1000, out = [], errs = [], ok = (t, c, info = "") => { if (!c) bad++; out.push(`${c ? "✓" : "✗"} ${t}${c ? "" : "  → " + JSON.stringify(info).slice(0, 900)}`); };
  const { browserContextId } = await C.send("Target.createBrowserContext"), { targetId } = await C.send("Target.createTarget", { url: "about:blank", browserContextId }), { sessionId: S } = await C.send("Target.attachToTarget", { targetId, flatten: true });
  C.on((m) => { if (m.sessionId === S && m.method === "Runtime.exceptionThrown") errs.push((m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).slice(0, 200)); });
  const s = (m, p) => C.send(m, p, S); await s("Runtime.enable"); await s("Page.enable"); await s("Emulation.setFocusEmulationEnabled", { enabled: true });
  await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch }); if (touch) await s("Emulation.setTouchEmulationEnabled", { enabled: true });
  await s("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" });
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)],wait=ms=>new Promise(r=>setTimeout(r,ms)),vis=e=>{if(!e)return false;const b=e.getBoundingClientRect();return b.width>0&&b.height>0&&getComputedStyle(e).visibility!=="hidden"&&!e.closest("[inert]")};${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
  const tap = async (x, y) => { if (touch) { await s("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] }); await s("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] }); } else for (const type of ["mouseMoved", "mousePressed", "mouseReleased"]) await s("Input.dispatchMouseEvent", { type, x, y, button: type === "mouseMoved" ? "none" : "left", clickCount: type === "mouseMoved" ? 0 : 1 }); };
  const key = async (k) => { for (const type of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type, key: k, code: k, windowsVirtualKeyCode: { Escape: 27, Enter: 13, Tab: 9 }[k], text: k === "Enter" && type === "keyDown" ? "\r" : undefined }); await sleep(60); };
  const open = async (p, ms = 3000) => { await s("Page.navigate", { url: "about:blank" }); await s("Page.navigate", { url: URL0 + p }); for (let i = 0; i < 80; i++) { await sleep(150); if (await js(`return document.readyState==="complete"&&!!q("#mb")`).catch(() => 0)) break; } await sleep(ms); };

  for (const p of PAGES.filter((x) => !PART || (PART === "1") === (x === "/") && PART !== "3")) {
    await open(p, p === "/stock-analysis#file=ASML" ? 4500 : 3000);
    // ── currencies: chosen in the menu, as a reader does
    if (p !== "/contact") for (const c of CURS) {
      const r = await js(`q("#mb").click();await wait(80);q('#dd-cur [data-cur="${c}"]').click();const on=a('#dd-cur [aria-pressed=true]').map(b=>b.textContent).join();q("#np-x").click();await wait(700);
        const d=q("[data-spread]");if(d)a("[data-spread][aria-expanded=false]").slice(-1).forEach(b=>b.click());await wait(120);
        let bad=[];for(let i=0;i<20;i++){bad=(${FOREIGN})("${c}");if(!bad.length)break;await wait(300)}/* the simulation is drawn again: up to a few seconds */
        return{on,cur:SAINHE_CUR,bad,n:a("[data-amt]").length}`);
      ok(`${p} ${c}: every amount follows the menu`, r.on === c && r.cur === c && !r.bad.length, r);
    }
    ok(`${p}: nothing wider than the screen`, (await js(`return document.documentElement.scrollWidth`)) <= w);
    // ── the converted figure is the filed one × the rate of the table, to the last digit shown
    if (/stock/.test(p)) { const k = await js(`_sainheSetCurrency("CHF");await wait(300);return a("#sa-head .sa-dual").map(e=>{const n=t=>parseFloat(t.replace(/[^0-9.]/g,"")),v=e.closest(".sa-tile").querySelector(".sa-tile-v").textContent,o=e.textContent;return[v,o,n(v)/n(o),SAINHE_FX.CHF/SAINHE_FX[o.trim().slice(0,3)]]})`); ok(`${p}: converted at the published rate`, k.length >= 2 && k.every((x) => Math.abs(x[2] / x[3] - 1) < 0.002), k); }
    // ── (i): each one
    const n = await js(`document.documentElement.style.scrollBehavior="auto";/* the Lab loads when it comes near */let H=0,k=0;const lab=q("#sa-sec-lab");if(lab){lab.scrollIntoView({behavior:"instant"});for(let z=0;k<4&&z<40;z++){await wait(400);const x=document.documentElement.scrollHeight;k=x===H?k+1:0;H=x}}window.__i=a("#main .ci,#main .box-info-btn").filter(vis);return __i.length`), fail = [];
    for (let i = 0; i < n; i++) {
      const b = await js(`const e=__i[${i}];if(!vis(e))return null;e.scrollIntoView({block:"center",inline:"center",behavior:"instant"});let y=null,n=0;while(n++<40){await wait(25);const t=e.getBoundingClientRect().top;if(t===y)break;y=t;if(t<0||t>innerHeight)e.scrollIntoView({block:"center",behavior:"instant"})}if(e.matches(".box-info-btn"))await wait(500);/* a long jump: the finger waits for the picture */const r=e.getBoundingClientRect();return{x:r.x+r.width/2,y:r.y+r.height/2,k:e.className}`); if (!b) continue;
      await tap(b.x, b.y); await sleep(200);/* the bubble fades in for 120 ms */
      const r = await js(`const e=__i[${i}],t=e.matches(".ci")?q("#ci-tip.ci-vis"):e.parentElement.querySelector(".box-info-pop.bib-vis,.box-info-pop.bip-vis,.box-info-pop"),b=t&&t.getBoundingClientRect();
        return{open:!!t&&b.width>0&&getComputedStyle(t).visibility!=="hidden"&&+getComputedStyle(t).opacity>.5,exp:e.getAttribute("aria-expanded"),in:b&&b.left>=-1&&b.right<=innerWidth+1&&b.top>=-1,words:t?t.textContent.trim().length:0,link:t&&t.querySelector("a:not([hidden])")?.getAttribute("href"),path:location.pathname}`);
      if (!r.open || r.exp !== "true" || !r.in || r.words < 15 || (r.link && !/^\/learn/.test(r.link)) || r.path !== p.split("#")[0]) fail.push([i, b.k, r]);
      else (globalThis.LINKS ||= new Set()).add(r.link);
      await key("Escape"); if (await js(`return !!q("#ci-tip.ci-vis")||a(".box-info-btn[aria-expanded=true]").length>0`)) { fail.push([i, b.k, "Escape does not close it"]); }
    }
    ok(`${p}: the ${n} (i) marks open their explanation, inside the screen, and Escape closes it`, !fail.length && (n || !/^\/$|stock/.test(p)), fail.slice(0, 4));
    // ── arrows and crosses: one drawing
    const A = await js(`const arr=a("#main button,#dk-pr button,#sa-drawer button").filter(b=>!b.textContent.trim()&&b.matches(".ar"));const shape=b=>{const c=getComputedStyle(b),x=getComputedStyle(b,"::before");return[c.width,c.height,c.borderRadius,c.borderTopWidth,x.width,x.borderTopWidth].join()};
      return{shapes:[...new Set(arr.filter(vis).map(shape))],n:arr.filter(vis).length,typed:a("button,[role=button]").filter(b=>/^[‹›←→<>✕×▸▾▲▼⟨⟩]+$/.test(b.textContent.trim())).map(b=>b.outerHTML.slice(0,90))}`);
    ok(`${p}: ${A.n} arrow buttons, one drawing, none typed as a character`, A.shapes.length <= 1 && !A.typed.length, A);
    /* 22 Dec 2026: the new .ar landed on the small arrows of Rotation, which had the same name, and went live unseen */
    const K = await js(`return a(".ar,.xb").filter(e=>e.tagName!=="BUTTON"||e.textContent.trim()).map(e=>e.outerHTML.slice(0,90)).slice(0,4)`); ok(`${p}: the drawings of arrows and crosses are on buttons only`, !K.length, K);
    const O = await js(`return a("#main *").filter(e=>vis(e)&&!e.closest("svg")&&/^(button|span|div|i)$/i.test(e.tagName)&&e.getBoundingClientRect().height<70).filter(e=>{const q=e.parentElement,b=e.getBoundingClientRect(),c=q.getBoundingClientRect(),s=getComputedStyle(e);return s.position!=="absolute"&&s.position!=="fixed"&&s.float==="none"&&getComputedStyle(q).overflow==="visible"&&c.height>0&&b.height>c.height*1.6&&b.width>20&&getComputedStyle(q).display!=="inline"}).map(e=>e.parentElement.className+" > "+e.className).slice(0,6)`); ok(`${p}: nothing spills out of its box`, !O.length, O);
    if (p === "/") { const N = await js(`const o=[];for(const c of a("#sm-grid .sm-cell")){const B=c.getBoundingClientRect(),t=c.querySelector(".sm-c-name").firstChild;for(const m of t.textContent.matchAll(/\\S+/g)){const g=document.createRange();g.setStart(t,m.index);g.setEnd(t,m.index+m[0].length);const r=[...g.getClientRects()];if(new Set(r.map(x=>Math.round(x.top))).size>1||r.some(x=>x.right>B.right))o.push(m[0])}for(const e of c.querySelectorAll(".sm-c-vs,.sm-sig")){const x=e.getBoundingClientRect();if(x.bottom>B.bottom||x.right>B.right||x.left<B.left)o.push(t.textContent+": "+e.textContent)}}return o`); ok("Rotation: whole names, periods and signals in the 16 tiles", !N.length, N); }
    // ── corners
    const R = await js(`const o={};a("body *").filter(vis).forEach(e=>{if(e.closest("svg"))return;const c=getComputedStyle(e),b=e.getBoundingClientRect();[c.borderTopLeftRadius,c.borderBottomRightRadius].forEach(r=>{if(!r||r==="0px"||r==="50%"||/^(1|3|6|10|16)px$/.test(r))return;(o[r]||=[]).push(e.tagName+"."+e.className)})});for(const k in o)o[k]=[...new Set(o[k])].slice(0,5);return o`);
    ok(`${p}: only the agreed corner sizes`, !Object.keys(R).length, R);
  }
  if (!PART || PART === "3") {
  // ── the desk arrows move the card, the deck arrows go through the deck
  await open("/"); const D = await js(`const t=()=>a("#dk-desk h3:not(.dk-sr)").map(e=>e.textContent),x=t();q('#dk-desk [data-sh="1"]').click();const y=t();const c=()=>q(".dk-deck [aria-live]").textContent,m=c();q('.dk-deck [data-mv="1"]').click();const k=c();q('.dk-deck [data-mv="-1"]').click();return{x,y,m,k,z:c()}`);
  ok("the arrows of the desk and of a deck do their work", D.y[0] === D.x[1] && D.y[1] === D.x[0] && /^2 of/.test(D.k) && D.z === D.m, D);
  // ── the tour, from each page: each step lights a target that is on the screen, clear of the text
  for (const p of ["/", "/stock-analysis", "/learn", "/contact"]) {
    await open(p, 2500); await js(`scrollTo({top:900,behavior:"instant"});q("#mb").click();await wait(60);q("#onb-help").click()`); const steps = [];
    for (let i = 0; i < 6; i++) { await sleep(1000);
      const look = () => js(`if(!q("#onb-ov").classList.contains("on"))return null;const H=q("#onb-hole"),b=H.getBoundingClientRect(),t=q("#onb-tip").getBoundingClientRect(),c=document.elementsFromPoint(b.x+b.width/2,b.y+b.height/2).filter(e=>!e.closest("#onb-ov"))[0];return{n:q("#onb-step").textContent,t:q("#onb-title").textContent,lit:getComputedStyle(H).opacity,in:b.top>=-7&&b.left>=-7&&b.bottom<=innerHeight+7&&b.right<=innerWidth+7,clear:b.bottom<=t.top+1||b.top>=t.bottom-1||b.right<=t.left||b.left>=t.right,tip:t.top>=0&&t.bottom<=innerHeight,on:c&&c.closest("#dd-cur,.ci,.bib-wrap,#page-dots,a[href='/learn'],#onb-help")?1:0,box:[b.x,b.y,b.width,b.height].map(Math.round)}`);
      let r = await look(); const off = (x) => x && (+x.lit < .9 || !x.in || !x.clear || !x.tip || !x.on);
      for (let k = 0; k < 8 && off(r); k++) { await sleep(500); r = await look(); }     // a busy PC draws the move later; what is asked does not change
      if (!r) break; steps.push(r); await js(`q("#onb-next").click()`); }
    const f = steps.filter((r) => +r.lit < .9 || !r.in || !r.clear || !r.tip || !r.on);
    ok(`${p}: the ${steps.length} steps of the tour light their target`, steps.length >= (p === "/" ? 5 : 3) && !f.length, f.length ? f : steps.map((r) => r.t));
    ok(`${p}: after the tour the page is usable`, await js(`return !q("#onb-ov").classList.contains("on")&&!document.documentElement.classList.contains("nav-open")&&!q("#main").inert`));
  }
  // ── the quality drawer names a currency on every figure; Tab leaves a bubble from its own mark
  await open("/stock-analysis", 3500); const Q = await js(`_sainheSetCurrency("CHF");q("#sa-quality-badge").click();await wait(500);const t=a(".sa-chk tbody td:nth-child(2)").filter(e=>/\\d/.test(e.textContent)&&e.colSpan===1).map(e=>e.textContent);return{n:t.length,bad:t.filter(x=>!/^CHF /.test(x)).slice(0,4)}`); ok("cross-checked figures are in the currency of the menu", Q.n > 40 && !Q.bad.length, Q);
  if (!touch) { await open("/"); await js(`window.__m=a("#main .ci[data-tab]").filter(vis)[3];__m.scrollIntoView({block:"center",behavior:"instant"});__m.focus()`); await key("Enter"); await key("Tab"); ok("Tab after a bubble goes on from its mark", await js(`const e=document.activeElement;return e!==document.body&&!q("#ci-tip.ci-vis")&&!!(__m.compareDocumentPosition(e)&4)&&!e.closest("#ci-tip")`), await js("return document.activeElement.outerHTML.slice(0,120)")); }
  }
  ok("0 script errors", !errs.length, errs);
  console.log(`── ${name} ${w}×${h}: ${out.filter((l) => l[0] === "✓").length}/${out.length}\n` + out.filter((l) => l[0] === "✗").join("\n"));
}
const C = await openChrome();
try {
  await Promise.all(SIZES.map((x) => run(C, ...x)));
  // ── « Read more »: each link points to a row that exists on Learn
  const html = await (await fetch(URL0 + "/learn")).text(), L = [...(globalThis.LINKS || [])].filter(Boolean), dead = L.filter((l) => { const m = /#open-lrn-([^-]+(?:-[^-]+)*?)(?:--(.+))?$/.exec(l); return m && !(html.includes(`id="lrn-${m[1]}"`) || html.includes(`id="lrn-panel-${m[1]}"`) || html.includes(`data-topic="${m[1]}"`)) || (m && m[2] && !html.includes(`id="lrn-row-${m[2]}"`) && !html.includes(`-${m[2]}"`)); });
  if (dead.length) bad++; console.log(`${dead.length ? "✗" : "✓"} ${L.length} « Read more » links lead to a Learn row ${dead.join(" ")}`);
} finally { await C.close(); }
console.log(bad ? `uniform: ${bad} to fix` : "uniform: all good"); process.exit(bad ? 1 : 0);

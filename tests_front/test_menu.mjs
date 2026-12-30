/* The menu on the right, used as a reader would: real clicks and keys, on a desktop and on a phone.
 *   node tests_front/test_menu.mjs [url]          No dependency: Node 22+ and Chrome. CASE=back: the cases of that name alone; NOT=back: the others. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const PAGES = { "/": 7, "/stock-analysis": 6, "/learn": 5, "/contact": 5 };
let bad = 0;

async function run(name, w, h) {
  const C = await openChrome(), out = [], errs = [];
  try {
    const { targetId } = await C.send("Target.createTarget", { url: "about:blank" }), { sessionId: S } = await C.send("Target.attachToTarget", { targetId, flatten: true });
    C.on((m) => { if (m.sessionId === S && m.method === "Runtime.exceptionThrown") errs.push(m.params.exceptionDetails.exception?.description?.slice(0, 200) || m.params.exceptionDetails.text); });
    const s = (m, p) => C.send(m, p, S); await s("Runtime.enable"); await s("Page.enable"); await s("Emulation.setFocusEmulationEnabled", { enabled: true });
    await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: w < 800 });
    await s("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
    await s("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" });
    const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)],vis=e=>{if(!e)return false;const b=e.getBoundingClientRect();return b.width>0&&b.height>0&&getComputedStyle(e).visibility!=="hidden"&&!e.closest("[inert]")};${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
    const until = async (e, ms = 8000) => { const t = Date.now(); while (Date.now() - t < ms) { if (await js(`return !!(${e})`)) return true; await sleep(100); } return false; };
    const open = async (path) => { await s("Page.navigate", { url: "about:blank" }); await s("Page.navigate", { url: URL0 + path }); await until(`document.readyState==="complete"&&q("#hdr")`); await sleep(1500); };
    const click = async (sel) => { const p = await js(`const e=q(${JSON.stringify(sel)});if(!vis(e))return null;e.scrollIntoView({block:"nearest",behavior:"instant"});await new Promise(r=>setTimeout(r,120));const b=e.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2,t=document.elementFromPoint(x,y);return{x,y,hit:!!t&&(e===t||e.contains(t)||t.contains(e))}`);
      if (!p) throw new Error("absent or hidden: " + sel); if (!p.hit) throw new Error("covered: " + sel);
      for (const type of ["mousePressed", "mouseReleased"]) await s("Input.dispatchMouseEvent", { type, x: p.x, y: p.y, button: "left", clickCount: 1 }); await sleep(450); };
    const key = async (k, mod = 0) => { for (const type of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type, key: k, code: k, modifiers: mod, windowsVirtualKeyCode: { Escape: 27, Tab: 9, Enter: 13, ArrowLeft: 37, ArrowRight: 39 }[k], text: k === "Enter" ? "\r" : undefined }); await sleep(250); };
    const ok = (t, c, info = "") => { if (!c) bad++; out.push(`${c ? "✓" : "✗"} ${t}${c ? "" : "  → " + JSON.stringify(info)}`); };
    const tryIt = async (t, f) => { if ((process.env.CASE && !t.startsWith(process.env.CASE)) || (process.env.NOT && t.startsWith(process.env.NOT))) return; try { await f(); } catch (e) { ok(t, false, e.message); } };
    const isOpen = `document.documentElement.classList.contains("nav-open")`;

    for (const [path, n] of Object.entries(PAGES)) await tryIt("header " + path, async () => {
      await open(path);
      const r = await js(`const hd=q("#hdr"),b=q("#mb").getBoundingClientRect(),H=hd.getBoundingClientRect();return{links:a("#hdr a:not(.logo),#msec a").filter(vis).map(e=>e.textContent),right:H.right-b.right,bars:a("#mb i").length,small:a("#hdr button").filter(vis).filter(e=>{const x=e.getBoundingClientRect();return Math.min(x.width,x.height)<44}).map(e=>e.id),over:document.documentElement.scrollWidth-innerWidth,ex:q("#mb").getAttribute("aria-expanded"),lab:q("#mb").getAttribute("aria-label")}`);
      ok(`${path}: no section link in the header, three bars at its right end, targets of 44 px`, !r.links.length && r.right < 24 && r.bars === 3 && !r.small.length && r.over <= 0 && r.ex === "false" && r.lab === "Menu", r);
      const cat = await js(`return a("#nav-panel .np-cat").map(c=>c.querySelector("a").getAttribute("href")+":"+c.querySelectorAll("li a").length).join()`);
      ok(`${path}: the panel lists the four pages with their sections`, cat === "/:7,/stock-analysis:7,/learn:5,/contact:5", cat);
      ok(`${path}: closed, nothing of the panel can be reached`, await js(`return q("#nav-panel").inert&&!a("#nav-panel a,#nav-panel button").some(vis)`));
    });
    await tryIt("open", async () => {
      await open("/"); await click("#mb");
      const r = await js(`const p=q("#nav-panel"),b=p.getBoundingClientRect();return{open:${isOpen},ex:q("#mb").getAttribute("aria-expanded"),lab:document.activeElement.getAttribute("aria-label"),cross:Math.round(b.right-q("#np-x").getBoundingClientRect().right),top:document.elementFromPoint(b.x+40,30).closest("#nav-panel")!==null,right:Math.round(document.documentElement.clientWidth-b.right),vis:a("#nav-panel li a").filter(vis).length,main:q("#main").inert,hero:q("#hero").closest("[inert]")!==null,small:a("#nav-panel a,#nav-panel button").filter(vis).filter(e=>e.getBoundingClientRect().height<44).map(e=>e.textContent.trim()),wide:p.scrollWidth-p.clientWidth,cur:a("#nav-panel [aria-current=page]").map(e=>e.textContent.trim()).join()}`);
      ok("click: open on the right, its cross in its own corner and nothing over it, 24 sections visible at once, page behind out of reach", r.open && r.ex === "true" && r.lab === "Close menu" && r.right === 0 && r.cross < 40 && r.top && r.vis === 24 && r.main && r.hero && !r.small.length && r.wide <= 0, r);
      ok("the current page is marked", r.cur === "Dashboard", r.cur);
      const f = []; for (let i = 0; i < 45; i++) { await key("Tab"); f.push(await js(`const e=document.activeElement;return e===document.body||!!e.closest("#nav-panel")`)); }
      ok("Tab stays in the panel", f.every(Boolean), f);
      const y = await js("return location.pathname"); await js(`document.activeElement.blur()`); await key("ArrowRight"); await sleep(600);
      ok("an arrow key does not change the page under the open menu", (await js("return location.pathname")) === y && (await js(`return ${isOpen}`)));
      await key("Escape"); ok("Escape closes it and gives the focus back to the button", await js(`return !${isOpen}&&document.activeElement===q("#mb")&&!q("#main").inert&&q("#nav-panel").inert`), await js("return document.activeElement.id"));
      await key("Enter"); ok("Enter opens it", await js(`return ${isOpen}`)); await click("#np-x"); ok("the cross closes it", !(await js(`return ${isOpen}`)));
      if (w > 800) { await click("#mb"); for (const type of ["mousePressed", "mouseReleased"]) await s("Input.dispatchMouseEvent", { type, x: 200, y: 500, button: "left", clickCount: 1 }); await sleep(400); ok("a click beside it closes it", !(await js(`return ${isOpen}`))); }
    });
    await tryIt("same page", async () => { await open("/"); await click("#mb"); await click('#nav-panel a[href="/#nav-rotation"]'); await sleep(1800);
      const r = await js(`return{open:${isOpen},top:Math.round(q("#nav-rotation").getBoundingClientRect().top),hash:location.hash,h:q("#hdr").getBoundingClientRect().bottom}`);
      ok("a section of this page: closed, scrolled there, link in the address", !r.open && r.hash === "#nav-rotation" && r.top > r.h - 60 && r.top < h * 0.6, r); });
    await tryIt("other page", async () => { await js("window.__same=1"); await click("#mb"); await click('#nav-panel a[href="/stock-analysis#nav-sa-lab"]'); await until(`location.pathname==="/stock-analysis"&&q("#nav-sa-lab")`); await sleep(5000);
      const r = await js(`return{top:Math.round(q("#nav-sa-lab").getBoundingClientRect().top),hash:location.hash,open:${isOpen}}`);
      ok("a section of another page: opened at that section", r.hash === "#nav-sa-lab" && !r.open && r.top > 0 && r.top < h * 0.6, r);
      await click("#mb"); ok("the mark follows the page", (await js(`return a("#nav-panel [aria-current=page]").map(e=>e.textContent.trim()).join()`)) === "Stock Analysis"); await key("Escape");
      await js("history.back()"); ok("the back button returns to the Dashboard", await until(`location.pathname==="/"&&q("#box-macro")`), await js("return location.href")); });
    await tryIt("back", async () => { await open("/"); await js("window._sainheOpen(2)"); await until(`location.pathname==="/learn"&&q("#mm-wrap")`); await sleep(900); const n = await js("return history.length");
      await click("#mb"); const was = await js(`return ${isOpen}`); await js("history.back()"); await sleep(600);
      ok("the browser's Back closes the open menu and stays on the page", was && await js(`return !${isOpen}&&location.pathname==="/learn"&&!!q("#mm-wrap")&&!q("#main").inert`), await js("return location.href"));
      await click("#mb"); await click("#np-x"); await sleep(400); await click("#mb"); await click('#nav-panel a[href="/stock-analysis#nav-sa-lab"]'); await until(`location.pathname==="/stock-analysis"&&q("#nav-sa-lab")`); await sleep(900);
      const m = await js("return history.length"); await js("history.back()"); await until(`q("#mm-wrap")`); await sleep(500); const one = await js(`return location.pathname`); await js("history.back()");
      ok("opened, closed, then a section of another page: no dead step, each Back shows another page", m === n + 1 && one === "/learn" && await until(`location.pathname==="/"&&q("#box-macro")`), [n, m, one, await js("return location.href")]); });
    await tryIt("back, again and again", async () => { await open("/learn"); await open("/"); const seen = [];
      for (let i = 0; i < 5; i++) { await click("#mb"); await click('#nav-panel .np-cat h2 a[href="/learn"]'); await until(`location.pathname==="/learn"&&q("#mm-wrap")`); await sleep(700); await js("history.back()").catch(() => 0); await until(`location.pathname==="/"&&q("#box-macro")`, 4000); await sleep(700); seen.push(await js("return location.pathname").catch(() => "left")); }
      ok("menu, Learn, Back, five times: always the Dashboard, never out of the site", seen.join() === "/,/,/,/,/", seen); });
    await tryIt("back, forward and reload", async () => { await open("/learn"); await click("#mb"); const n = await js("return history.length"); await js("history.back()"); await sleep(500); const shut = await js(`return !${isOpen}`); await js("history.forward()"); await sleep(500);
      ok("Forward opens the menu that Back has closed", shut && await js(`return ${isOpen}&&history.length===${n}`));
      await s("Page.reload"); await until(`document.readyState==="complete"&&q("#hdr")`); await sleep(1500); ok("reloaded with the menu open: the page, without a dead step", await js(`return !${isOpen}&&!(history.state||{}).mn&&location.pathname==="/learn"`), await js("return JSON.stringify(history.state)")); });
    await tryIt("back, pages of their own", async () => { for (const path of ["/profile", "/404"]) { await open(path); await click("#mb"); await click('#nav-panel a[href="/stock-analysis#nav-sa-lab"]');
      ok(`${path}: a link of the menu leads to its section`, await until(`location.pathname==="/stock-analysis"&&location.hash==="#nav-sa-lab"&&q("#nav-sa-lab")`), await js("return location.href")); } });
    await tryIt("back, long walk", async () => { const at = (p) => until(`location.pathname==="${p}"&&+document.documentElement.dataset.pageIndex===${Object.keys(PAGES).indexOf(p)}`), seen = [];
      await open("/"); for (const p of ["/learn", "/contact", "/", "/stock-analysis"]) { await click("#mb"); await click(`#nav-panel .np-cat h2 a[href="${p}"]`); await at(p); await sleep(900); }
      for (const p of ["/", "/contact", "/learn", "/"]) { await js("history.back()"); await at(p); await sleep(900); seen.push(await js("return location.pathname")); }
      ok("four pages chosen one after the other: each Back shows the one before", seen.join() === "/,/contact,/learn,/", seen);
      await click("#mb"); await click('#nav-panel .np-cat h2 a[href="/contact"]'); await at("/contact"); await sleep(900); const n = await js("return history.length");
      for (const [k, p] of [["ArrowLeft", "/learn"], ["ArrowLeft", "/stock-analysis"], ["ArrowLeft", "/"], ["ArrowRight", "/stock-analysis"], ["ArrowRight", "/learn"]]) { await js("document.activeElement.blur()"); await key(k); await at(p); await sleep(900); }
      const m = await js("return history.length"), turned = []; for (const p of ["/stock-analysis", "/", "/stock-analysis", "/learn", "/contact"]) { await js("history.back()"); await at(p); await sleep(900); turned.push(await js("return location.pathname")); }
      ok("five pages turned with the arrows: each Back shows the one before, down to the page chosen first", m === n + 5 && turned.join() === "/stock-analysis,/,/stock-analysis,/learn,/contact", [n, m, turned]); });
    await tryIt("back, fingers and arrows", async () => { const at = (p) => until(`location.pathname==="${p}"&&+document.documentElement.dataset.pageIndex===${Object.keys(PAGES).indexOf(p)}&&q("#main").style.opacity==="1"`);
      const turn = async (d, p) => { if (w > 800) { await js("document.activeElement.blur()"); await key(d > 0 ? "ArrowRight" : "ArrowLeft"); } else await js(`const x0=${d > 0 ? 300 : 80},o=x=>[new Touch({identifier:1,target:document.body,clientX:x,clientY:300})];document.body.dispatchEvent(new TouchEvent("touchstart",{bubbles:true,touches:o(x0)}));document.body.dispatchEvent(new TouchEvent("touchend",{bubbles:true,changedTouches:o(x0-(${d})*200)}))`); const r = await at(p); await sleep(300); return r; };
      const back = async (p) => { await js("history.back()"); const r = await at(p); await sleep(300); return r; };
      await open("/"); const a = [await turn(1, "/stock-analysis"), await turn(1, "/learn"), await turn(1, "/contact"), await turn(-1, "/learn"), await back("/contact"), await back("/learn"), await back("/stock-analysis"), await back("/")];
      ok("to Contact, one page back by gesture, then Back: Contact, Learn, Stock Analysis, Dashboard", a.every(Boolean), a);
      await open("/"); const b = [await turn(1, "/stock-analysis"), await turn(1, "/learn"), await turn(1, "/contact"), await back("/learn"), await turn(1, "/contact"), await back("/learn")]; ok("Back, a page forward, Back: the same page again", b.every(Boolean), b);
      await js("history.back();await new Promise(r=>setTimeout(r,60));history.back()"); ok("Back twice at once: the page shown is the one of the address", await at("/"), await js("return location.pathname+' '+document.documentElement.dataset.pageIndex")); });
    await tryIt("shared link", async () => { await open("/learn#learn-mindmap"); await sleep(1500); const t = await js(`return Math.round(q("#learn-mindmap").getBoundingClientRect().top)`); ok("a shared section link opens at the section", t > 0 && t < h * 0.6, t); });
    await tryIt("settings", async () => { for (const path of Object.keys(PAGES)) {
      await open(path); await js(`localStorage.sainhe_theme="light"`); await open(path); await click("#mb"); await click("#np-theme button[data-theme-set=dark]");
      ok(`${path}: theme from the panel, kept`, await js(`return document.documentElement.dataset.theme==="dark"&&localStorage.sainhe_theme==="dark"&&q("#np-theme [data-theme-set=dark]").getAttribute("aria-pressed")==="true"`));
      await click('#dd-cur [data-cur="CHF"]'); ok(`${path}: currency from the panel, kept`, await js(`return window.SAINHE_CUR==="CHF"&&localStorage.sainhe_currency==="CHF"&&q('#dd-cur [data-cur="CHF"]').getAttribute("aria-pressed")==="true"`));
      const seen = `return getComputedStyle(document.body.appendChild(Object.assign(document.createElement("span"),{className:"ci"}))).visibility+document.documentElement.dataset.ci`; await click("#np-ci [data-ci-set=off]"); const off = await js(seen); await click("#np-ci [data-ci-set=on]"); const on = await js(seen); ok(`${path}: the (i) marks hide and come back`, off === "hiddenoff" && on === "visibleon", [off, on]);
      await js("localStorage.clear();localStorage.sainhe_onboarded='1'"); } });
    await tryIt("settings, clear", async () => { await open("/"); await click("#mb");      /* 26 Dec 2026, owner: « un peu flou et mal espacé » */
      const r = await js(`const b=e=>e.getBoundingClientRect(),P=b(q("#nav-panel")),S=a(".np-set");return{left:new Set(S.map(e=>Math.round(b(e.querySelector("span")).left))).size,seg:new Set(S.map(e=>Math.round(b(e.querySelector(".np-seg")).left)+"/"+Math.round(b(e.querySelector(".np-seg")).width))).size,small:a(".np-sets *,.np-prof *").filter(e=>vis(e)&&[...e.childNodes].some(n=>n.nodeType===3&&n.nodeValue.trim())&&!e.matches(".np-i")&&parseFloat(getComputedStyle(e).fontSize)<14).map(e=>e.textContent),low:a(".np-sets button,.np-prof a").filter(e=>vis(e)&&b(e).height<44).length,cut:a(".np-set>span").filter(e=>e.scrollWidth>e.clientWidth+1).map(e=>e.textContent)}`);
      ok("settings: names in one column, choices in another of one width, nothing under 14px, nothing cut, 44px to touch", r.left === 1 && r.seg === 1 && !r.small.length && !r.low && !r.cut.length, r);
      if (!(await js(`return !!q(".np-prof")`))) return;                             /* sainhe.com: no accounts, no door */
      const door = () => js(`return a(".np-prof [data-guest]").filter(vis).map(e=>e.textContent).join("|")`), out = await door();
      ok("the guest signs in from the menu, at its top", /Sign in$/.test(out) && await js(`return q(".np-acts a.main").getAttribute("href")==="/profile"&&q(".np-prof").getBoundingClientRect().bottom<innerHeight`), out);
      await js("localStorage.sainhe_guest='1'"); await click("#np-x"); await click("#mb"); const inn = await door();
      ok("signed in: open the profile, or sign out", /signed in\.\|Open\|Sign out$/.test(inn), inn); await js("localStorage.removeItem('sainhe_guest')"); });
    await tryIt("tour", async () => { await open("/"); await click("#mb"); await click("#onb-help"); await sleep(900); const r = await js(`return{on:q("#onb-ov").classList.contains("on"),n:q("#onb-step").textContent,body:q("#onb-body").textContent,hole:q("#onb-hole").getBoundingClientRect().toJSON(),cur:q("#dd-cur").getBoundingClientRect().toJSON(),vis:vis(q("#dd-cur"))||${isOpen}}`);
      ok("the guided tour starts from the panel and shows the currency where it now is", r.on && /of 5/.test(r.n) && Math.abs(r.hole.x + 6 - r.cur.x) < 3 && Math.abs(r.hole.y + 6 - r.cur.y) < 3 && r.vis, r);
      for (let i = 0; i < 5; i++) { await js(`q("#onb-next").click()`); await sleep(700); } ok("the tour ends with the page usable again", await js(`return !q("#onb-ov").classList.contains("on")&&!${isOpen}&&!q("#main").inert`)); });
    ok("0 script errors", !errs.length, errs);
    console.log(`── ${name} ${w}×${h}: ${out.filter((l) => l[0] === "✓").length}/${out.length}\n` + out.filter((l) => l[0] === "✗").join("\n"));
  } finally { await C.close(); }
}
await Promise.all([run("desktop", 1440, 900), run("phone", 390, 844)]);
console.log(bad ? `menu: ${bad} to fix` : "menu: all good"); process.exit(bad ? 1 : 0);

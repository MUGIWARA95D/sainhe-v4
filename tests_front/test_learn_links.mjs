/* Learn and Get in Touch in the new design (task learn-contact-refonte, 22 Dec 2026): every anchor and every shared link
 * still opens what it opened, and each guide is a deck of cards you open, walk through and come back from.
 *   node tests_front/test_learn_links.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, "");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let fails = 0;
const ok = (c, name, why = "") => { fails += !c; console.log(c ? "✓" : "✗", name, c ? "" : why); };

// every topic and row the (i) marks and « Read more » links of the other pages ask for
const html = async (p) => (await fetch(URL0 + p)).text(), learn = await html("/learn");
const wanted = new Set();
for (const p of ["/", "/stock-analysis"]) for (const m of (await html(p)).matchAll(/\/learn#((?:open-)?lrn-[\w-]+)|data-tab="([\w-]+)"(?:[^>]*?data-row="([\w-]+)")?/g))
  wanted.add(m[1] ? m[1].replace(/^(open-)?lrn-/, "") : m[2] + (m[3] ? "--" + m[3] : ""));
const lost = [...wanted].filter((w) => { const [tab, row] = w.split("--"); return !learn.includes(`data-tab="${tab}"`) || (row && !learn.includes(`id="lrn-row-${row}"`)); });
ok(wanted.size > 10 && !lost.length, `${wanted.size} links from the other pages lead to a topic that exists`, lost.join(", "));

// lowest contrast of the texts on screen inside `sel` (every layer behind the text is blended)
const CONTRAST = `(sel)=>{const P=c=>{const m=c.match(/[\\d.]+/g).map(Number);return[m[0],m[1],m[2],m[3]??1]},mix=(a,b)=>[0,1,2].map(i=>a[i]*a[3]+b[i]*(1-a[3])).concat(1),
 L=c=>{const f=c.slice(0,3).map(v=>(v/=255)<=.03928?v/12.92:((v+.055)/1.055)**2.4);return .2126*f[0]+.7152*f[1]+.0722*f[2]};let worst=[99,""],small=[99,""],n0=0;
 for(const root of document.querySelectorAll(sel)){const w=document.createTreeWalker(root,4);while(w.nextNode()){const n=w.currentNode,e=n.parentElement;if(!n.nodeValue.trim()||!e.checkVisibility({opacityProperty:true,visibilityProperty:true})||e.closest("svg,script,style,[inert]"))continue;
 n0++;const ls=[];let o=1;for(let x=e;x;x=x.parentElement){const s=getComputedStyle(x);ls.push(P(s.backgroundColor));o*=+s.opacity}let bg=[247,241,227,1];for(const l of ls.reverse())bg=mix(l,bg);
 const f=P(getComputedStyle(e).color);f[3]*=o;const a=L(mix(f,bg)),b=L(bg),c=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);if(c<worst[0])worst=[+c.toFixed(2),n.nodeValue.trim().slice(0,50)];
 const z=parseFloat(getComputedStyle(e).fontSize);if(z<small[0])small=[z,n.nodeValue.trim().slice(0,50)]}}return{worst,small,n0}}`;

async function run(name, w, h, touch) {
  const Ch = await openChrome(), errs = [];
  try {
    const { targetId } = await Ch.send("Target.createTarget", { url: "about:blank" }), { sessionId: X } = await Ch.send("Target.attachToTarget", { targetId, flatten: true });
    Ch.on((m) => { if (m.sessionId === X && m.method === "Runtime.exceptionThrown") errs.push(m.params.exceptionDetails.exception?.description?.slice(0, 200) || m.params.exceptionDetails.text); });
    const s = (m, p) => Ch.send(m, p, X); await s("Runtime.enable"); await s("Page.enable");
    await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch });
    await s("Emulation.setFocusEmulationEnabled", { enabled: true });
    await s("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" });
    const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)];${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
    const until = async (e, n = 80) => { for (let i = 0; i < n; i++) { if (await js(`return !!(${e})`).catch(() => false)) return true; await sleep(100); } return false; };
    const open = async (path) => { await s("Page.navigate", { url: "about:blank" }); await s("Page.navigate", { url: URL0 + path }); await until(`document.readyState==="complete"&&q("#foot,footer")`); };
    const seen = (sel) => `(()=>{const e=q(${JSON.stringify(sel)});if(!e||!e.checkVisibility({opacityProperty:true}))return false;const r=e.getBoundingClientRect();return r.top<innerHeight*.75&&r.bottom>60})()`;
    const key = async (k) => { for (const type of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type, key: k, code: k, windowsVirtualKeyCode: { Enter: 13 }[k], ...(k === "Enter" && type === "keyDown" ? { text: "\r" } : {}) }); };
    const look = async (where, sel) => { await js(`for(let y=0;y<document.documentElement.scrollHeight;y+=400){scrollTo({top:y,behavior:"instant"});await new Promise(r=>setTimeout(r,60))}`); await sleep(900);
      for (const t of ["light", "dark"]) { await js(`document.documentElement.dataset.theme="${t}"`); await sleep(350);
      const r = await js(`return (${CONTRAST})(${JSON.stringify(sel)})`); ok(r.n0 > 20 && r.worst[0] >= 4.5, `${where}, ${t}: every text reads (${r.n0} texts, lowest contrast ${r.worst[0]})`, `« ${r.worst[1]} »`); if (t === "light") ok(r.small[0] >= 12, `${where}: nothing under 12 px (${r.small[0]})`, `« ${r.small[1]} »`); }
      await js(`document.documentElement.dataset.theme="light"`); };
    console.log(`── ${name} ${w}×${h}`);

    // links people already have
    for (const id of ["learn-whyfinance", "learn-guidelines", "learn-mindmap", "learn-dashboard", "learn-stockanalysis"]) { await open("/learn#" + id); ok(await until(seen("#" + id)), `#${id} in view`); }
    await open("/learn#open-lrn-macro--erp"); ok(await until(seen("#lrn-row-erp")), "#open-lrn-macro--erp opens Macro at the equity risk premium");
    await open("/learn#open-lrn-sa-file"); ok(await until(seen("#lrn-sa-file")), "#open-lrn-sa-file opens the company file guide");
    await open("/learn#lrn-rotation"); ok(await until(seen("#learn-dashboard")), "#lrn-rotation shows the Dashboard guide");
    for (const id of ["ct-about", "ct-story", "ct-reach", "ct-roadmap", "ct-legal"]) { await open("/contact#" + id); ok(await until(seen("#" + id)), `#${id} in view`); }
    await open("/contact#lrn-legal-privacy"); ok(await until(seen("#lrn-legal-privacy")), "#lrn-legal-privacy opens the privacy notice");

    await open("/learn#open-lrn-nothing"); ok(await until(seen(".tp-miss")), "a link to a topic that does not exist says so, above those that do");
    // the decks
    for (const [page, n] of [["/learn", [9, 8]], ["/contact", [5]]]) {
      await open(page); await sleep(1200);
      const got = await js(`return a(".tp-deck").map(d=>d.querySelectorAll(".tp-card").length)`);
      ok(JSON.stringify(got) === JSON.stringify(n), `${page}: one card per topic (${n})`, JSON.stringify(got));
      if (!got.length) continue;
      ok(await js(`return a(".tp-card").every(c=>c.querySelector("h3,h4").textContent.trim()&&c.querySelector("p").textContent.trim().length>20)`), "each card says what its topic holds");
      await look(page + " closed", "main .sec-band");
      const W = `a(".lrn-wrap").filter(x=>x.querySelector(".tp-deck"))[0]`;
      await js(`${W}.querySelectorAll(".tp-card")[1].scrollIntoView({block:"center"});${W}.querySelectorAll(".tp-card button")[1].focus()`); await sleep(300);
      await key("Enter"); await sleep(900);
      const id = await js(`return ${W}.querySelector(".lrn-tab-panel.active")?.id`);
      ok(!!id && (await js(`return !${W}.querySelector(".tp-deck").checkVisibility()`)), "Enter on a card opens its topic in place of the deck", String(id));
      ok(await js(seen("#" + id + " .lrn-panel-title").replace(/^/, "return ")), "the topic's title is on screen");
      ok(await js(`return document.activeElement?.closest(".lrn-tab-panel")?.id===${JSON.stringify(id)}`), "the keyboard follows into the topic");
      const hash = await js(`return location.hash`); ok(hash.endsWith(id.slice(4)), "the address is the topic's: it can be shared", hash);
      await js(`${W}.querySelector(".lrn-tab-panel.active [data-tp=next]").click()`); await sleep(900);
      const id2 = await js(`return ${W}.querySelector(".lrn-tab-panel.active")?.id`); ok(id2 && id2 !== id && await js("return " + seen("#" + id2 + " .lrn-panel-title")), "« Next » opens the following topic at its top", String(id2));
      const shared = await js(`return location.hash`); await open(page + shared); ok(await until(seen("#" + id2)), `the shared link ${shared} opens it again`);
      await js(`${W}.querySelector(".lrn-tab-panel.active [data-tp=all]").click()`); await sleep(900);
      ok(await js(`return ${W}.querySelector(".tp-deck").checkVisibility()&&!${W}.querySelector(".lrn-tab-panel.active")&&!!document.activeElement.closest(".tp-card")`), "« All topics » brings the deck back, on the card just read");
      // back to the topics from the middle of a long one, with the page's own button then with the browser's
      const mid = await js(`${W}.querySelectorAll(".tp-card button")[2].click();await new Promise(r=>setTimeout(r,900));const p=${W}.querySelector(".lrn-tab-panel.active"),r=p.getBoundingClientRect();scrollBy({top:r.top+r.height*.45,behavior:"instant"});await new Promise(r=>setTimeout(r,300));
        return [...p.querySelectorAll("[data-tp=top],[data-tp=all]"),...${W}.querySelectorAll(".lrn-toc-link")].some(b=>{if(!b.checkVisibility())return false;const x=b.getBoundingClientRect();return x.top>=0&&x.bottom<=innerHeight&&document.elementFromPoint(x.x+x.width/2,x.y+x.height/2)?.closest("button")===b})`);
      ok(mid, "in the middle of a long topic, a way back to the others is on screen");
      await js(`history.back()`); await sleep(1500);
      ok(await js(`return location.pathname===${JSON.stringify(page)}&&${W}.querySelector(".tp-deck").checkVisibility()&&!${W}.querySelector(".lrn-tab-panel.active")&&!!document.activeElement.closest(".tp-card")`), "the browser's back button closes the topic and stays on the page", await js("return location.href"));
      await js(`history.forward()`); await sleep(1800); ok(await js(`return !!${W}.querySelector(".lrn-tab-panel.active")`), "and forward opens it again"); await js(`history.back()`); await sleep(900);
      // « All topics » twice, then the browser's back button ONCE: it must leave no step that does nothing
      const was = await js(`return location.hash+"|"+history.length`);
      for (const i of [1, 2]) { await js(`${W}.querySelectorAll(".tp-card button")[${i}].click()`); await sleep(700); await js(`${W}.querySelector(".lrn-tab-panel.active [data-tp=all]").click()`); await sleep(1000); }
      ok(await js(`return location.hash`) === was.split("|")[0], "opening and closing two topics leaves the address where it was: no dead step for the back button", was + " → " + await js(`return location.hash+"|"+history.length`));
      if (page === "/learn") ok(!/\bMONDE\b|\bASIE\b/.test(await js(`return document.querySelector("main").textContent`)), "the regions have the names of the tabs: World, Asia");
      // every topic, open
      await js(`a(".lrn-tab-panel").forEach(p=>p.classList.add("active"))`);
      await look(page + " topics", ".lrn-tab-panel");
      ok(await js(`return document.documentElement.scrollWidth<=innerWidth+1`), "no sideways scroll of the page, every topic open", String(await js(`return document.documentElement.scrollWidth`)));
      if (touch) { const t = await js(`return a("main .sec-band :is(button,summary)").filter(b=>b.checkVisibility()&&(b.closest(".tp-card")||b).getBoundingClientRect().height<43.5).map(b=>b.textContent.trim().slice(0,20)||b.id)`); ok(!t.length, "every button is at least 44 px high", t.join(", ")); }
    }

    // the map: something to see at once, not after fifteen seconds
    await open("/learn#learn-mindmap"); await until(seen("#mm-svg")); await sleep(2500);
    const vis = await js(`const b=q("#mm-svg").getBoundingClientRect(),c=a("#mm-svg circle");return c.filter(x=>{const r=x.getBoundingClientRect(),X=r.x+r.width/2,Y=r.y+r.height/2;return X>b.left&&X<b.right&&Y>b.top&&Y<b.bottom}).length/c.length`);
    ok(vis >= 0.95, "the whole map is in its frame within seconds", `${Math.round(vis * 100)} %`);
    ok(errs.length === 0, "no script error", errs.join(" | "));
  } finally { Ch.close?.(); }
}
const only = process.env.ONLY;        // ONLY=phone runs one screen: three runs side by side take a third of the time
if (!only || only === "desktop") await run("desktop", 1440, 900, false);
if (!only || only === "phone") await run("phone", 390, 844, true);
if (!only || only === "tablet") await run("tablet", 820, 1180, true);
console.log(`learn links: ${fails ? fails + " to fix" : "all good"}`);
process.exit(fails ? 1 : 0);

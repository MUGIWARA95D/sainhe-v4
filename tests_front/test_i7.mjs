/* The field at the top of the menu (idee-i7, 23 Dec 2026): a name typed there leads to the company, the explained word, the section or
 * the box in one tap, or with the keyboard alone. Nothing typed leaves the browser, nothing is kept.
 *   node tests_front/test_i7.mjs [url]          No dependency: Node 22+ and Chrome. ONLY=tablet: one screen alone.
 * 1. the index: true names, every target there; 2. a reader on four screens, light and dark; 3. when the index does not come. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const NONE = "No company, market, figure, section or explained word has that name.", LABEL = "Find a company, a term or a section", KINDS = ["Company", "Section", "Indicator", "Market", "Term"];
let bad = 0, n = 0;
const ok = (t, c, info = "") => { n++; if (!c) { bad++; console.log(`✗ ${t}  → ${(typeof info === "string" ? info : JSON.stringify(info) ?? "").slice(0, 700)}`); } };
const tryIt = async (t, f) => { try { await f(); } catch (e) { ok(t, false, e.message); } };
const get = async (p) => { const r = await fetch(URL0 + p); return r.ok ? r.text() : ""; };

/* ── 1. the index, against the pages as they are published ── */
let IX = { items: [], pages: [] };
await tryIt("index", async () => {
  const [raw, code, decks, ...html] = await Promise.all(["/data/search.json", "/search.js", "/data/decks.json", "/", "/stock-analysis", "/learn", "/contact"].map(get));
  ok("the index and its script are published", raw && code, [raw.length, code.length]); if (!raw) return;
  IX = JSON.parse(raw); const items = IX.items.map(([k, p, name, id, words = ""]) => ({ k: IX.kinds[k], p, name, id, words })), of = (k) => items.filter((x) => x.k === k), kb = Buffer.byteLength(raw + code) / 1024;
  console.log(`   index: ${items.length} entries (${KINDS.map((k) => of(k).length + " " + k).join(", ")}), ${(Buffer.byteLength(raw) / 1024).toFixed(1)} KB, with its script ${kb.toFixed(1)} KB`);
  ok("under 25 KB, script included", kb < 25, kb);
  ok("five kinds, no other", IX.kinds.join() === KINDS.join() && items.every((x) => x.k), IX.kinds);
  const co = JSON.parse(decks).companies.map((c) => c.n + " " + c.t).sort();
  ok("the companies are those of the deck, name and ticker", co.length > 0 && of("Company").map((x) => x.name + " " + x.words).sort().join() === co.join(), of("Company").length + " against " + co.length);
  /* the pages without their notes: an id quoted in a comment is not a place */
  const page = html.map((h) => h.replace(/<!--[\s\S]*?-->/g, "")), ids = page.map((h) => new Set([...h.matchAll(/\bid="([^"]+)"/g)].map((m) => m[1])));
  const panel = (tab) => page[2].split(/(?=<div class="lrn-tab-panel" id=")/).find((x) => x.startsWith(`<div class="lrn-tab-panel" id="lrn-${tab}"`)) || "";
  const dead = items.filter(({ k, p, id }) => { const m = /^open-lrn-([\w-]+?)(?:--([\w-]+))?$/.exec(id);
    return k === "Company" ? !co.some((c) => c.endsWith(" " + decodeURIComponent(id.replace(/^file=/, "")))) || p !== 1 : k === "Indicator" ? p !== 0 || !/^ind-\w+$/.test(id) : k === "Market" ? p !== 0 || !/^row-(indices|sectors|portfolio)-[a-z0-9-]+$/.test(id) : m ? p !== 2 || !panel(m[1]) || (m[2] && !panel(m[1]).includes(`id="lrn-row-${m[2]}"`)) : id !== "" && !ids[p].has(id); });
  ok("every target is in its page (the boxes of the figures: below, in the browser)", !dead.length, dead);
  const menu = [...page[0].split('id="nav-panel"')[1].split("</nav>")[0].matchAll(/<li><a href="(\/[\w-]*)#([^"]+)">([^<]+)</g)].map((m) => [m[1], m[2], m[3].replace(/&amp;/g, "&")]);
  const lost = menu.filter(([p, id, t]) => !of("Section").some((x) => IX.pages[x.p][0] === p && x.id === id && x.name === t));
  ok("every section of the menu can be found", menu.length === 24 && !lost.length, [menu.length, lost]);
  ok("no two entries that read the same", new Set(IX.items.map(([k, p, name, , w, where]) => [k, name, k ? where || p : w].join("|"))).size === items.length, items.map((x) => x.name).filter((x, i, a) => a.indexOf(x) !== i));
  const said = items.flatMap((x) => [x.name, ...x.words.split(";")]);
  ok("no word of advice, no figure of the day", !said.some((t) => /\b(buy|sell|avoid|hold|recommend\w*|cheap|(under|over)valued)\b/i.test(t) || /\d[\d.,]*\s?(%|bps?\b)|[$€£¥]\s?\d/.test(t)), said.filter((t) => /\b(buy|sell|avoid|hold)\b|\d\s?%/i.test(t)));
  ok("the page names neither file before the field is touched", !/search\.json|<script[^>]*search\.js/.test(html[0]));
});

/* ── 2 and 3. in the browser ── */
const C = await openChrome();
async function tab(w, h, theme, path, { motion = "reduce", block = [] } = {}) {
  const { browserContextId } = await C.send("Target.createBrowserContext"), { targetId } = await C.send("Target.createTarget", { url: "about:blank", browserContextId }), { sessionId: S } = await C.send("Target.attachToTarget", { targetId, flatten: true });
  const s = (m, p) => C.send(m, p, S), errs = [], asked = [], touch = w < 1000;
  C.on((m) => { if (m.sessionId !== S) return;
    if (m.method === "Runtime.exceptionThrown") errs.push((m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).slice(0, 200));
    if (m.method === "Log.entryAdded" && /Content Security Policy/.test(m.params.entry.text)) errs.push(m.params.entry.text.slice(0, 200));
    if (m.method === "Network.requestWillBeSent") asked.push(m.params.request.url + " " + (m.params.request.postData || "")); });
  for (const d of ["Page", "Runtime", "Network", "Log"]) await s(d + ".enable");
  if (block.length) await s("Network.setBlockedURLs", { urls: block });
  await s("Emulation.setFocusEmulationEnabled", { enabled: true }); await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch }); await s("Emulation.setTouchEmulationEnabled", { enabled: touch });
  await s("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: motion }] });
  await s("Page.addScriptToEvaluateOnNewDocument", { source: `try{localStorage.sainhe_onboarded='1';localStorage.sainhe_theme='${theme}'}catch(e){}` });
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)],vis=e=>{if(!e)return false;const b=e.getBoundingClientRect();return b.width>0&&b.height>0&&getComputedStyle(e).visibility!=="hidden"&&!e.closest("[inert]")};${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
  const until = async (e, ms = 9000) => { for (const t = Date.now(); Date.now() - t < ms; await sleep(80)) if (await js(`return !!(${e})`).catch(() => false)) return true; return false; };
  const tap = async (sel) => { const p = await js(`const e=q(${JSON.stringify(sel)});if(!vis(e))return null;e.scrollIntoView({block:"nearest",behavior:"instant"});await new Promise(r=>setTimeout(r,80));const b=e.getBoundingClientRect(),x=b.x+Math.min(b.width/2,120),y=b.y+b.height/2,t=document.elementFromPoint(x,y);return{x,y,hit:!!t&&(e===t||e.contains(t))}`);
    if (!p) throw new Error("absent or hidden: " + sel); if (!p.hit) throw new Error("covered: " + sel);
    if (touch) { await s("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: p.x, y: p.y }] }); await s("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] }); }
    else for (const type of ["mousePressed", "mouseReleased"]) await s("Input.dispatchMouseEvent", { type, x: p.x, y: p.y, button: "left", clickCount: 1 }); await sleep(120); };
  const key = async (k, mod = 0) => { for (const type of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type, key: k, code: k, modifiers: mod, windowsVirtualKeyCode: { Escape: 27, Tab: 9, Enter: 13, ArrowDown: 40, ArrowUp: 38, ArrowLeft: 37 }[k], text: k === "Enter" && type === "keyDown" ? "\r" : undefined }); await sleep(60); };
  const type = async (t) => { await js(`const e=q("#np-q");e.focus();e.select()`); for (const c of t) await s("Input.insertText", { text: c }); await sleep(120); };
  const seen = () => js(`return{opts:a("#np-rs [role=option]").filter(vis).map(e=>({t:e.querySelector(".np-n").textContent,k:e.querySelector("small").textContent,h:e.getBoundingClientRect().height,on:e.getAttribute("aria-selected")})),ex:q("#np-q").getAttribute("aria-expanded"),act:q("#np-q").getAttribute("aria-activedescendant"),say:q("#np-say").textContent,open:document.documentElement.classList.contains("nav-open"),val:q("#np-q").value}`);
  const go = async (p) => { await s("Page.navigate", { url: URL0 + p }); await until(`document.readyState==="complete"&&q("#hdr")`); await until(`getComputedStyle(q("#intro-ov")||document.head).display==="none"`, 5000); await sleep(500); };
  const menu = async () => { await tap("#mb"); if (!(await until(`vis(q("#np-x"))&&q("#nav-panel").getBoundingClientRect().right<=document.documentElement.clientWidth+1`, 2500))) throw new Error("the menu did not open"); if (!(await js(`return !!q("#np-q")`))) throw new Error("no field in the menu"); };
  /* the place stays where it is for half a second: everything has arrived */
  // 1.2 s without moving: on a busy machine the page rests half a second on its way (24 Dec 2026, it then arrives at the same place each time)
  const still = (sel) => until(`await (async()=>{const e=q(${JSON.stringify(sel)});if(!e)return false;const y=e.getBoundingClientRect().top,z=scrollY;await new Promise(r=>setTimeout(r,1200));return e.isConnected&&Math.abs(e.getBoundingClientRect().top-y)<2&&Math.abs(scrollY-z)<2&&q("#main").style.opacity!=="0"})()`);
  const inView = (sel) => js(`const e=q(${JSON.stringify(sel)});if(!e)return "absent";const b=e.getBoundingClientRect();return b.width>0&&b.top>=0&&b.top<innerHeight*.75&&b.left>=-2&&b.left<innerWidth-20||[b.left,b.top,b.width].map(Math.round).join()`);
  await go(path);
  return { s, js, until, tap, key, type, seen, go, menu, still, inView, errs, asked, close: () => C.send("Target.disposeBrowserContext", { browserContextId }) };
}

async function reader([name, w, h, theme, motion]) {
  const t = await tab(w, h, theme, "/", { motion }), T = `${name} ${w} ${theme}: `, { js, key, type, seen, tap, menu, until, still, inView } = t;
  const find = async (words, starts) => { await menu(); await type(words); if (!(await until(`q("#np-rs [role=option]")`, 5000))) throw new Error("no result for " + words); const i = (await seen()).opts.findIndex((o) => (o.t + "|" + o.k).startsWith(starts)); if (i < 0) throw new Error(`${words}: no « ${starts} »: ` + JSON.stringify((await seen()).opts.map((o) => o.t + "|" + o.k))); return `#np-rs [role=option]:nth-child(${i + 1})`; };
  await tryIt(T + "the field", async () => {
    ok(T + "closed, the field is out of reach", await js(`return !!q("#np-q")&&!vis(q("#np-q"))&&q("#nav-panel").inert`));
    await menu(); ok(T + "nothing of the index is asked before the field is touched", !t.asked.some((u) => /search/.test(u)), t.asked.filter((u) => /search/.test(u)));
    ok(T + "opening the menu still gives the focus to its cross", (await js(`return document.activeElement.id`)) === "np-x");
    await tap("#np-q");
    const f = await js(`const e=q("#np-q"),c=getComputedStyle(e),b=e.getBoundingClientRect(),p=q("#nav-panel");return{lab:e.labels[0].textContent.trim(),vis:vis(e.labels[0]),fs:parseFloat(c.fontSize),h:b.height,ring:c.outlineStyle!=="none"&&parseFloat(c.outlineWidth)>=2,first:!!(e.compareDocumentPosition(q(".np-prof"))&4),role:e.getAttribute("role"),pop:q("#"+e.getAttribute("aria-controls"))?.getAttribute("role"),spell:e.spellcheck,ac:e.autocomplete,name:e.name+(e.form?"form":""),on:document.activeElement===e,wide:p.scrollWidth-p.clientWidth,over:document.documentElement.scrollWidth-innerWidth}`);
    ok(T + "its label, 16 px, 44 px, a ring, above everything", f.lab === LABEL && f.vis && f.fs >= 16 && f.h >= 44 && f.ring && f.first && f.on && f.wide <= 0 && f.over <= 0, f);
    ok(T + "a combobox with its listbox, no spelling service, no memory", f.role === "combobox" && f.pop === "listbox" && !f.spell && f.ac === "off" && !f.name, f);
    ok(T + "the index comes with the first touch", await until("performance.getEntriesByName(location.origin+'/data/search.json').length"));
  });
  await tryIt(T + "typing", async () => {
    const kept = () => js(`return JSON.stringify([{...localStorage},{...sessionStorage},document.cookie,location.href,history.length,(await indexedDB.databases()).length,await caches.keys()])`), was = await kept(), from = t.asked.length;
    await type("wac"); await until(`q("#np-rs [role=option]")`); const r = await seen();
    ok(T + "« wac » shows WACC first, a term, whole on the screen", /WACC/.test(r.opts[0]?.t) && /^Term/.test(r.opts[0]?.k) && await js(`const p=q("#nav-panel").getBoundingClientRect();return a("#np-rs [role=option]").every(e=>{const b=e.getBoundingClientRect();return b.left>=p.left&&b.right<=p.right&&e.scrollWidth<=e.clientWidth})`), r);
    ok(T + "open list, first result active, its number said", r.ex === "true" && r.act && await js(`return q("#np-q").getAttribute("aria-activedescendant")===q("#np-rs [aria-selected=true]").id`) && r.say === `${r.opts.length} results` && r.opts.filter((o) => o.on === "true").length === 1 && await js(`return q("#np-say").getAttribute("role")==="status"`), r);
    ok(T + "each result is a target of 44 px", r.opts.every((o) => o.h >= 44), r.opts);
    const want = { nestle: "Nestlé|Company", "NESTLÉ": "Nestlé|Company", rms: "Hermès|Company", 2222: "Saudi Aramco|Company", her: "Hermès|Company", vix: "VIX|Indicator", rot: "Rotation|Section", "sp500": "S&P 500|Market", cac: "CAC 40|Market", nikkei: "Nikkei 225|Market", smi: "SMI|Market", dax: "DAX|Market", ftse: "FTSE 100|Market", pe: "S&P 500 P/E|Indicator", "p/e": "S&P 500 P/E|Indicator", a: "Alphabet (Google)|Company", "discount rate": "Weighted average cost of capital (WACC)|Term", "cost capital": "Weighted average cost of capital (WACC)|Term", KO: "Coca-Cola|Company", tsmc: "Taiwan Semi (TSMC)|Company", "eur/usd": "EUR/USD|Indicator" };
    for (const [k, v] of Object.entries(want)) { await type(k); const o = (await seen()).opts, [a, b] = v.split("|"); ok(T + `« ${k} » shows ${a} first`, o[0]?.t.startsWith(a) && o[0].k.startsWith(b), o.map((x) => x.t + "|" + x.k)); }
    await type("vix"); ok(T + "« vix » also shows the explained word", (await seen()).opts.some((o) => o.t.startsWith("VIX") && /^Term/.test(o.k)));
    for (const k of ["a", "e", "cap", "ra", "ta", "eta"]) { await type(k); const o = (await seen()).opts, fold = (x) => x.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(), start = o.map((x) => +new RegExp("(^|[^a-z0-9])" + k).test(fold(x.t + " " + x.k)));
      ok(T + `« ${k} »: 8 at most, the start of a word before the middle of one, each with its kind`, o.length > 0 && o.length <= 8 && start.join("") === [...start].sort().reverse().join("") && o.every((x) => KINDS.some((z) => x.k.startsWith(z))), o.map((x) => x.t)); }
    await type("a"); const cut = await js(`return[q("#np-rs").dataset.more,q("#np-say").textContent,getComputedStyle(q("#np-rs"),"::after").content]`); ok(T + "a list cut at 8 says how many more", /^\d+ more: /.test(cut[0]) && cut[1] === `8 of ${parseInt(cut[0]) + 8} results` && cut[2].includes("more"), cut);
    await type("nestle"); ok(T + "a whole list says nothing more", await js(`return q("#np-rs").dataset.more===""`));
    for (const k of ["zzqxv", "建", "★"]) { await type(k); const z = await seen(); ok(T + `« ${k} »: one sentence, no other suggestion`, z.say === NONE && !z.opts.length && z.ex === "false" && !z.act && await js(`return vis(q("#np-say"))`), z); }
    await type(" "); const e = await seen(); ok(T + "a space alone is not a question", !e.opts.length && !e.say, e);
    await type("nestle"); await sleep(300);
    ok(T + "typing sends nothing and keeps nothing", (await kept()) === was && !t.asked.slice(from).some((u) => /nestl|zzqx|wac|2222|%E5|\?/i.test(u)), [t.asked.slice(from), was, await kept()]);
  });
  await tryIt(T + "keyboard", async () => {
    await type("ro"); let r = await seen(); const k = r.opts.length, at = async () => (await seen()).opts.findIndex((o) => o.on === "true"), pos = [await at()];
    for (const x of ["ArrowDown", "ArrowDown", "ArrowUp", "ArrowUp", "ArrowUp"]) { await key(x); pos.push(await at()); }
    ok(T + "the arrows move in the list, round its ends", k > 2 && pos.join() === [0, 1, 2, 1, 0, k - 1].join(), [k, pos]);
    ok(T + "and leave the focus in the field, the page and the menu in place", await js(`return document.activeElement.id==="np-q"&&location.pathname==="/"`));
    await key("Escape"); r = await seen(); ok(T + "Escape empties the field first", r.open && r.val === "" && !r.opts.length && r.ex === "false" && !r.say, r);
    await key("Escape"); ok(T + "then closes the menu", await js(`return !document.documentElement.classList.contains("nav-open")&&document.activeElement.id==="mb"&&q("#nav-panel").inert&&!q("#main").inert`));
    await menu(); await type("wac"); const f = []; for (let i = 0; i < 40; i++) { await key("Tab"); f.push(await js(`const e=document.activeElement;return e===document.body||!!e.closest("#nav-panel")`)); }
    ok(T + "Tab stays in the menu, and closes the list on its way", f.every(Boolean) && await js(`return document.activeElement.id==="np-q"||!vis(q("#np-rs"))`));
    await tap("#np-x"); await menu(); ok(T + "opened again, the field is empty", (await seen()).val === ""); await tap("#np-x");
  });
  await tryIt(T + "a company", async () => {                       // with Enter, from another page, then on the page already open
    await menu(); await type("nestle"); await until(`q("#np-rs [role=option]")`); await key("Enter");
    ok(T + "Enter: Nestlé's file is open", await until(`location.pathname==="/stock-analysis"&&location.hash==="#file=NESN.SW"&&/Nestlé/.test(q("#sa-head")?.textContent)`) && await still("#sa-sec-file") && await js(`return !document.documentElement.classList.contains("nav-open")`), await js("return location.href"));
    ok(T + "and in view", (await inView("#sa-sec-file")) === true, await inView("#sa-sec-file"));
    ok(T + "the keyboard goes on from the file, not from the menu", await until(`document.activeElement.id==="sa-sec-file"`, 7000) && await (async () => { await key("Tab"); return js(`return q("#sa-sec-file").contains(document.activeElement)&&document.activeElement.id!=="sa-sec-file"`); })(), await js("return document.activeElement.id||document.activeElement.outerHTML.slice(0,120)"));
    const chips = await js(`return a("#sa-pick [data-pick]").map(b=>b.dataset.pick)`), gone = IX.items.filter((x) => !x[0] && !chips.includes(decodeURIComponent(x[3].slice(5)))).map((x) => x[2]); ok(T + "every company of the index has its file", chips.length > 0 && !gone.length, gone);
    const y = await js("return Math.round(scrollY)"); await tap(await find("rms", "Hermès"));
    ok(T + "on the same page: Hermès replaces it", await until(`location.hash==="#file=RMS.PA"&&/Hermès/.test(q("#sa-head").textContent)`) && await still("#sa-sec-file") && (await inView("#sa-sec-file")) === true, [await js("return location.href"), await inView("#sa-sec-file")]);
    await js("history.back()"); ok(T + "back: Nestlé again, at the same height", await until(`location.hash==="#file=NESN.SW"&&/Nestlé/.test(q("#sa-head").textContent)`) && await still("#sa-sec-file") && Math.abs((await js("return scrollY")) - y) < 150, [y, await js("return scrollY+location.hash")]);
    await tap(await find("wacc", "Weighted")); ok(T + "from there to a word of Learn", await until(`location.pathname==="/learn"&&vis(q("#lrn-row-sa-wacc-m"))`) && await still("#lrn-row-sa-wacc-m") && (await inView("#lrn-row-sa-wacc-m")) === true, [await js("return location.href"), await inView("#lrn-row-sa-wacc-m")]);
    await js("history.back()"); ok(T + "back: the company's page returns", await until(`location.pathname==="/stock-analysis"&&/Nestlé/.test(q("#sa-head")?.textContent)`), await js("return location.href"));
    await js("history.back()"); ok(T + "back again: the Dashboard", await until(`location.pathname==="/"&&q("#box-macro")`), await js("return location.href"));
  });
  await tryIt(T + "a comparison", async () => { await t.go("/stock-analysis#compare=KO,MSFT"); await until(`a("#sa-fcmp thead .sa-tk").length===2`); await tap(await find("rms", "Hermès"));
    ok(T + "from a comparison: it closes, Hermès is in view", await until(`location.hash==="#file=RMS.PA"&&/Hermès/.test(q("#sa-head").textContent)&&!vis(q("#sa-fcmp-card"))`) && await still("#sa-sec-file") && (await inView("#sa-sec-file")) === true, [await js("return location.href"), await inView("#sa-sec-file")]);
    await js("history.back()"); ok(T + "back: the comparison returns", await until(`location.hash==="#compare=KO,MSFT"&&vis(q("#sa-fcmp-card"))&&a("#sa-fcmp thead .sa-tk").length===2`), await js("return location.href"));
    await t.go("/stock-analysis"); const was = await js(`return q("#sa-pick .on").dataset.pick`), h = await js("return location.hash"); await tap(await find("rms", "Hermès")); await until(`/Hermès/.test(q("#sa-head").textContent)`); await js("history.back()");
    ok(T + "back to a page opened without a company: the first file returns", await until(`location.hash===${JSON.stringify(h)}&&q("#sa-pick .on").dataset.pick===${JSON.stringify(was)}`), await js(`return location.href+" "+q("#sa-pick .on").dataset.pick`)); });
  await tryIt(T + "a word", async () => {
    await t.go("/learn"); await tap(await find("rvol", "RVOL")); ok(T + "Learn, same page: the topic opens at the word", await until(`vis(q("#lrn-row-rvol"))`) && await still("#lrn-row-rvol") && (await inView("#lrn-row-rvol")) === true && (await js("return location.hash")) === "#open-lrn-indices--rvol", [await inView("#lrn-row-rvol"), await js("return location.hash")]);
    await js("history.back()"); ok(T + "back: the topic is closed, the page as it was", await until(`!location.hash&&!vis(q("#lrn-row-rvol"))`) && await still("#hdr") && (await js("return scrollY")) < 40, await js("return location.href+' '+scrollY"));
    await tap(await find("mindm", "Mindmap")); ok(T + "a section of this page", await until(`location.hash==="#learn-mindmap"`) && await still("#learn-mindmap") && (await inView("#learn-mindmap")) === true, await inView("#learn-mindmap"));
    await js("history.back()"); await sleep(300); ok(T + "back: the top of the page", await still("#hdr") && (await js("return location.hash+Math.round(scrollY/40)")) === "0", await js("return location.href+' '+scrollY"));
  });
  await tryIt(T + "a figure", async () => {                        // the boxes are drawn by the page, two rows of them slide sideways on a phone
    await tap(await find("vix", "VIX|Indicator")); ok(T + "from Learn, « vix » arrives on its box", await until(`location.pathname==="/"&&location.hash==="#ind-vix"&&q("#ind-vix")`) && await still("#ind-vix") && (await inView("#ind-vix")) === true, [await js("return location.href"), await inView("#ind-vix")]);
    await tap(await find("bund", "German 10-year")); ok(T + "same page, « bund » arrives on its line", await until(`location.hash==="#ind-bund_10y"`) && await still("#ind-bund_10y") && (await inView("#ind-bund_10y")) === true, await inView("#ind-bund_10y"));
    await js("history.back()"); ok(T + "back: the box before", await until(`location.hash==="#ind-vix"`) && await still("#ind-vix") && (await inView("#ind-vix")) === true, await inView("#ind-vix"));
    await find("bund", "German 10-year"); await js(`q("#np-rs li").click();await new Promise(r=>setTimeout(r,120));history.back()`); const l = []; for (let i = 0; i < 12; i++) { await sleep(150); l.push(await js("return Math.round(scrollY)+(document.documentElement.dataset.navScroll||'')")); }
    ok(T + "back at once, before the scroll has settled: not pulled away again", (await js("return location.hash")) === "#ind-vix" && (await inView("#ind-vix")) === true, [await inView("#ind-vix"), l.join(" ")]);
    const rows = IX.items.filter((x) => IX.kinds[x[0]] === "Market").map((x) => [x[3], x[2]]), away = await js(`const F=s=>s.toLowerCase().replace(/[^a-z0-9]+/g,"");return ${JSON.stringify(rows)}.filter(([id,n])=>document.querySelectorAll('[id="'+id+'"]').length!==1||!F(document.getElementById(id).textContent).includes(F(n))).map(x=>x.join())`);
    ok(T + "every index, sector and company of the tables has its own row, and the row says its name", rows.length > 30 && !away.length, [rows.length, away]);
    for (const [k, v, id] of [["nikkei", "Nikkei", "row-indices-nikkei-225"], ["bitcoin", "Bitcoin", rows.find((r) => r[1].startsWith("Bitcoin"))[0]], ["energy", "Energy|Market", "row-sectors-energy"]]) { await tap(await find(k, v)); const at = "#" + id;
      ok(T + `« ${k} » arrives on its row, pointed at`, await until(`location.hash===${JSON.stringify(at)}&&vis(q(${JSON.stringify(at)}))`) && await until(`q(${JSON.stringify(at)}).classList.contains("lrn-flash")`, 2500) && await still(at) && (await inView(at)) === true, [await js("return location.href"), await inView(at)]); }
    const boxes = IX.items.filter((x) => IX.kinds[x[0]] === "Indicator").map((x) => [x[3], [x[2], ...x[4].split(";")]]), fold = `const F=s=>s.toLowerCase().replace(/[^a-z0-9]+/g,"")`;
    const off = await js(`${fold},T=e=>{const c=e.cloneNode(true);c.querySelectorAll(".ci").forEach(x=>x.remove());return c.textContent};return ${JSON.stringify(boxes)}.filter(([id,w])=>{const e=document.getElementById(id);return !vis(e)||!w.some(x=>F((e.closest(".region-card")?T(e.closest(".region-card").querySelector(".rc-header")):"")+T(e)).includes(F(x)))}).map(x=>x[0])`);
    ok(T + "every figure of the index has its box, and the box says its name", boxes.length > 25 && !off.length, [boxes.length, off]);
  });
  await tryIt(T + "five searches", async () => {                  // every page shown is one step, a search too
    await t.go("/"); const way = [["nestle", "Nestlé", "/stock-analysis"], ["rvol", "RVOL", "/learn"], ["legal", "Legal", "/contact"], ["vix", "VIX|Indicator", "/"], ["mindm", "Mindmap", "/learn"]], seenAt = [];
    for (const [k, v, p] of way) { await tap(await find(k, v)); await until(`location.pathname===${JSON.stringify(p)}&&q("#main").style.opacity==="1"`); await sleep(300); }
    for (let i = 0; i < 5; i++) { const from = await js("return location.pathname"); await js("history.back()"); await until(`location.pathname!==${JSON.stringify(from)}&&q("#main").style.opacity==="1"`, 5000); await sleep(300); seenAt.push(await js(`return location.pathname+(q({"/":"#box-macro","/stock-analysis":"#sa-head","/learn":"#learn-mindmap","/contact":"#ct-about"}[location.pathname])?"":" (another page shown)")`)); }
    ok(T + "five searches from page to page, five steps back", seenAt.join() === "/,/contact,/learn,/stock-analysis,/", seenAt); });
  await tryIt(T + "Contact", async () => { await t.go("/contact"); await tap(await find("privacy", "Privacy & cookies")); ok(T + "« privacy » opens its text", await until(`vis(q("#lrn-legal-privacy"))`) && await still("#lrn-legal-privacy") && (await inView("#lrn-legal-privacy")) === true, await inView("#lrn-legal-privacy")); });
  ok(T + "0 script errors, nothing refused", !t.errs.length, t.errs); await t.close();
}

async function without() {
  for (const [what, block] of [["its script", ["*/search.js"]], ["its list", ["*/data/search.json"]]]) await tryIt("without " + what, async () => {
    const t = await tab(390, 844, "light", "/", { block }), kids = `return a("#nav-panel .np-prof *,#nav-panel .np-grid *").length`; const was = await t.js(kids); await t.menu(); await t.tap("#np-q"); await t.until(`q("#np-say").textContent`); await t.type("nes"); const r = await t.seen();
    ok(`without ${what}: one sentence says so`, /^[^.]+\.$/.test(r.say) && /menu/.test(r.say) && !r.opts.length && r.ex === "false" && await t.js(`return vis(q("#np-say"))`), r);
    ok(`without ${what}: the menu under it is untouched`, (await t.js(kids)) === was && await t.js(`return a("#nav-panel .np-grid a").filter(vis).length===28`));
    await t.tap('#nav-panel a[href="/#nav-rotation"]'); ok(`without ${what}: its links still lead`, await t.until(`location.hash==="#nav-rotation"&&!document.documentElement.classList.contains("nav-open")`)); 
    await t.s("Network.setBlockedURLs", { urls: [] }); await t.menu(); await t.tap("#np-q"); await t.type("nes"); ok(`without ${what}: asked again at the next touch`, await t.until(`/Nestlé/.test(q("#np-rs").textContent)`) && (await t.seen()).say !== r.say, await t.seen());
    ok(`without ${what}: no script error`, !t.errs.length, t.errs); await t.close(); });
  await tryIt("other pages", async () => { const t = await tab(390, 844, "dark", "/404"); await t.menu(); await t.type("nestle"); await t.until(`q("#np-rs [role=option]")`); await t.key("Enter"); ok("from the « page not found » page, the company opens too", await t.until(`location.pathname==="/stock-analysis"&&/Nestlé/.test(q("#sa-head")?.textContent)`), await t.js("return location.href")); await t.close(); });
  await tryIt("shared link", async () => { const t = await tab(390, 844, "light", "/#ind-vix"); ok("a link to a box, opened directly, arrives on it", await t.still("#ind-vix") && (await t.inView("#ind-vix")) === true, await t.inView("#ind-vix")); await t.close(); });
  await tryIt("shared link to a row", async () => { const id = IX.items.find((x) => IX.kinds[x[0]] === "Market" && x[2].startsWith("Bitcoin"))[3], t = await tab(390, 844, "dark", "/#" + id); ok("a link to a row behind « Show more », opened directly, shows it", await t.until(`vis(q("#${id}"))`) && await t.still("#" + id) && (await t.inView("#" + id)) === true, await t.inView("#" + id)); await t.close(); });
}
const SCREENS = [["small phone", 360, 740, "light", "reduce"], ["phone", 390, 844, "dark", "no-preference"], ["tablet", 820, 1180, "light", "no-preference"], ["computer", 1440, 900, "dark", "reduce"]].filter((x) => !process.env.ONLY || x[0] === process.env.ONLY);
try { await Promise.all([...SCREENS.map(reader), ...(process.env.ONLY ? [] : [without()])]); }
finally { await C.close(); }
console.log(bad ? `i7: ${bad} to fix of ${n}` : `i7: all good (${n})`); process.exit(bad ? 1 : 0);

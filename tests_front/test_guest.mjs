/* The lists of an invited guest over the real pages (guest/layer.js), in a real browser, with the real account code and a local database:
 * a visitor sees nothing of it; a guest changes, finds the same again on another device, is told what SAINHE changed, goes back in one click.
 *   node tests_front/test_guest.mjs [output folder]        No network. Node 22.13+ and Chrome. Build with GITHUB_REF_NAME=night. */
import { existsSync, readFileSync, writeFileSync } from "node:fs"; import { join } from "node:path";
import { openChrome } from "./content_contract.mjs"; import { site } from "./local_accounts.mjs"; import { NOTICE } from "../edge/accounts.js";

const OUT = process.argv[2] || "output", SIZES = { desktop: [1280, 900, false], phone: [390, 844, true] }; let fails = 0; const ok = (c, n, w = "") => { fails += !c; console.log(c ? "✓" : "✗", n, c ? "" : "→ " + JSON.stringify(w)?.slice(0, 600)); };
if (!existsSync(join(OUT, "guest/data.js"))) { console.log("✗ no guest/data.js: build with GITHUB_REF_NAME=night"); process.exit(1); }
const raw = readFileSync(join(OUT, "guest/data.js"), "utf8"), D = JSON.parse(raw.slice(raw.indexOf("{"), raw.lastIndexOf(";"))), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const LINES = Object.keys(D.picks), IND = Object.keys(D.indices), GONE = LINES.find((t) => t === "BTC-USD") || LINES[0], KEPT = LINES.filter((t) => t !== GONE), FUND = D.funds[0], UP = JSON.parse(readFileSync(join(OUT, "data/portfolio.json"), "utf8")).data.tickers.filter((x) => x.above_dma200 === 1 && x.ticker !== GONE).length, OWN = D.owners.length - D.owners.includes(GONE.split(".")[0]);
const row = { name: "<img src=x onerror=window.bad=1> Novo Nordisk", close: 273.95, chg_pct: 0.0018, ret_1m: 0.0039, ret_3m: 0.0163, ret_1y: -0.216, above_dma200: 0, rvol: 0.72, mfi: 55.6, obv_dir: -1, sparkline: "[270.1,271.2,273.95]", native_devise: "DKK", price_date: "2026-12-23", previous_price_date: "2026-12-22", change_days: "22 → 23 Dec", signal: "DOWNTREND" };

async function run(size) {
  const [w, h, touch] = SIZES[size], S = await site(OUT), C = await openChrome(), errs = [], say = (c, n, x) => ok(c, `${size}: ${n}`, x), db = S.env.ACCOUNTS_DB.raw;
  const kept = () => { const r = db.prepare("SELECT body FROM settings").get(); return r ? JSON.parse(r.body) : null; }, put = (o) => db.prepare("UPDATE settings SET body = ?").run(JSON.stringify({ ...kept(), ...o })), queue = () => db.prepare("SELECT ticker FROM follows ORDER BY ticker").all().map((r) => r.ticker);
  const post = (p, b) => fetch(S.url + p, { method: "POST", headers: { origin: S.url, "x-sainhe": "1", "content-type": "application/json" }, body: JSON.stringify(b) });
  try {
    const { targetId } = await C.send("Target.createTarget", { url: "about:blank" }), { sessionId: X } = await C.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => C.send(m, p, X);
    C.on((m) => { if (m.sessionId === X && m.method === "Runtime.exceptionThrown") errs.push(m.params.exceptionDetails.exception?.description?.slice(0, 200)); if (m.sessionId === X && m.method === "Log.entryAdded" && m.params.entry.source === "security") errs.push(m.params.entry.text); });
    await s("Runtime.enable"); await s("Page.enable"); await s("Log.enable"); await s("Emulation.setFocusEmulationEnabled", { enabled: true }); await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch });
    await s("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" });
    const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const $=q=>document.querySelector(q),$$=q=>[...document.querySelectorAll(q)],T=q=>$(q)?.innerText||"",B=(q,t)=>$$(q).find(b=>b.textContent.trim()===t||b.textContent.startsWith(t));${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(e.slice(0, 160) + " → " + (r.exceptionDetails.exception?.description || r.exceptionDetails.text)); return r.result.value; };
    const until = async (e, n = 100) => { for (let i = 0; i < n; i++) { if (await js(`return !!(${e})`).catch(() => false)) return true; await sleep(100); } return false; };
    const quiet = async () => { for (let last = -1, i = 0; i < 60; i++) { const n = S.asked.length; if (n === last) break; last = n; await sleep(450); } };       // nothing asked any more: the page has finished, reloads included
    const open = async (p = "/", mark = "#ptb tr") => { await s("Page.navigate", { url: "about:blank" }); await s("Page.navigate", { url: S.url + p }); await until(`document.readyState==="complete"&&$("${mark}")`); await quiet(); };
    const press = async (q, t) => { S.asked.length = 0; await js(`const b=B(${JSON.stringify(q)},${JSON.stringify(t)});if(!b)throw new Error("no such button");b.click()`); }, saved = async () => { await until("!$('.sg-dlg')"); await quiet(); await until(`document.readyState==="complete"&&$("#sg")`); };
    const type = async (t) => { await js(`const i=$(".sg-add input");i.focus();i.value=""`); await s("Input.insertText", { text: t }); for (const k of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type: k, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, text: "\r" }); };
    const tick = (t) => js(`const l=$$(".sg-list label").find(l=>l.querySelector("small").textContent.split(" · ")[0]===${JSON.stringify(t)});l.querySelector("input").click()`), tab = (n) => js(`$$(".sg-tabs button")[${n}].click()`);
    const table = `(()=>{const e=$(".pt-toggle-row");if(e&&/more/i.test(e.textContent))e.click();return $$("#ptb tr[id^='row-']").length})()`;
    const shot = async (n) => { if (process.env.SHOT) writeFileSync(`${process.env.SHOT}/guest_${size}_${n}.png`, Buffer.from((await s("Page.captureScreenshot", { format: "png" })).data, "base64")); };

    // a visitor
    S.who = ""; await open(); const chips = `$$(".sm-sig,.sm-sig .sg").map(e=>{const s=getComputedStyle(e);return [e.offsetWidth,e.offsetHeight,s.display,s.padding,s.backgroundColor].join()}).join("|")`, seen = await js(`return {sg:!!$("#sg,.sg-ed,#sg-cur"),n:${table},chips:${chips}}`);
    say(!seen.sg && !S.asked.some((a) => /\/guest\/|\/api\//.test(a)), "without an account: nothing of it on the page, none of its files asked", S.asked.filter((a) => /guest|api/.test(a)));

    // a new guest
    S.who = "alice"; await post("/api/me", { accept: NOTICE }); await open("/profile", "#pf-state"); await open();
    say(/SAINHE’s selection\s+Nothing changed yet/.test(await js(`return T("#sg")`)) && (await js(`return ${table}`)) === seen.n, "a new guest starts from SAINHE's own page", await js(`return T("#sg")`));
    say(seen.chips && (await js(`return ${chips}`)) === seen.chips, "Rotation: the D, M and O of each sector are drawn as for a visitor (30 Dec 2026: the class « sg » of the strip also dressed their arrows)", await js(`return ${chips}.slice(0,200)`));
    say(kept()?.seen?.picks.length === LINES.length && kept().picks === null, "what SAINHE's lists were on that day is remembered, no list of their own");
    say(await js(`return B("#sg button","Reset stock picks").disabled&&B("#sg button","Reset the rest").disabled`), "nothing to reset: both buttons rest");

    // changing the three lists at once
    await press("#sg button", "Edit my lists"); await type("novo-b.co"); say(/added: its figures arrive with tonight/.test(await js(`return T(".sg-say")`)), "a company SAINHE does not have: it says when the figures come", await js(`return T(".sg-say")`));
    await type("<b>x"); say(/Write a ticker as Yahoo/.test(await js(`return T(".sg-say")`)), "a wrong ticker: the reason is written"); await js(`$(".sg-add input").value=""`);
    await tick(GONE); await tab(1); await type(FUND.ticker); say(/ added\.$/.test(await js(`return T(".sg-say")`)), "a fund already on SAINHE is there at once", await js(`return T(".sg-say")`)); await tick("^GDAXI"); await tab(2);
    say(await js(`return $$(".sg-list input:disabled").length===2`), "the dollar and the euro cannot be taken out"); await type("xxx"); say(/publishes no rate for XXX/.test(await js(`return T(".sg-say")`)), "a currency the ECB does not publish is refused, with the reason");
    await tick("CHF"); await type("GBP"); await type("SEK"); await type("JPY"); await type("NOK"); say(/6 currencies at most/.test(await js(`return T(".sg-say")`)), "a seventh currency is refused", await js(`return T(".sg-say")`)); await js(`$(".sg-add input").value=""`); await tick("JPY"); await tick("SEK");
    say(await js(`return $(".sg-dlg").scrollWidth<=${w}&&$$(".sg-dlg button,.sg-dlg label").filter(e=>e.checkVisibility()).every(e=>e.getBoundingClientRect().height>=43.5)`), "the panel fits, every control is 44 px high"); await shot("panel");
    await press(".sg-foot button", "Show my page"); await saved();
    const k = kept(); say(k.picks.includes("NOVO-B.CO") && !k.picks.includes(GONE) && k.picks.length === LINES.length && k.indices.includes(FUND.ticker) && !k.indices.includes("^GDAXI") && k.currencies.join() === "USD,EUR,HKD,GBP", "the account keeps the three lists", { p: k.picks, i: k.indices, c: k.currencies });
    say(queue().join() === "NOVO-B.CO", "only what the night must fetch enters its queue, not the fund", queue());
    const st = await js(`return {n:${table},sg:T("#sg"),first:T("#ptb tr"),all:T("#ptb"),idx:T("#idx-tb"),hub:T("#shub"),tags:$$(".sg-tag").length}`);
    say(st.n === seen.n && /NOVO-B\.CO/.test(st.first) && /Waiting for tonight/i.test(st.first) && /With tonight’s fetch: NOVO-B\.CO/.test(st.sg), "their company comes first and says it waits for the night", st.first);
    say(!new RegExp(GONE.replace(/[.^]/g, "\\$&")).test(st.all) && !/\^GDAXI/.test(st.idx) && st.idx.includes(FUND.ticker) && st.tags === 2, "what was taken out is gone, « Your version » marks both sections", st.idx.slice(0, 200)); say(/VIX:.*DXY:/s.test(st.hub), "VIX and DXY stay under the table");
    const td = await js(`const v=(i,c)=>T('#today a[href="#nav-'+i+'"] '+c);return {rows:${table},up:v("portfolio",".td-v"),own:v("ownership",".td-v"),gap:$("#sg").getBoundingClientRect().top-$("#today").getBoundingClientRect().bottom,before:!!($("#sg").compareDocumentPosition($("#dk"))&4)}`);
    say(td.up === `${UP} of ${td.rows}` && td.own === `${OWN} companies` && td.gap >= 0 && td.before, "the first screen counts their companies; the strip comes after it, before My desk", { ...td, UP, OWN });
    say(/2 changes to the stock picks · 2 changes to the indices · 2 changes to the currencies/.test(st.sg), "the strip counts what is theirs", st.sg);

    // the night has passed
    db.prepare("UPDATE tickers SET state='ready', updated_at='2026-12-24', result=? WHERE ticker='NOVO-B.CO'").run(JSON.stringify({ lines: [], row })); await open();
    const n1 = await js(`return {first:T("#ptb tr"),bad:!!window.bad,img:!!$("#ptb img[src='x'],#sg img")}`); say(/Novo Nordisk/.test(n1.first) && /DOWNTREND/i.test(n1.first + (await js(`return $("#ptb tr").innerHTML`))) && !/waiting/i.test(n1.first), "the next day its figures and its trend are there", n1.first); say(!n1.bad && !n1.img, "a name from Yahoo is written as text");
    if (size === "desktop") { const same = await js(`SAINHE_CUR="USD";return [...$("#ptb tr").querySelectorAll("[data-amt]")].map(e=>e.dataset.nat+" "+e.textContent)`); say(same.includes("DKK USD " + (row.close / D.fx.DKK.rate).toFixed(2)), "a price in Danish krone is converted at the ECB's rate", same); }

    // the menu, its currencies
    await js(`$("#mb").click()`); await sleep(600); const m = await js(`const b=$$("#dd-cur button").map(x=>x.textContent);B("#dd-cur button","GBP").click();return {b,cur:SAINHE_CUR,ch:$$("#sg-cur").length,over:$("#nav-panel").scrollWidth>$("#nav-panel").clientWidth}`);
    say(m.b.join() === "USD,EUR,HKD,GBP" && m.cur === "GBP" && m.ch === 1 && !m.over, "the menu offers their currencies, and the pound works", m); await shot("menu"); await js(`$("#sg-cur").click()`); say(await until(`$(".sg-dlg")&&/Currencies/.test(T(".sg-tabs button[aria-pressed=true]"))`), "« Change my currencies » opens that list"); await js(`B(".sg-foot button","Cancel").click()`); await js(`_sainheSetCurrency("USD")`);

    // my desk
    const star = await js(`const free=()=>$$("#dk .dk-card:not(.pinned) .dk-pin").find(b=>b.checkVisibility());for(const t of $$("#dk-tabs button"))if(!free()&&t.checkVisibility())t.click();const p=free(),id=p.closest(".dk-card").dataset.id;p.click();return id`); await sleep(1100); const dk = kept().desk; say(Array.isArray(dk) && dk.includes(star), "a star reaches the account", { star, dk });
    await open(); say(await js(`return [...new Set($$("#dk .dk-card.pinned").map(c=>c.dataset.id))].includes(${JSON.stringify(star)})`), "it is still there at the next visit");
    say(await js(`return $$("#dk-decks .dk-grid, #dk-decks .dk-row").every(g=>{const p=[...g.querySelectorAll(".dk-card")].map(c=>c.classList.contains("pinned"));return p.lastIndexOf(true)<(p.indexOf(false)<0?99:p.indexOf(false))})`), "the favourites come first in each deck");

    // Stock Analysis, reached as a reader does, without loading the page again
    await js(`_sainheOpen(1)`); await until(`$("#sa-tbl tbody tr[data-t]")&&$("#sg")`); await quiet(); const sa = await js(`return {t:$$("#sa-tbl tbody tr[data-t]").map(r=>r.dataset.t),sg:T("#sg"),ed:$$("#sg").length}`);
    say(!sa.t.includes(GONE) && sa.t.length > 10 && sa.ed === 1 && /Not on this page: .*Novo Nordisk/.test(sa.sg), "Stock Analysis follows the picks and says who is missing", sa);
    await js(`$("#sa-sec-lab").scrollIntoView()`); await until(`$$("#sa-rows .sa-row").length`, 200); await quiet(); const lab = await js(`return {rows:$$("#sa-rows .sa-row").length,txt:T("#sa-lab-card"),cur:$$("#sa-lens button").map(b=>b.textContent.trim())}`);
    say(lab.rows > 10 && !new RegExp(D.picks[GONE]).test(await js(`return T("#sa-rows")`)), "the Lab holds their companies", lab.rows); say(lab.cur.some((x) => /GBP/.test(x)), "the Lab offers the pound", lab.cur);
    const flat = await js(`const b=B("#sa-lens button","GBP");b&&b.click();await new Promise(r=>setTimeout(r,800));return T("#sa-lab-card")`); say(!/NaN|undefined/.test(flat), "and computes with it", (/.{30}(NaN|undefined).{30}/.exec(flat) || [])[0]);
    if (size === "desktop") { await js(`_sainheOpen(0)`); await until(`$("#ptb tr")&&$("#sg")&&$(".sg-ed")`); say(await js(`return $$("#sg").length===1&&$$(".sg-ed").length===2&&/NOVO-B/.test(T("#ptb tr"))`), "back on the Dashboard: the same version, once"); }

    // SAINHE changes its list
    const was = { picks: KEPT.filter((t) => t !== "NVDA").concat(GONE, "OLDCO"), indices: IND }; put({ seen: was, picks: kept().picks.filter((t) => t !== "NVDA").concat("OLDCO") }); await open();
    const nw = await js(`return T("#sg")`); say(/SAINHE changed its stock picks: \+ NVIDIA, − OLDCO\. Your list has not moved\./.test(nw), "the guest is told what SAINHE changed, their list has not moved", nw); say(/No longer in SAINHE’s selection/i.test(await js(`${table};return T("#ptb")`)), "a company SAINHE took out stays theirs, and says so"); say(queue().includes("OLDCO"), "and the night fetches it for them", queue()); await shot("notice");
    await press("#sg button", "Take these changes"); await saved(); say(kept().picks.includes("NVDA") && !kept().picks.includes("OLDCO") && kept().picks.includes("NOVO-B.CO") && !/SAINHE changed/.test(await js(`return T("#sg")`)), "« Take these changes »: they are taken, their own additions stay", kept().picks);
    put({ seen: was }); await open(); const before = kept().picks.join(); await press("#sg button", "Keep my list"); await saved(); say(kept().picks.join() === before && kept().seen.picks.length === LINES.length && !/SAINHE changed/.test(await js(`return T("#sg")`)), "« Keep my list »: nothing moves, and it is not said again");

    // removed on the profile page
    await post("/api/me/tickers", { ticker: "PEP" }); put({ picks: kept().picks.concat("PEP") }); await open(); await fetch(S.url + "/api/me/tickers/PEP", { method: "DELETE", headers: { origin: S.url, "x-sainhe": "1" } }); await open(); say(!kept().picks.includes("PEP") && !/PEP/.test(await js(`return T("#ptb")`)), "a ticker removed on the profile page leaves the list too", kept().picks.slice(-4));

    // too many
    db.exec("UPDATE adds SET n = 1");
    await press("#sg button", "Edit my lists"); for (const t of ["AAA", "BBB", "CCC", "DDD", "EEE"]) await type(t); await press(".sg-foot button", "Show my page"); say(await until(`/additions a day at most/.test(T(".sg-say"))`) && !kept().picks.includes("AAA"), "a sixth addition in a day: the reason is written, the panel stays open, nothing is lost", await js(`return T(".sg-say")`));
    say(await js(`return !$$(".sg-list label").find(l=>/^EEE/.test(l.querySelector("small").textContent)).querySelector("input").checked`), "the one refused is unticked"); await press(".sg-foot button", "Show my page"); await saved(); say(kept().picks.includes("DDD") && !kept().picks.includes("EEE"), "the others are saved", kept().picks.slice(-6));

    // the other device, then the two ways back
    await js(`localStorage.removeItem("sainhe_guest_space")`); await open(); say(/Your version/.test(await js(`return T("#sg")`)) && /NOVO-B/.test(await js(`return T("#ptb")`)), "on another device: the same version");
    await press("#sg button", "Reset stock picks"); say(await until(`B("#sg button","Erase the 5 you added too?")`) && kept().picks, "the first press warns that five additions go too", await js(`return T("#sg")`)); await press("#sg button", "Erase the 5"); await saved();
    say(kept().picks === null && kept().indices && kept().currencies && !queue().length && (await js(`return ${table}`)) === seen.n && !/NOVO-B/.test(await js(`return T("#ptb")`)), "stock picks: SAINHE's again, the rest has not moved, the queue is empty", { k: kept(), q: queue() });
    await press("#sg button", "Reset the rest"); await saved(); const all = kept(); say(!all.indices && !all.currencies && !all.desk && /SAINHE’s selection/.test(await js(`return T("#sg")`)) && (await js(`return SAINHE_CURRENCIES.join()`)) === "USD,EUR,CHF,HKD", "the rest: SAINHE's again", all);

    // signed out
    put({ picks: KEPT }); await open(); S.who = ""; await open(); say(!(await js(`return !!$("#sg")||!!localStorage.sainhe_guest||!!localStorage.sainhe_guest_space`)) && (await js(`return ${table}`)) === seen.n, "signed out: SAINHE's own page, nothing left in the browser");
    say(!errs.length, "no script error, nothing refused by the policy", errs);
  } finally { S.close(); await C.close?.(); }
}
await Promise.all(Object.keys(SIZES).filter((n) => !process.env.ONLY || n === process.env.ONLY).map(run));
console.log(`guest: ${fails ? fails + " to fix" : "all good"}`); process.exit(fails ? 1 : 0);

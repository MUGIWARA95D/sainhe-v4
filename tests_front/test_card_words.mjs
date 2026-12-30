/* A figure that is missing or has no meaning says why, and every abbreviation of « Side by side » is explained in plain
 * words (task mots-cartes, 22 Dec 2026).   node tests_front/test_card_words.mjs [url]
 * The figures themselves do not move: the card is compared with /data/stock/valuation_map.json. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, "");
let fails = 0; const ok = (c, m, d = "") => { if (!c) fails++; console.log(`${c ? "✓" : "✗"} ${m}${c || !d ? "" : " — " + d}`); };
const map = await (await fetch(URL0 + "/data/stock/valuation_map.json")).json(), deck = await (await fetch(URL0 + "/data/decks.json")).json();
const nm = map.rows.filter((r) => r.sgr_status === "n/m"), by = Object.fromEntries(deck.companies.map((c) => [c.t, c]));
ok(nm.length > 0, `${nm.length} companies have a growth figure without meaning today`);
ok(nm.every((r) => by[r.ticker].sg === null && (by[r.ticker].sgw || "").length > 20), "each of them says why, in the data of the cards", nm.filter((r) => !by[r.ticker].sgw).map((r) => r.ticker).join());
ok(new Set(nm.map((r) => r.sgr_nm_reason)).size === new Set(nm.map((r) => by[r.ticker].sgw)).size, "one sentence for each reason of the valuation map, never one for all");
const unit = map.rows.filter((r) => by[r.ticker]?.c !== r.currency).map((r) => r.ticker);
ok(map.rows.length > 0 && !unit.length, `each card has the currency of the valuation map (${map.rows.length} companies)`, unit.join());
ok(map.rows.filter((r) => r.sgr_status === "ok").every((r) => by[r.ticker].sg === r.sgr && !by[r.ticker].sgw), "the other figures did not move");

const bare = map.rows.filter((r) => r.sgr_status === "N/D" || typeof r.implied_growth !== "number"), pf = await (await fetch(URL0 + "/data/facts/watchlist.json")).json(), none = pf.rows.filter((r) => r.close.value === null);
const why = (r) => [typeof r.implied_growth !== "number" && by[r.ticker].igw, r.sgr_status === "N/D" && by[r.ticker].sgw].filter((x) => x !== false);
ok(bare.every((r) => why(r).every(Boolean) && why(r)[0].length > 20), `${bare.length} cards with an N/D growth: each has its reason`, bare.filter((r) => !why(r).every(Boolean)).map((r) => r.ticker).join());
ok(map.rows.filter((r) => !bare.includes(r)).every((r) => !by[r.ticker].igw), "no reason where no figure is missing");

const few = map.rows.filter((r) => !/^\d+\/\d+$/.test(r.roic_years_above_wacc || ""));
ok(few.every((r) => by[r.ticker].row), `${few.length} card(s) without a count of years: each has its reason`, few.map((r) => r.ticker).join());

const flat = map.rows.filter((r) => typeof r.epv_vs_price_pct !== "number");
ok(flat.every((r) => by[r.ticker].epw), `${flat.length} card(s) without a value without growth: each has its reason`, flat.map((r) => r.ticker).join());

const Ch = await openChrome();
for (const [name, w, h] of [["desktop", 1440, 900], ["phone", 390, 844], ["small phone", 360, 780]]) {
  console.log(`── ${name}`);
  const { targetId } = await Ch.send("Target.createTarget", { url: "about:blank" }), { sessionId } = await Ch.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => Ch.send(m, p, sessionId);
  await s("Page.enable"); await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: w < 600 });
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const z=ms=>new Promise(r=>setTimeout(r,ms)),q=x=>document.querySelector(x),until=async f=>{for(let i=0;i<100;i++){try{const v=f();if(v)return v}catch(e){}await z(100)}return null};${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
  const go = async (u) => { await s("Page.navigate", { url: "about:blank" }); await s("Page.navigate", { url: URL0 + u }); await new Promise((r) => setTimeout(r, 1500)); };
  await s("Page.addScriptToEvaluateOnNewDocument", { source: `try{localStorage.sainhe_onboarded="1";localStorage.sainhe_desk=${JSON.stringify(JSON.stringify([...nm.slice(0, 3), ...bare].map((r) => "c:" + r.ticker)))}}catch(e){}` });
  await go("/");
  for (const r of nm.slice(0, 3)) {
    const c = await js(`const c=await until(()=>q('.dk-card[data-id="c:${r.ticker}"]'));if(!c)return null;const f=c.querySelector(".dk-f"),ft=f.querySelector(".dk-foot").getBoundingClientRect(),last=[...f.children].filter(x=>!x.matches(".dk-foot,.dk-pin")).at(-1).getBoundingClientRect();return{front:f.innerText,back:c.querySelector(".dk-b").textContent,room:ft.top-last.bottom,wide:f.scrollWidth-f.clientWidth}`);
    ok(c && /not meaningful/.test(c.front) && c.front.includes(by[r.ticker].sgw), `${r.ticker}: the card says why the figure has no meaning`, c && c.front.slice(0, 200));
    ok(c && c.room >= 0 && c.wide <= 0, `${r.ticker}: its words fit on the card`, JSON.stringify(c && [c.room, c.wide]));
  }
  for (const r of bare) {
    const c = await js(`const c=await until(()=>q('.dk-card[data-id="c:${r.ticker}"] .dk-f'));return c&&[c.innerText,c.scrollHeight-c.clientHeight]`);
    ok(c && why(r).every((x) => c[0].includes("N/D: " + x)) && c[1] <= 1, `${r.ticker}: the card says why the figure is missing, and its words fit`, JSON.stringify(c));
  }
  for (const r of few) {
    const c = await js(`const c=await until(()=>q('.dk-card[data-id="c:${r.ticker}"] .dk-f'));return c&&[c.innerText,c.scrollHeight-c.clientHeight]`);
    ok(c && c[0].includes("cost of capital: N/D, " + by[r.ticker].row) && c[1] <= 1, `${r.ticker}: the card says why the years are not counted, and its words fit`, JSON.stringify(c));
  }
  for (const r of flat) {
    const c = await js(`const c=await until(()=>q('.dk-card[data-id="c:${r.ticker}"] .dk-b'));return c&&[c.textContent,c.scrollHeight-c.clientHeight]`);
    ok(c && c[0].includes("N/D: " + by[r.ticker].epw) && c[1] <= 1, `${r.ticker}: the back of its card says why, and its words fit`, JSON.stringify(c));
  }
  for (const r of none) {
    const c = await js(`const c=await until(()=>[...document.querySelectorAll("#pt-table tbody tr")].find(x=>x.innerText.includes("${r.ticker}")));return c&&c.innerText`);
    ok(c && /No daily close yet/.test(c), `${r.ticker}: its line of the watchlist says why it has no price`, c);
  }
  await go("/stock-analysis");
  await js(`await until(()=>q("#sa-tbl tr[data-t]"));await z(1500)`);
  for (const [font, css] of [["", ""], [", in a font one tenth wider (Mac, phones)", ".dk-card{letter-spacing:.05em}"]]) {      // Segoe UI alone was tried until 24 Dec 2026: with Inter, nine cards were cut
    await js(`const s=document.head.appendChild(document.createElement("style"));s.textContent=${JSON.stringify(css)};await z(200)`);
    // each company's card, opened from its line of the table
    const seen = await js(`const L=[];for(const t of [...document.querySelectorAll("#sa-tbl tr[data-t]")].map(r=>r.dataset.t)){q('#sa-tbl tr[data-t="'+t+'"]').click();const c=await until(()=>q('#sa-card [data-id="c:'+t+'"]')),f=c&&c.querySelector(".dk-f"),d=c&&c.querySelector(".dk-b dl");L.push(c?[t,f.scrollHeight-f.clientHeight,d.scrollHeight-d.clientHeight,f.scrollWidth-f.clientWidth]:[t,999,999,999])}q("#sa-dr-close").click();await z(300);return L`);
    const bad = (i) => seen.filter((x) => x[i] > 1).map((x) => x[0] + " " + x[i] + " px").join(", ");
    ok(seen.length === map.rows.length && !bad(1) && !bad(3), `no company card is cut (${seen.length})` + font, bad(1) + " | " + bad(3));
    ok(!bad(2), "the back of every card shows its last line without scrolling" + font, bad(2));
  }
  await js(`await until(()=>q("#sa-tbl .sa-cmp"));for(const c of [...document.querySelectorAll("#sa-tbl .sa-cmp")].slice(0,2)){c.click();await z(200)}return !!await until(()=>q(".sa-cmp-tbl"))`);
  const seen = await js(`const t=q(".sa-cmp-tbl"),r=t.closest(".sa-tbl-wrap").getBoundingClientRect(),c=t.querySelector("tbody tr").lastElementChild.getBoundingClientRect();return Math.round(Math.min(r.right,innerWidth)-c.left)`);
  ok(seen >= 80, `the second company is on screen beside the first (${seen} px of it)`);
  const mute = () => js(`return [...document.querySelectorAll(".sa-cmp-tbl tbody th")].filter(x=>(x.querySelector(".sa-why")?.textContent||"").length<20).map(x=>x.innerText)`), two = await mute();
  ok(!two.length, "every line is explained between two companies that are not rivals", two.join(" | "));
  await go("/stock-analysis#compare=KO,PEP");                                                    // the full table is for a company and its direct rival (27 Dec 2026)
  const rows = await js(`await until(()=>document.querySelectorAll(".sa-cmp-tbl tbody th").length>12);return [...document.querySelectorAll(".sa-cmp-tbl tbody th")].map(x=>x.innerText)`);
  ok(rows && rows.length >= 12, "« Side by side » opens with its lines");
  for (const [k, re] of [["WACC", /cost of capital/i], ["ROIC", /return on (the )?(invested )?capital|earned on the capital/i], ["EPV", /if (its )?profits? never gr[eo]w/i], ["Sustainable growth", /accounts can finance|reinvest/i]]) {
    const l = (rows || []).filter((x) => x.includes(k)); ok(l.length && l.some((x) => re.test(x)), `« ${k} » is explained in words on its line`, l.join(" | ").slice(0, 160));
  }
  const left = await mute(); ok(!left.length, "every line of « Side by side » is explained", left.join(" | "));
  await go("/stock-analysis#compare=" + nm[0].ticker);
  const nmc = await js(`await until(()=>q(".sa-cmp-tbl .sa-nm"));return [...document.querySelectorAll(".sa-cmp-tbl .sa-nm")].filter(x=>x.checkVisibility()).map(x=>x.parentElement.innerText)`);
  ok(nmc.length >= 2 && nmc.every((x) => x.length > 25), "« n/m » says why beside it, without a tap", nmc.join(" | "));
  await Ch.send("Target.closeTarget", { targetId });
}
await Ch.close(); console.log(`card words: ${fails ? fails + " to fix" : "all good"}`); process.exit(fails ? 1 : 0);

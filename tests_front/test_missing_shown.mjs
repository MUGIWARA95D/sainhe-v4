/* A figure left empty says why where it is read, and a card reached with the keyboard is seen whole (23 Dec 2026).
 *   node tests_front/test_missing_shown.mjs [url] */
import { openChrome } from "./content_contract.mjs";
const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, "");
let fails = 0; const ok = (c, m, d = "") => { if (!c) fails++; console.log(`${c ? "✓" : "✗"} ${m}${c || !d ? "" : " — " + d}`); };
const Ch = await openChrome();
const tab = async (w, h) => {
  const { targetId } = await Ch.send("Target.createTarget", { url: "about:blank" }), { sessionId } = await Ch.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => Ch.send(m, p, sessionId);
  await s("Page.enable"); await s("Emulation.setFocusEmulationEnabled", { enabled: true }); await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: w < 600 });
  await s("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" });
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const z=ms=>new Promise(r=>setTimeout(r,ms)),q=x=>document.querySelector(x),until=async f=>{for(let i=0;i<100;i++){try{const v=f();if(v)return v}catch(e){}await z(100)}return null};${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description); return r.result.value; };
  return { s, js, go: async (u) => { await s("Page.navigate", { url: "about:blank" }); await s("Page.navigate", { url: URL0 + u }); await new Promise((r) => setTimeout(r, 1500)); } };
};
await Promise.all([...["KAP.IL", "CTVA", "AAPL", "GEV"].map(async (t) => {
  const p = await tab(1440, 900), rep = await (await fetch(`${URL0}/data/stock/${t}_report.json`)).json(); await p.go(`/stock-analysis#file=${t}`);
  const r = await p.js(`const d=await until(()=>q("#sa-missing"));if(!d)return null;d.open=true;return{n:d.querySelectorAll("li").length,sum:d.querySelector("summary").textContent,txt:d.textContent}`);
  const want = [...new Set(Object.entries(rep.missing_reasons).filter(([k, v]) => /^bloc_[AEH]/.test(k) && !/^Not applicable/.test(v)).map(([, v]) => v))];
  ok((r && r.n > 0 && want.every((v) => r.txt.includes(v))) || (!r && !want.length), `${t}: every reason of the report is on the company file (${want.length})`, JSON.stringify(r).slice(0, 300));
  ok(!r || !/undefined|null|\b(?:bloc_|_)/.test(r.txt) && !/Not applicable/.test(r.txt), `${t}: in plain words`);
  // where it is read: the tiles, their drawer, the sentence at the top, the line under the slider, the coverage table (23 Dec 2026)
  const w = await p.js(`await until(()=>q("#sa-table tbody tr, .sa-tbl tr[data-t]"));const bare=[];
    await until(()=>q("#sa-facts .sa-tile"));document.querySelectorAll("#sa-head .sa-tile,#sa-facts .sa-tile").forEach(x=>{if(/N\\/D/.test(x.querySelector(".sa-tile-v").textContent)&&!/N\\/D: |not meaningful/.test(x.querySelector(".sa-tile-s")?.textContent||""))bare.push("tile "+x.querySelector(".sa-tile-l").textContent)});
    const lede=q(".sa-lede").textContent;if(/N\\/D(?!( for this company)?:)/.test(lede))bare.push("sentence: "+lede.slice(0,160));
    const pins=q("#sim-pins-nd")?.textContent||"";if(/n\\/m or N\\/D this year(?!: \\w)/.test(pins))bare.push("slider: "+pins);
    for(const k of ["price","implied","sgr","debt"]){const b=q('[data-srckey="'+k+'"]');if(!b)continue;b.click();await z(350);const d=q("#sa-dr-body"),v=d.querySelector(".sa-dr-v")?.textContent||"";if((/N\\/D/.test(v)||(k==="price"&&/N\\/D/.test(q("#sa-head .sa-tiles").textContent)&&${JSON.stringify(t)}==="CTVA"))&&!/Why N\\/D: \\w/.test(d.textContent))bare.push("drawer "+k);q("#sa-dr-close").click();await z(150)}
    document.querySelectorAll('tr[data-t="${t}"] td').forEach((c,i)=>c.querySelectorAll(".sa-nd").forEach(n=>{if(!n.closest("[data-tt]"))bare.push("table column "+i)}));
    /* a finger on an empty cell opens the audit trail: the reason must be there, nothing hovers on a phone */
    for(const n of document.querySelectorAll('tr[data-t="${t}"] .sa-nd[data-tt]')){const w=n.dataset.tt;n.click();await until(()=>/What the price implies/.test(q("#sa-dr-body").textContent));if(!q("#sa-dr-body").textContent.includes(w))bare.push("audit trail, without: "+w.slice(0,60));q("#sa-dr-close").click();await z(150)}return bare`);
  ok(!w.length, `${t}: every N/D gives its reason where it is read`, JSON.stringify(w).slice(0, 600));
}), (async () => {
  const p = await tab(390, 844); await p.go("/learn");
  const names = await p.js(`await until(()=>q(".tp-card button"));return [...document.querySelectorAll(".tp-deck")].map(d=>d.querySelectorAll(".tp-card").length)`), cut = [];
  await p.js(`q(".tp-card button").focus();return 1`);
  for (let i = 0; i < names.reduce((a, b) => a + b, 0); i++) {
    if (i) for (const type of ["keyDown", "keyUp"]) await p.s("Input.dispatchKeyEvent", { type, key: "Tab", code: "Tab", windowsVirtualKeyCode: 9 });
    const r = await p.js(`await z(450);const c=document.activeElement.closest(".tp-card");if(!c)return null;const b=c.getBoundingClientRect(),d=c.parentElement.getBoundingClientRect();return{t:c.querySelector("h3").textContent,l:Math.round(b.left-d.left),r:Math.round(d.right-b.right)}`);
    if (r && (r.l < 4 || r.r < 4)) cut.push(r);
  }
  ok(!cut.length, "Learn at 390 px: each card reached with Tab is whole, ring included", JSON.stringify(cut).slice(0, 400));
})(), (async () => {
  const p = await tab(390, 844); await p.go("/");
  const r = await p.js(`await until(()=>q("#sm-grid .sm-cell"));q('.ptab[data-tf=chg_pct]').click();await z(600);return [...document.querySelectorAll("#sm-grid .sm-cell:not(.null) .sm-c-recto")].map(c=>c.innerText.replace(/\\s+/g," "))`);
  ok(r.length > 5 && r.every((t) => /\d{1,2}( \w{3})? → \d{1,2} \w{3}/.test(t) || /N\/D|—/.test(t)), "Rotation on a phone: each day change names its two days", JSON.stringify(r).slice(0, 300));
})(), (async () => {
  // the source gives nothing tomorrow: each region tile left empty says N/D and why, never a bare dash
  const p = await tab(1440, 900), gone = ["pe_eu", "pe_jp", "pe_cn", "hy_oas_us", "hy_oas_eu", "eur_usd", "bund_10y"];
  Ch.on(async (m) => { if (m.method !== "Fetch.requestPaused") return; const js = await (await fetch(m.params.request.url)).text(), cut = js.replace(new RegExp(`"(${gone.join("|")})": ?-?[\\d.]+`, "g"), '"$1": null');
    await Ch.send("Fetch.fulfillRequest", { requestId: m.params.requestId, responseCode: 200, responseHeaders: [{ name: "content-type", value: "text/javascript" }], body: Buffer.from(cut).toString("base64") }, m.sessionId); });
  await p.s("Fetch.enable", { patterns: [{ urlPattern: "*/js/index.*" }] });
  await p.go("/"); const r = await p.js(`await until(()=>document.querySelectorAll(".region-card").length>4);await z(500);return [...document.querySelectorAll(".rc-row")].map(x=>{const v=x.querySelector(".rc-val"),i=x.querySelector(".rc-label .ci,.rc-label button,.rc-label [data-tip]");return{t:x.closest(".region-card").querySelector(".rc-header").textContent.slice(0,8)+" "+x.querySelector(".rc-label").textContent.slice(0,12),v:v.textContent,why:/Empty: \\w+/.test(x.outerHTML)}})`);
  const empty = r.filter((x) => /^(N\/D|—)$/.test(x.v)); ok(empty.length >= 7 + 5 && empty.every((x) => x.v === "N/D" && x.why), `region tiles: the ${empty.length} empty ones say N/D and why`, JSON.stringify(empty.filter((x) => x.v !== "N/D" || !x.why)).slice(0, 500));
})()]);
console.log(fails ? `missing figures: ${fails} to fix` : "missing figures and cards: all good"); process.exit(fails ? 1 : 0);

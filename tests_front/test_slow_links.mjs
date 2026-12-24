/* A shared link stays on what it names while a slow device finishes the page (23 Dec 2026: « #file= » and « #lab= » were put in
 * view once, 50 ms after the start; what loaded later above them pushed them off the screen).
 *   node tests_front/test_slow_links.mjs [url]     slows the processor six times and delays every data file by 1.5 s */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let fails = 0; const ok = (c, m, d = "") => { if (!c) fails++; console.log(`${c ? "✓" : "✗"} ${m}${c || !d ? "" : " — " + d}`); };
const Ch = await openChrome();
try {
  for (const [name, w, h, hash, sel] of [["desktop", 1440, 900, "#file=KO", "#sa-sec-file"], ["phone", 390, 844, "#file=KO", "#sa-sec-file"], ["desktop", 1440, 900, "#lab=USD|KO~50,NVDA~50|", "#sa-sec-lab"]]) {                                     // one tab after the other: a hidden tab draws nothing, and would fail for no reason
    const { targetId } = await Ch.send("Target.createTarget", { url: "about:blank" }), { sessionId } = await Ch.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => Ch.send(m, p, sessionId);
    Ch.on(async (m) => { if (m.sessionId === sessionId && m.method === "Fetch.requestPaused") { await sleep(1500); s("Fetch.continueRequest", { requestId: m.params.requestId }).catch(() => {}); } });
    const js = async (e) => (await s("Runtime.evaluate", { expression: `(async()=>{${e}})()`, awaitPromise: true, returnByValue: true })).result.value;
    await s("Page.enable"); await s("Page.bringToFront"); await s("Fetch.enable", { patterns: [{ urlPattern: "*/data/*" }] }); await s("Emulation.setCPUThrottlingRate", { rate: 6 });
    await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: w < 600 });
    await s("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" });
    await s("Page.navigate", { url: `${URL0}/stock-analysis${hash}` });
    for (let i = 0; i < 200 && !(await js(`return document.readyState==="complete"&&!!document.querySelector("#sa-pick [data-pick]")`).catch(() => false)); i++) await sleep(150);
    await sleep(7000);
    const top = await js(`return Math.round(document.querySelector("${sel}").getBoundingClientRect().top)`);
    ok(top > -60 && top < h * .6, `${name}, slow device: ${hash.slice(0, 9)} is on screen once the page is complete`, `its top is at ${top} px of a ${h} px screen`);
    await s("Input.dispatchMouseEvent", { type: "mouseWheel", x: w / 2, y: h / 2, deltaX: 0, deltaY: 900 }); await sleep(1500);
    const moved = await js(`return Math.round(document.querySelector("${sel}").getBoundingClientRect().top)`);
    ok(moved < top - 200, `${name}: the reader moves away freely`, `${top} → ${moved}`);
    await Ch.send("Target.closeTarget", { targetId });
  }
} finally { await Ch.close(); }
console.log(`slow links: ${fails ? fails + " to fix" : "all good"}`); process.exit(fails ? 1 : 0);

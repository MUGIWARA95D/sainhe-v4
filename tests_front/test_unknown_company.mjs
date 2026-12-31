/* A link that names a company SAINHE has no file for must say so, and never show another company's figures under that name (audit of 27 Dec 2026:
 * #file=ZZZZ and #file=AMD opened NVIDIA without a word). Same for #compare= and #route=, on arrival and in a tab already open.
 *   node tests_front/test_unknown_company.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let bad = 0;
const ok = (t, c, i = "") => { bad += !c; console.log(`${c ? "✓" : "✗"} ${t}${c ? "" : "  → " + JSON.stringify(i)}`); };

async function run(name, w, h, touch) {
  const Ch = await openChrome(), errs = [];
  try {
    const { targetId } = await Ch.send("Target.createTarget", { url: "about:blank" }), { sessionId: X } = await Ch.send("Target.attachToTarget", { targetId, flatten: true });
    Ch.on((m) => { if (m.sessionId === X && m.method === "Runtime.exceptionThrown") errs.push(m.params.exceptionDetails.exception?.description?.slice(0, 200) || m.params.exceptionDetails.text); });
    const s = (m, p) => Ch.send(m, p, X); await s("Runtime.enable"); await s("Page.enable");
    await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch });
    if (process.env.SLOW) await s("Emulation.setCPUThrottlingRate", { rate: +process.env.SLOW });
    await s("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" });
    const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)],vis=e=>!!e&&e.checkVisibility();${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
    const until = async (e, n = 120) => { for (let i = 0; i < n; i++) { if (await js(`return !!(${e})`).catch(() => false)) return true; await sleep(100); } return false; };
    const open = async (hash) => { await s("Page.navigate", { url: "about:blank" }); await s("Page.navigate", { url: `${URL0}/stock-analysis${hash}` }); await until(`q("#sa-pick [data-pick]")`); await sleep(1200); };
    const file = () => js(`return {head:q("#sa-head").innerText.trim(),on:a("#sa-pick .on[data-pick]").map(e=>e.dataset.pick),sim:vis(q("#sa-sim-card")),more:vis(q("#sa-more")),rival:vis(q("#sa-rival-go")),hash:location.hash,top:Math.round(q("#sa-head").getBoundingClientRect().top),wide:document.documentElement.scrollWidth-innerWidth}`);
    const none = (f, t) => f.head.includes(`no company file for ${t}`) && f.head.length < 200 && !f.on.length && !f.sim && !f.more && !f.rival && f.wide <= 0;
    const opened = (f, n, t) => f.head.includes(n) && f.on.join() === t && f.sim && f.more;
    console.log(`── ${name} ${w}×${h}`);

    for (const [hash, t] of [["#file=ZZZZ", "ZZZZ"], ["#file=AMD", "AMD"], ["#file=ZZZZ&view=x", "ZZZZ"], ["#file=constructor", "constructor"], ["#file=%E0%A4%A", "%E0%A4%A"]]) {
      await open(hash); await until(`(t=>t>-50&&t<innerHeight)(q("#sa-head").getBoundingClientRect().top)`, 80); await sleep(700); const f = await file();   // a slow device: what loads above moves the file, which comes back
      ok(`${hash}: said, no figure of another company, on screen, address kept`, none(f, t) && f.hash === hash && f.top > -50 && f.top < h, f);
    }
    await js(`q('#sa-pick [data-pick="KO"]').click()`); await until(`q("#sa-head").innerText.includes("Coca-Cola")`); let f = await file();
    ok("a company chosen after that opens its file, whole", opened(f, "Coca-Cola", "KO") && f.hash === "#file=KO", f);
    await js(`location.hash="#file=ZZZZ"`); await sleep(500); f = await file();
    ok("the same link followed in an open tab: the file of the last company goes", none(f, "ZZZZ"), f);
    await js(`history.back()`); await until(`q("#sa-head").innerText.includes("Coca-Cola")`); f = await file();
    ok("Back opens it again", opened(f, "Coca-Cola", "KO"), f);
    await open("#file=<img src=x onerror=window.pwned=1>"); ok("the name stays text", await js(`return !window.pwned&&!q("#sa-head img")`));
    await open("#file=ko"); await until(`q("#sa-head").innerText.includes("Coca-Cola")`); f = await file();
    ok("a covered company in small letters is found", opened(f, "Coca-Cola", "KO"), f);

    const cmp = () => js(`return {cols:a("#sa-fcmp thead .sa-tk").map(e=>e.textContent).join(),say:vis(q("#sa-fcmp-say"))?q("#sa-fcmp-say").innerText:"",open:vis(q("#sa-fcmp"))}`);
    await open("#file=ZZZZ"); for (const b of ["#sa-pick-cmp", '[data-pick="KO"]', '[data-pick="XOM"]']) { await js(`q(${JSON.stringify(b)}).click()`); await sleep(300); }
    ok("« Compare up to 4 » still works after an unknown link", await js(`return vis(q("#sa-fcmp"))&&a("#sa-fcmp thead .sa-tk").map(e=>e.textContent).join()==="KO,XOM"`));
    ok("then the sentence above the table goes", await js(`return !/ZZZZ/.test(q("#sa-sec-file").innerText)`), await js(`return q("#sa-head").innerText`));
    await open("#compare=ko,pep"); ok("small letters, the rival's too", (await cmp()).cols === "KO,PEP", await cmp());
    await open("#compare=KO,ZZZZ"); ok("one company left: the sentence speaks of no comparison, and the address keeps what was asked", await js(`const t=q("#sa-fcmp-say").innerText;return t.includes("ZZZZ")&&!/goes on/.test(t)&&/Coca-Cola/.test(t)&&location.hash==="#compare=KO,ZZZZ"`), await cmp());
    await js(`q('#sa-pick [data-pick="MSFT"]').click()`); await sleep(300); let g = await cmp(); ok("a company added to it: « shown alone » goes", g.cols === "KO,MSFT" && !g.say, g);
    await open("#compare=KO,ZZZZ,MSFT"); await js(`q('#sa-fcmp [data-uncmp="MSFT"]').click()`); await sleep(300); g = await cmp(); ok("a company taken out: « goes on without it » goes", !g.say, g);
    await open("#compare=KO,ZZZZ,MSFT"); let c = await cmp(); ok("#compare= with an unknown name: the others are compared, the missing one is named", c.cols === "KO,MSFT" && c.say.includes("ZZZZ"), c);
    await js(`location.hash="#compare=KO,XOM"`); await sleep(600); c = await cmp(); ok("the next comparison no longer says it", c.cols === "KO,XOM" && !c.say, c);
    await open("#compare=ZZZZ,YYYY"); f = await file(); c = await cmp(); ok("#compare= with no known name: said, nothing shown in its place", none(f, "ZZZZ, YYYY") && !c.open, { f, c });
    await open("#compare=KO,PEP"); c = await cmp(); ok("a company and its direct rival: nothing to say", c.cols === "KO,PEP" && !c.say, c);

    const route = () => js(`return {h:q("#rs h3").textContent,say:q("#rs .rt-miss")?.textContent||""}`);
    await open("#route=ZZZZ&stop=1"); await until(`q("#rs [data-id]")`); let r = await route(); ok("#route= with an unknown name: said, and whose route is shown", r.say.includes("ZZZZ") && r.h.includes("NVIDIA") && r.say.includes("NVIDIA"), r);
    await js(`const e=q("#rt select");e.value="KO";e.dispatchEvent(new Event("change",{bubbles:true}))`); r = await route(); ok("a company chosen: the sentence goes", !r.say && r.h.includes("Coca-Cola"), r);
    await open("#route=KO"); await until(`q("#rs [data-id]")`); r = await route(); ok("a known company: nothing to say", !r.say && r.h.includes("Coca-Cola"), r);
    ok("no script error", !errs.length, errs);
  } finally { Ch.close?.(); }
}
await run("desktop", 1440, 900, false);        // one Chrome at a time: the suite already runs three tests side by side
await run("phone", 390, 844, true);
console.log(`unknown company: ${bad ? bad + " to fix" : "all good"}`);
process.exit(bad ? 1 : 0);

/* Allocation Lab: a share can be typed, and the total stays at 100% (26 Dec 2026, owner: « je veux pouvoir ecrire le %age »).
 * A number set by hand is kept; the companies not set share the rest in the proportions of the starting mix.
 *   node tests_front/test_lab_percent.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, "");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let fails = 0;
const ok = (c, name, why = "") => { fails += !c; console.log(c ? "✓" : "✗", name, c ? "" : why); };

async function run(name, w, h, touch) {
  const Ch = await openChrome(), errs = [];
  try {
    const { targetId } = await Ch.send("Target.createTarget", { url: "about:blank" }), { sessionId: X } = await Ch.send("Target.attachToTarget", { targetId, flatten: true });
    Ch.on((m) => { if (m.sessionId === X && m.method === "Runtime.exceptionThrown") errs.push(m.params.exceptionDetails.exception?.description?.slice(0, 200) || m.params.exceptionDetails.text); });
    const s = (m, p) => Ch.send(m, p, X); await s("Runtime.enable"); await s("Page.enable");
    await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch });
    if (touch) await s("Emulation.setTouchEmulationEnabled", { enabled: true });
    await s("Emulation.setFocusEmulationEnabled", { enabled: true });
    await s("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" });
    const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)],box=t=>q('#sa-rows .sa-row[data-t="'+t+'"] .sa-pc');${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
    const until = async (e, n = 200) => { for (let i = 0; i < n; i++) { if (await js(`return !!(${e})`).catch(() => false)) return true; await sleep(100); } return false; };
    const open = async (hash) => { await s("Page.navigate", { url: "about:blank" }); await s("Page.navigate", { url: `${URL0}/stock-analysis${hash}` }); await until(`document.readyState==="complete"&&q("#sa-sec-lab")`);
      await js(`q("#sa-sec-lab").scrollIntoView()`); await until(`a("#sa-metrics .sa-m").length`); };
    /* real keys, as on a keyboard: focus the box, type, leave with Enter or Tab */
    const key = async (k, code) => { for (const type of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type, key: k, code: k, windowsVirtualKeyCode: code, ...(type === "keyDown" && k === "Enter" ? { text: "\r" } : {}) }); };
    const type = async (t, txt) => { await js(`box("${t}").focus()`); await sleep(40); await s("Input.dispatchKeyEvent", { type: "keyDown", key: "Backspace", code: "Backspace", windowsVirtualKeyCode: 8 }); await s("Input.dispatchKeyEvent", { type: "keyUp", key: "Backspace", code: "Backspace" });
      if (txt) await s("Input.insertText", { text: txt }); await key("Tab", 9); await sleep(120); };
    const slide = async (t, v) => { await js(`const i=q('#sa-rows .sa-row[data-t="${t}"] input[type=range]');i.value=${v};i.dispatchEvent(new Event("input",{bubbles:true}))`); await sleep(120); };
    const state = () => js(`const o={};a("#sa-rows .sa-row").forEach(r=>{o[r.dataset.t]=[r.querySelector(".sa-pc").value,+r.querySelector("input[type=range]").value,r.classList.contains("held")]});return {rows:o,head:q("#sa-alloc").innerText.replace(/\\s+/g," "),cls:q("#sa-alloc").className}`);
    const near = (a, b, d = 0.06) => Math.abs(a - b) <= d, sum = (S) => Object.values(S.rows).reduce((u, r) => u + r[1], 0);
    console.log(`── ${name} ${w}×${h}`);

    await open("");
    const first = await js(`return !!box("NVDA")`); ok(first, "each company has a box to type its share"); if (!first) return;
    let S = await state(); const keys = Object.keys(S.rows), n = keys.length;
    ok(near(+S.rows.NVDA[0], 100 / n), "the box shows the share of the starting mix", S.rows.NVDA[0]);

    await type("NVDA", "20"); S = await state();
    ok(S.rows.NVDA[0] === "20" && S.rows.NVDA[2], "20 typed: 20 kept", JSON.stringify(S.rows.NVDA));
    ok(near(S.rows.AAPL[1], 80 / (n - 1)), "the others share the remaining 80%, equally as in the starting mix", String(S.rows.AAPL[1]));
    ok(/100% allocated/.test(S.head), "the total is still 100%", S.head);
    await type("AAPL", "12,35"); S = await state();
    ok(S.rows.AAPL[0] === "12.35" && S.rows.NVDA[0] === "20", "a comma and two decimals are read, the first number does not move", JSON.stringify([S.rows.AAPL, S.rows.NVDA]));
    ok(near(S.rows.KO[1], 67.65 / (n - 2)) && /100% allocated/.test(S.head), "the rest is shared again", String(S.rows.KO[1]));
    await slide("MSFT", 10); S = await state();
    ok(S.rows.MSFT[2] && S.rows.MSFT[0] === "10" && S.rows.NVDA[0] === "20" && /100% allocated/.test(S.head), "a slider follows the same rule", JSON.stringify([S.rows.MSFT, S.head]));
    await type("KO", "abc"); S = await state();
    ok(!S.rows.KO[2] && +S.rows.KO[0] > 0, "letters are refused: the box goes back to its number", JSON.stringify(S.rows.KO));
    await type("KO", "0"); S = await state();
    ok(S.rows.KO[2] && +S.rows.KO[0] === 0 && /100% allocated/.test(S.head), "0 leaves a company out", JSON.stringify(S.rows.KO));
    await type("MSFT", ""); S = await state();
    ok(!S.rows.MSFT[2] && near(S.rows.MSFT[1], 67.65 / (n - 3)), "an emptied box goes back to the automatic share", JSON.stringify(S.rows.MSFT));

    const mine = await js(`return location.hash`); await sleep(500);
    const url = await js(`return location.hash`); await open(url || mine); S = await state();
    ok(S.rows.NVDA[2] && S.rows.NVDA[0] === "20" && S.rows.AAPL[0] === "12.35" && !S.rows.MSFT[2], "the link keeps which numbers were set by hand", JSON.stringify([S.rows.NVDA, S.rows.AAPL, S.rows.MSFT]));
    await type("KO", "5"); S = await state();
    ok(S.rows.NVDA[0] === "20" && S.rows.AAPL[0] === "12.35" && /100% allocated/.test(S.head), "and they still hold after the next number", S.head);

    await js(`q("#sa-alloc-rest").click()`); await sleep(150); S = await state();
    ok(near(sum(S), 37.35) && /62\.65?% left|62\.[67]% left/.test(S.head), "« Set the others to 0 » keeps only the numbers set by hand", S.head);
    await type("MSFT", "62.65"); S = await state();
    ok(/100% allocated/.test(S.head) && near(S.rows.NVDA[1], 20), "three or four companies, to the decimal: exactly 100%", S.head);
    await type("NVDA", "50"); S = await state();
    ok(/30\.0% over 100%/.test(S.head) && S.rows.MSFT[0] === "62.65", "over 100%, it is said and no number is changed behind the reader's back", S.head);
    await js(`q("#sa-alloc-fit").click()`); await sleep(150); S = await state();
    ok(near(sum(S), 100, .3) && /100% allocated/.test(S.head), "« Scale to 100% » still works", S.head);
    await js(`q('#sa-lab-card [data-preset="equal"]').click()`); await sleep(200); S = await state();
    ok(keys.every((k) => near(S.rows[k][1], 100 / n) && !S.rows[k][2]), "a starting mix forgets the numbers set by hand");

    /* links made before today have no list of numbers set by hand */
    await open(`#lab=EUR|NVDA~30,AAPL~20|`); S = await state();
    ok(near(sum(S), 50, .2) && /50\.0% left/.test(S.head), "an older link at 50% opens as it was", S.head);
    await type("MSFT", "50"); S = await state();
    ok(S.rows.NVDA[1] === 30 && S.rows.AAPL[1] === 20 && /100% allocated/.test(S.head), "and can be completed", S.head);

    const g = await js(`const b=box("NVDA"),r=b.getBoundingClientRect(),l=b.closest(".sa-row").getBoundingClientRect();return {fs:parseFloat(getComputedStyle(b).fontSize),h:Math.round(b.closest("label").getBoundingClientRect().height),label:b.getAttribute("aria-label"),mode:b.inputMode,in:[...b.closest(".sa-row").children].every(e=>e.getBoundingClientRect().right<=l.right+.5),wide:document.documentElement.scrollWidth}`);
    ok(/NVIDIA/.test(g.label) && g.mode === "decimal", "the box has a name and calls the number keyboard", JSON.stringify(g));
    ok(g.wide <= w && g.in, "nothing sticks out", JSON.stringify(g));
    if (touch) ok(g.fs >= 16 && g.h >= 40, "big enough for a thumb, and iPhone does not zoom in", JSON.stringify(g));
    ok(!errs.length, "no script error", errs.join(" | "));
  } finally { await Ch.close(); }
}
await Promise.all([run("computer", 1280, 900, false), run("phone", 390, 844, true)]);
console.log(fails ? `${fails} failure(s)` : "all good");
process.exitCode = fails ? 1 : 0;

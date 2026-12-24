/* Stock Analysis with the Tab key, and what a reader sees on arrival (23 Dec 2026: the closed panel kept the keyboard for good).
 *   node tests_front/test_drawer.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "./content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let fails = 0;
const ok = (c, name, why = "") => { fails += !c; console.log(c ? "✓" : "✗", name, c ? "" : why); };
const ch = await openChrome();
async function tab(path, w, h) {
  const { targetId } = await ch.send("Target.createTarget", { url: "about:blank" }), { sessionId } = await ch.send("Target.attachToTarget", { targetId, flatten: true });
  const s = (m, p = {}) => ch.send(m, p, sessionId);
  await s("Page.enable"); await s("Emulation.setFocusEmulationEnabled", { enabled: true });
  await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: w < 700 });
  const js = async (e) => (await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)];${e}})()`, awaitPromise: true, returnByValue: true }).then((r) => { if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r; })).result.value;
  const until = async (e) => { for (let i = 0; i < 90; i++) { if (await js(`return !!(${e})`).catch(() => false)) return true; await sleep(100); } return false; };
  const key = async (k, code, shift) => { for (const type of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type, key: k, code: k, windowsVirtualKeyCode: code, modifiers: shift ? 8 : 0 }); };
  await s("Page.navigate", { url: URL0 + path }); await until(`q("#sa-rows .sa-row") || !q("#sa-sec-lab")`);
  return { js, until, key };
}
try {
  await Promise.all([
    (async () => {                                                                                        // the whole page with the Tab key
      const p = await tab("/stock-analysis#file=KO", 1440, 900); await p.until(`q("[data-srckey]")`);
      const at = `const e=document.activeElement;return [!!e.closest("#sa-drawer"), e===_last, e===document.body||scrollY<300]`;
      const last = await p.js(`const L=a("a[href],button,select,input,[tabindex='0']").filter(e=>!e.disabled&&!e.closest("#sa-drawer")&&e.checkVisibility({visibilityProperty:true}));
        for(const e of L.reverse()){e.focus();if(document.activeElement===e){window._last=e;return e.outerHTML.slice(0,80)}}`);
      let trapped = false, back = 0, n = 0;                                                                // after its last stop the page starts again at its first
      for (; n < 12; n++) { await p.key("Tab", 9); const [d, l] = await p.js(at); trapped ||= d; back += l; }
      ok(last && !trapped && back === 0, "past the last link of the page, the Tab key starts again at the top, never in the closed panel", `last ${last}, trapped ${trapped}`);
      ok(await p.js(`q("#sa-dr-close").focus();return !document.activeElement.closest("#sa-drawer")`), "the closed panel cannot take the focus");
      await p.js(`window._o=q("[data-srckey]");_o.focus();_o.click()`); await sleep(400);
      ok(await p.until(`document.activeElement.id==="sa-dr-close"&&q("#sa-drawer").getBoundingClientRect().right<=innerWidth+1`), "opened, the panel is on screen and holds the focus");
      let out = 0; for (let i = 0; i < 12; i++) { await p.key("Tab", 9, i > 7); out += !(await p.js(at))[0]; }
      ok(out === 0, "the Tab key stays in the open panel, both ways", `${out} stops outside`);
      await p.key("Escape", 27); await sleep(400);
      ok(await p.until(`document.activeElement===_o&&getComputedStyle(q("#sa-drawer")).visibility==="hidden"`), "Escape closes it and goes back to the button that opened it");
    })(),
    ...[390, 1440].map(async (w) => {                                                                     // the browser's back button (23 Dec 2026)
      const p = await tab("/", w, 844), open = `q("#sa-drawer")?.classList.contains("open")`, at = `[location.pathname+location.hash,${open},!!(history.state||{}).dr,Math.round(scrollY)]`; await p.until(`window._sainheOpen&&q('a[href="/stock-analysis"]')`); await p.js(`q('a[href="/stock-analysis"]').click()`); await p.until(`q('tr[data-t="KO"]')`);
      const row = async () => { await p.js(`const r=q('tr[data-t="KO"]');r.scrollIntoView({block:"center",behavior:"instant"});r.click()`); await p.until(open + `&&/What the price implies/.test(q("#sa-dr-body").textContent)`); await sleep(400); return p.js(`return ${at}`); };
      const a0 = await row(); await p.js(`history.back()`); await sleep(700); const a1 = await p.js(`return ${at}`);
      ok(a0[1] && !a1[1] && a1[0] === "/stock-analysis#file=KO" && Math.abs(a1[3] - a0[3]) < 3, `${w}: Back closes the open panel and stays on the page, at the same place`, JSON.stringify([a0, a1]));
      const n = await p.js(`return history.length`), b0 = await row(); await p.js(`q("#sa-dr-close").click()`); await sleep(700); const b1 = await p.js(`return ${at}`);
      ok(!b1[1] && !b1[2] && Math.abs(b1[3] - b0[3]) < 3 && await p.js(`return history.length`) <= n, `${w}: the cross closes it without leaving a dead step behind`, JSON.stringify([b0, b1]));
      await row(); await p.js(`q("[data-gofile]").click()`); await sleep(900); const c1 = await p.js(`return ${at}`);
      ok(!c1[1] && !c1[2] && c1[0] === "/stock-analysis#file=KO", `${w}: « Full company file » closes it and shows the file`, JSON.stringify(c1));
      await p.js(`q('a[href="/learn"]').click()`); await p.until(`q("#mm-wrap")`); await sleep(500); await p.js(`history.back()`);
      ok(await p.until(`q("#sa-head")&&!q("#mm-wrap")&&location.pathname==="/stock-analysis"`), `${w}: from Learn, Back shows Stock Analysis again, not Learn under its address`, await p.js(`return location.href+" · "+document.title`));
    }),
    ...["TSLA", "KO"].map(async (co) => {                                                                 // nothing the reader did not say
      const p = await tab("/stock-analysis#file=" + co, 1440, 900); await p.until(`q("#sim-out")&&q("#sim-out").textContent`);
      const said = () => p.js(`return q("#sim-g-l").textContent+" | "+q("#sim-out").textContent+" | "+q("#sim-view").textContent+" | "+(q("#sa-ff-you-n")?.textContent||"")`), mine = /You believe|Your view|disagreement|growth you believe/;
      const single = await said(); await p.js(`q('#sim-mode [data-m="fade"]').click()`); const fade = await said();
      ok(!mine.test(single) && /highest rate|starts at/.test(single), `${co}: nothing is called the reader's view before a slider moves`, single.slice(0, 260));
      ok(!mine.test(fade), `${co}, two-stage fade: the same`, fade.slice(0, 260));
      await p.js(`q('#sim-mode [data-m="single"]').click();const r=q("#sim-g");r.value=2;r.dispatchEvent(new Event("input",{bubbles:true}))`); const moved = await said();
      ok(/You believe\s*2\.0%/.test(moved) && /Your view:/.test(moved), `${co}: once moved, it is what the reader believes`, moved.slice(0, 200));
      await p.js(`q("#sim-reset").click()`); ok(!mine.test(await said()), `${co}: reset to the price, it no longer is`);
    }),
    (async () => {                                                                                        // a view shared by a link is a view
      const p = await tab("/stock-analysis#file=KO&view=g=3.000;m=single;b=last", 1440, 900); await p.until(`q("#sim-out")&&q("#sim-out").textContent`);
      ok(/You believe\s*3\.0%/.test(await p.js(`return q("#sim-out").textContent`)), "a link that carries a view shows it as a view");
    })(),
    (async () => {                                                                                        // the Lab's two columns on a phone
      const p = await tab("/stock-analysis", 390, 844); await p.until(`(q("#sa-sec-lab").scrollIntoView(), a("#sa-expo-c .sa-bar").length)`);
      const bad = await p.js(`return a("#sa-expo-s .sa-bar,#sa-expo-c .sa-bar").filter(e=>{const v=e.querySelector(".sa-bar-v").getBoundingClientRect(),c=e.parentNode.getBoundingClientRect();
        return v.right>c.right+1||v.right>innerWidth||[...e.children].some(x=>x.scrollWidth>x.clientWidth+1&&!x.matches(".sa-bar-l"))}).length+(q("#sa-expo-s").getBoundingClientRect().right>q("#sa-expo-c").getBoundingClientRect().left+1&&q("#sa-expo-s").getBoundingClientRect().bottom>q("#sa-expo-c").getBoundingClientRect().top?1:0)`);
      ok(bad === 0, "phone: sectors and currencies do not overlap, every percentage is whole", `${bad} lines`);
    })(),
    (async () => {                                                                                        // the day of the price on a company card
      const D = await (await fetch(`${URL0}/data/decks.json`)).json(), wrong = [];
      await Promise.all(D.companies.map(async (c) => { const r = await (await fetch(`${URL0}/data/stock/${c.t}_report.json`)).json(); if ((r.meta?.price_date || null) !== (c.pd || null)) wrong.push(c.t); }));
      ok(D.companies.length > 25 && !wrong.length, "each company card carries the day of its own price", wrong.join());
    })(),
  ]);
} finally { await ch.close(); }
console.log(fails ? `${fails} failed` : "all good"); process.exit(fails ? 1 : 0);

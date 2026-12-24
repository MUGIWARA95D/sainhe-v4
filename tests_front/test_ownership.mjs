/* The map of what the companies own, under Dashboard > Portfolio (24 Dec 2026).
 * Nothing overlaps at the opening, in each sector and for each company; every company opened shows its two percentages, worked out again here from the file.
 *   node tests_front/test_ownership.mjs [url] */
import { openChrome } from "./content_contract.mjs";

const BASE = (process.argv[2] || "http://localhost:7723").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let bad = 0; const ok = (n, c, i = "") => { if (!c) bad++; console.log(`${c ? "✓" : "✗"} ${n}${c ? "" : " — " + JSON.stringify(i).slice(0, 600)}`); };
const M = await (await fetch(BASE + "/data/ownership_map.json")).json(), pc = (x) => (x < 1 ? x.toFixed(2) : x.toFixed(1)) + "%";
/* what must be written for each stake: weight, then stake */
const want = Object.fromEntries(M.companies.map((c) => [c.name, c.stakes.map((s) => [s.company, s.weight_from === "amount" ? pc((100 * s.amount_m) / c.total_m) : s.weight_from === "ceiling" ? "≤ " + pc((100 * s.ceiling_m) / c.total_m) : "N/D", s.shares_held ? pc((100 * s.shares_held) / s.shares_outstanding) + "*" : s.stake || "N/D"])]));

/* names over names, over dots, or cut by the edge */
const LOOK = () => { const S = document.getElementById("ow-svg").getBoundingClientRect(), out = [], hit = (a, b, m) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > m && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > m;
  const L = [...document.querySelectorAll("#ow-svg text")].filter((t) => t.checkVisibility({ visibilityProperty: true })).map((t) => [t.textContent, t.getBoundingClientRect(), Math.min(...[...t.querySelectorAll("tspan")].map((x) => parseFloat(getComputedStyle(x).fontSize)))]), D = [...document.querySelectorAll("#ow-svg circle")].filter((c) => c.checkVisibility()).map((c) => [c.__data__.label, c.getBoundingClientRect()]);
  L.forEach(([a, x, px], i) => { if (px < 11) out.push(`small ${a}`); if (x.left < S.left - 1 || x.right > S.right + 1 || x.top < S.top - 1 || x.bottom > S.bottom + 1) out.push(`cut ${a}`); L.slice(i + 1).forEach(([b, y]) => hit(x, y, 2) && out.push(`${a} / ${b}`)); D.forEach(([b, y]) => hit(x, y, 3) && out.push(`${a} on ${b}`)); });
  D.forEach(([a, x], i) => D.slice(i + 1).forEach(([b, y]) => hit(x, y, 1) && out.push(`dots ${a} / ${b}`)));
  return { out, names: L.map((l) => l[0]), high: Math.round(S.height) }; };

const C = await openChrome();
async function look(name, w, h, theme) {
  const { browserContextId } = await C.send("Target.createBrowserContext"), { targetId } = await C.send("Target.createTarget", { url: "about:blank", browserContextId }), { sessionId: S } = await C.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => C.send(m, p, S), errs = [], touch = w < 1000;
  C.on((m) => { if (m.sessionId === S && m.method === "Runtime.exceptionThrown") errs.push((m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).slice(0, 200)); });
  await s("Page.enable"); await s("Runtime.enable"); await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch }); await s("Emulation.setTouchEmulationEnabled", { enabled: touch });
  await s("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  await s("Page.addScriptToEvaluateOnNewDocument", { source: `try{localStorage.sainhe_onboarded="1";localStorage.sainhe_theme="${theme}"}catch(e){}` });
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)];${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
  const tap = async ([x, y]) => { if (touch) { await s("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] }); await s("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] }); } else for (const type of ["mouseMoved", "mousePressed", "mouseReleased"]) await s("Input.dispatchMouseEvent", { type, x, y, button: type === "mouseMoved" ? "none" : "left", clickCount: 1 }); await sleep(150); };
  const pick = (c) => js(`const p=q("#ow-pick");p.value=${JSON.stringify(c)};p.dispatchEvent(new Event("change"))`), see = () => js(`return (${LOOK})()`);
  const middle = (label) => js(`const c=a("#ow-svg circle").find(c=>c.__data__.label===${JSON.stringify(label)});c.scrollIntoView({block:"center",behavior:"instant"});await new Promise(r=>setTimeout(r,120));const b=c.getBoundingClientRect();return[b.x+b.width/2,b.y+b.height/2]`);
  await s("Page.navigate", { url: BASE + "/" }); for (let i = 0; i < 100 && !(await js(`return document.readyState==="complete"&&!!q("#ow-svg")`).catch(() => false)); i++) await sleep(100);
  ok(`${name}: the map is under the Portfolio table`, await js(`return q("#box-portfolio").compareDocumentPosition(q("#ow-card"))===4&&q("#box-portfolio").closest(".sec-band")===q("#ow-card").closest(".sec-band")`));
  ok(`${name}: at the top of the page the drawing library is not loaded`, !(await js(`return !!window.d3`)));
  await js(`document.documentElement.style.scrollBehavior="auto";q("#ow-wrap").scrollIntoView({block:"start",behavior:"instant"})`); for (let i = 0; i < 100 && !(await js(`return a("#ow-svg circle").length>50`)); i++) await sleep(100); await sleep(400);
  const all = await see(); ok(`${name}: at the opening, without a zoom, nothing overlaps and nothing is cut (${all.names.length} names, ${all.high} px high)`, !all.out.length, all.out);
  ok(`${name}: the ${M.companies.length} companies are named`, M.companies.every((c) => all.names.includes(c.name)), M.companies.map((c) => c.name).filter((c) => !all.names.includes(c)));
  if (!touch) ok(`${name}: the investments and their figures are written at the opening`, M.companies.every((c) => want[c.name].every(([x]) => all.names.some((n) => n.replace(/[\s-]/g, "").includes(x.replace(/[\s-]/g, "").slice(0, 12))))), all.names);
  /* the figures of the lines between two companies, written along them */
  const own = new Set(M.companies.map((c) => c.name)), ties = M.companies.flatMap((c) => want[c.name].filter(([x]) => own.has(x)).map(([x, a, b]) => [c.name, x, `${a} · ${b}`]));
  if (!touch) ok(`${name}: the figures of the ${ties.length} links between two companies are written too`, ties.length > 0 && ties.every(([, , f]) => all.names.filter((n) => n === f).length >= ties.filter((t) => t[2] === f).length), ties.filter(([, , f]) => !all.names.includes(f)));
  for (let i = 1; i <= 5; i++) { await js(`q("#ow-sectors button:nth-child(${i})").click()`); await sleep(120); const r = await see(); ok(`${name}: sector ${i}: nothing overlaps, nothing is cut`, !r.out.length && r.names.length > 5, r.out); }
  const wrong = [];
  for (const c of M.companies) { await pick(c.name); await sleep(60); const r = await see(); if (r.out.length) wrong.push([c.name, ...r.out.slice(0, 2)]);
    for (const [x, weight, stake] of want[c.name]) if (!r.names.some((n) => n.replace(/[\s-]/g, "").startsWith(x.replace(/[\s-]/g, "")) && n.replace(/\s/g, "").includes(`Weight${weight}Stake${stake}`.replace(/\s/g, "")))) wrong.push([c.name, x, weight, stake]); }
  ok(`${name}: each company opened: its investments with their weight and their stake, as worked out here`, !wrong.length, wrong);
  // the finger, or the mouse
  await pick(""); await sleep(100); await tap(await middle("Rheinmetall")); ok(`${name}: a tap on a company opens it`, (await js(`return q("#ow-pick").value`)) === "Rheinmetall");
  await tap(await middle("4iG")); const card = await js(`const t=q("#ow-tip"),b=t.getBoundingClientRect();return[t.checkVisibility()&&b.left>=-1&&b.right<=innerWidth+1,t.innerText,a("#ow-tip a").every(x=>x.href.startsWith("https://")),a("#ow-tip a").length]`);
  ok(`${name}: a tap on an investment gives its amount, its date and its source`, card[0] && /Amount/.test(card[1]) && /Date/.test(card[1]) && card[2] && card[3] > 0, card);
  ok(`${name}: the day the filings were read is said`, /Filings last read on \d/.test(await js(`return q("#ow-new").innerText`)));
  ok(`${name}: the page is no wider than the screen, no error`, (await js(`return document.documentElement.scrollWidth`)) <= w && !errs.length, errs);
  await C.send("Target.disposeBrowserContext", { browserContextId });
}
try { await Promise.all([look("computer", 1440, 900, "light"), look("phone", 390, 844, "dark"), look("tablet", 820, 1180, "light")]); } catch (e) { ok("the test ran to its end", false, String(e.stack || e)); }
C.close?.(); console.log(bad ? `${bad} FAILED` : "all passed"); process.exit(bad ? 1 : 0);

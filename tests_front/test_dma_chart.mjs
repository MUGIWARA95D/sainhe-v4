/* Portfolio and Indices, opened row: the price and its 200-day average (2 Jan 2027).
 *   node tests_front/test_dma_chart.mjs [url]          No dependency: Node 22+ and Chrome. About 15 s.
 * The figures written and drawn are those of the file, the last day is on the screen of a phone, both themes, and a file that is missing or
 * does not arrive is said. */
import { openChrome } from "./content_contract.mjs";
const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, ""), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const C = await openChrome(); let bad = 0;
const ok = (t, c, info = "") => { if (!c) bad++; console.log(`${c ? "✓" : "✗"} ${t}${c ? "" : "  → " + JSON.stringify(info).slice(0, 500)}`); };

async function visit(w) {
  const { browserContextId } = await C.send("Target.createBrowserContext"), { targetId } = await C.send("Target.createTarget", { url: "about:blank", browserContextId });
  const { sessionId: S } = await C.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => C.send(m, p, S), T = w + " px: ";
  for (const d of ["Page", "Runtime", "Network"]) await s(d + ".enable");
  await s("Emulation.setDeviceMetricsOverride", { width: w, height: 900, deviceScaleFactor: 1, mobile: w < 800 });
  await s("Page.addScriptToEvaluateOnNewDocument", { source: "localStorage.sainhe_onboarded='1'" }); await s("Page.navigate", { url: URL0 + "/" });
  const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || e); return r.result.value; };
  for (let i = 0; i < 40 && !(await js(`return !!document.querySelector("#ptb strong")`)); i++) await sleep(250);
  await js(`window.rows=()=>[...document.querySelectorAll("#ptb tr")].filter(r=>r.querySelector("strong"));window.tk=r=>r.querySelector("strong").textContent;
    window.open1=async t=>{rows().find(r=>tk(r)===t).click();for(let i=0;i<40&&!document.querySelector(".pt-dma-plot canvas,.pt-dma-plot .pt-cap");i++)await new Promise(r=>setTimeout(r,50));}`);
  /* every company: what is written is what the file holds */
  const wrong = await js(`const out=[],f=x=>x.toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2});for(const t of rows().map(tk)){const r=await fetch("/data/dma200/"+encodeURIComponent(t)+".json");if(!r.ok)continue;const d=await r.json();await open1(t);
    const box=document.querySelector(".pt-dma"),cv=box.querySelector("canvas"),n=d.close.length-1;if(n<0){if(!/^N\\/D/.test(box.textContent))out.push([t,box.textContent]);rows().find(r=>tk(r)===t).click();continue}
    const c=cv&&Chart.getChart(cv),key=box.querySelector(".pt-dma-key").textContent,a=d.dma[n],g=a===null?null:((d.close[n]-a)/a*100);
    if(!c||JSON.stringify(c.data.datasets[0].data)!==JSON.stringify(d.close)||JSON.stringify(c.data.datasets[1].data)!==JSON.stringify(d.dma)||!key.includes(f(d.close[n]))||!key.includes(a===null?"N/D":f(a))||(g!==null&&!key.includes(Math.abs(g).toFixed(1)+"%"))||(a===null&&!box.textContent.includes(d.n+" closes on record")))out.push([t,key]);
    rows().find(r=>tk(r)===t).click()}return out`);
  ok(T + "each company: the chart and its figures are those of its file", !wrong.length, wrong);
  const first = await js(`window.T1=null;for(const t of rows().map(tk)){const d=await(await fetch("/data/dma200/"+encodeURIComponent(t)+".json")).json();if(d.dma.at(-1)){T1=t;break}}await open1(T1);return T1`);
  const g = await js(`const p=document.querySelector(".pt-dma-plot").getBoundingClientRect(),v=document.querySelector(".pt-scroll").getBoundingClientRect(),s=document.querySelector(".pt-expand-side").getBoundingClientRect(),r=document.querySelector(".pt-expand-row").getBoundingClientRect();return{l:p.left>=v.left,r:p.right<=v.right+1,right:p.left>=s.right,h:Math.round(r.height),page:document.documentElement.scrollWidth-innerWidth}`);
  ok(T + "the last day is in what is seen of the table, the page does not widen", g.l && g.r && g.page <= 0, g);
  if (w > 1000) ok(T + "the new chart is on the right of the first one, the row stays under 260 px", g.right && g.h < 260, g);
  const ink = `const c=Chart.getChart(document.querySelector(".pt-dma canvas"));return c.data.datasets.map(x=>x.borderColor).join()`, a = await js(ink);
  await js(`const e=document.documentElement;e.dataset.theme=e.dataset.theme==="dark"?"light":"dark"`); await sleep(200); const b = await js(ink); ok(T + "another theme: both lines take its colours", a !== b && !/,,|^,|,$/.test(a + "," + b), [a, b]);
  await js(`rows().find(r=>tk(r)===T1).click()`); ok(T + "closed: no chart is left behind", await js(`return !document.querySelector(".pt-dma")`));
  /* Indices: the same chart under a clicked line, as wide as what is seen; a rate is compared in points, a level in percent */
  const idx = await js(`const out=[],f=x=>x.toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2}),all=[...document.querySelectorAll("#idx-tb tr[id]")];
    for(const r of all){const t=r.querySelector("td span").textContent,a=await fetch("/data/dma200/"+encodeURIComponent(t.replace("^",""))+".json");if(!a.ok){out.push([t,a.status]);continue}const d=await a.json();
      r.click();for(let i=0;i<40&&!document.querySelector(".idx-open canvas,.idx-open .pt-dma-plot .pt-cap");i++)await new Promise(z=>setTimeout(z,50));
      const b=document.querySelectorAll(".idx-open"),cv=b[0]?.querySelector("canvas"),c=cv&&Chart.getChart(cv),k=b[0]?.textContent||"",n=d.close.length-1,av=d.dma[n],g=av===null?"N/D":d.unit==="Percent"?Math.abs(d.close[n]-av).toFixed(2)+" pts":Math.abs((d.close[n]-av)/av*100).toFixed(1)+"%";
      if(b.length!==1||r.nextElementSibling!==b[0].parentNode||!c||JSON.stringify(c.data.datasets.map(x=>x.data))!==JSON.stringify([d.close,d.dma])||!k.includes(f(d.close[n]))||!k.includes(g)||!k.includes(d.unit+", ")||/Adjusted/.test(k))out.push([t,k])}
    const p=document.querySelector(".idx-open .pt-dma-plot").getBoundingClientRect(),v=document.querySelector(".idx-scroll").getBoundingClientRect(),h=document.querySelector(".idx-open").offsetHeight,last=all.at(-1);
    const see={l:p.left>=v.left,r:p.right<=v.right+1,h,page:document.documentElement.scrollWidth-innerWidth};last.click();const shut=!document.querySelector(".idx-open");
    const key=k=>last.dispatchEvent(new KeyboardEvent("keydown",{key:k,bubbles:true,cancelable:true}));key("Enter");const on=!!document.querySelector(".idx-open");key("Escape");
    const hole=document.querySelector("#th-index .ci");hole.click();const quiet=!document.querySelector(".idx-open");return{n:all.length,out,see,shut,keys:on&&!document.querySelector(".idx-open"),quiet}`);
  ok(T + "Indices, each line: one chart under it, its figures are those of its file", idx.n > 9 && !idx.out.length, [idx.n, idx.out]);
  ok(T + "Indices: the last day is in what is seen, the page does not widen, the line stays under 260 px", idx.see.l && idx.see.r && idx.see.page <= 0 && idx.see.h < 260, idx.see);
  ok(T + "Indices: a second click closes, so does Escape, Enter opens", idx.shut && idx.keys && idx.quiet, idx);
  if (w > 1000) {
    /* the files already read are kept: a new visit is needed to meet an error */
    await s("Page.navigate", { url: URL0 + "/?again" }); await sleep(2500);
    const say = async (code) => js(`window.fetch=()=>Promise.resolve(new Response("",{status:${code}}));const r=[...document.querySelectorAll("#ptb tr")].find(r=>r.querySelector("strong"));r.click();await new Promise(z=>setTimeout(z,300));const t=document.querySelector(".pt-dma-plot").textContent;r.click();return t`);
    const lost = await say(500), none = await say(404); ok(T + "a file that does not arrive is said, and asked again at the next opening; a company without one too", /could not be loaded/.test(lost) && /^N\/D/.test(none), [lost, none]);
  }
  return first;
}
for (const w of [1440, 390]) await visit(w);
console.log("dma chart:", bad ? `${bad} to fix` : "all good"); await C.close?.(); process.exit(bad ? 1 : 0);

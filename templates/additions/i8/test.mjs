/* Addition i8 (25 Dec 2026): the filed accounts of a company file as a spreadsheet. The file is taken from the button itself, then
 * every line is compared with the public facts (/data/facts/company/<TICKER>.json): value, currency, dates, tag, link.
 *   node templates/additions/i8/test.mjs [url]          No dependency: Node 22+ and Chrome. */
import { openChrome } from "../../../tests_front/content_contract.mjs";

const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, "");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), get = async (p) => (await fetch(URL0 + p)).json();
let fails = 0;
const ok = (c, name, why = "") => { fails += !c; console.log(c ? "✓" : "✗", name, c ? "" : String(why).slice(0, 400)); };
/* a strict reader of its own, not the page's writer turned round */
function read(text, sep) {
  const rows = [[]]; let i = 0;
  while (i < text.length) {
    let v = "";
    if (text[i] === '"') { for (i++; ; i++) { if (text[i] !== '"') v += text[i]; else if (text[i + 1] === '"') { v += '"'; i++; } else break; } i++; }
    else while (i < text.length && text[i] !== sep && text[i] !== "\r") v += text[i++];
    rows.at(-1).push(v);
    if (text[i] === sep) i++; else { i += 2; if (i < text.length) rows.push([]); }
  }
  return rows;
}
const COLS = ["Company", "Ticker", "Line", "Value", "Unit", "Currency", "Fiscal year", "Period end", "Report", "Filing number", "XBRL tag", "How it was read", "Link to the filing", "Note"];

async function run(name, w, h, touch, locale, tickers) {
  const Ch = await openChrome(), errs = [];
  try {
    const { targetId } = await Ch.send("Target.createTarget", { url: "about:blank" }), { sessionId: X } = await Ch.send("Target.attachToTarget", { targetId, flatten: true });
    Ch.on((m) => { if (m.sessionId === X && m.method === "Runtime.exceptionThrown") errs.push(m.params.exceptionDetails.exception?.description?.slice(0, 200) || m.params.exceptionDetails.text); });
    const s = (m, p) => Ch.send(m, p, X); await s("Runtime.enable"); await s("Page.enable"); await s("Emulation.setLocaleOverride", { locale });
    await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch }); await s("Emulation.setTouchEmulationEnabled", { enabled: touch });
    /* the file as the browser receives it: its bytes and its name; nothing is written on the disk */
    await s("Page.addScriptToEvaluateOnNewDocument", { source: `try{localStorage.sainhe_onboarded='1'}catch(e){}; window.__f=[];
      const mk=URL.createObjectURL.bind(URL); URL.createObjectURL=b=>{const u=mk(b);window.__f.push({b,u});return u};
      const ck=HTMLAnchorElement.prototype.click; HTMLAnchorElement.prototype.click=function(){const f=window.__f.find(x=>x.u===this.href); if(f&&this.download){f.n=this.download;return} return ck.call(this)};` });
    const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const q=x=>document.querySelector(x),a=x=>[...document.querySelectorAll(x)];${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
    const until = async (e, n = 150) => { for (let i = 0; i < n; i++) { if (await js(`return !!(${e})`).catch(() => false)) return true; await sleep(100); } return false; };
    const take = async (which) => js(`window.__f.length=0; q('.sa [data-i8="${which}"]').click(); const f=window.__f[0]; if(!f) return null;
      const b=new Uint8Array(await f.b.arrayBuffer()); return {n:f.n, bom:b[0]===0xef&&b[1]===0xbb&&b[2]===0xbf, t:new TextDecoder().decode(b)}`);
    console.log(`── ${name} ${w}×${h}, ${locale}`);
    for (const t of tickers) {
      await s("Page.navigate", { url: "about:blank" }); await s("Page.navigate", { url: `${URL0}/stock-analysis#file=${encodeURIComponent(t)}` });
      if (!await until(`q("#sa-facts .sa-tile") && (q("#sa-head .sa-name small")?.textContent||"").startsWith(${JSON.stringify(t)})`)) { ok(false, `${t}: its file opens`); continue; }
      const F = await get(`/data/facts/company/${encodeURIComponent(t)}.json`), R = await get(`/data/stock/${encodeURIComponent(t)}_report.json`), map = R.drill_down.source_map_per_tag;
      const yahoo = Object.values(map).every((f) => f.filing_form === "Yahoo");
      await js(`if(q("#sa-more-body").hidden) q("#sa-more").click()`);
      ok((await js(`return a(".add-i8").length`)) === 1, `${t}: one place for the spreadsheet in the record, once`);
      if (yahoo) {
        ok(await js(`return !q(".add-i8 button") && /Yahoo Finance/.test(q(".add-i8")?.textContent||"")`), `${t}: no filed figure, no button, and the reason`);
        ok(await js(`return !q("#sa-head [data-i8]")`), `${t}: no button at the top either`); continue;
      }
      const f = await js(`return !!q('.add-i8 [data-i8="main"]')`) ? await take("main") : null, g = f && await take("alt");
      ok(f && g, `${t}: the two versions of the file come out`); if (!f || !g) continue;
      ok((await js(`return a('#sa-head [data-i8="top"]').length`)) === 1 && (await take("top"))?.t === f.t, `${t}: the button at the top of the file gives the same file`);
      const comma = locale === "en-US", A = read((comma ? f : g).t, ","), B = read((comma ? g : f).t, ";");
      ok(f.bom && g.bom && f.n === `sainhe_${t}_filed-accounts_FY${R.fiscal_year}.csv`, `${t}: UTF-8 said to Excel, and a name that says what it holds`, f.n);
      ok(JSON.stringify(A[0]) === JSON.stringify(COLS) && JSON.stringify(B[0]) === JSON.stringify(COLS) && [...A, ...B].every((r) => r.length === COLS.length), `${t}: the same ${COLS.length} columns on every line`);
      ok(A.length === B.length && A.every((r, i) => !i || r.every((v, j) => v === B[i][j] || j === 3 && v === B[i][j].replace(",", "."))), `${t}: both versions say the same, the decimal mark apart`);
      const rows = A.slice(1).map((r) => Object.fromEntries(COLS.map((c, i) => [c, r[i]]))), full = rows.filter((r) => r.Value !== ""), bad = [];
      const facts = new Map(F.financials.map((x) => [x.id.split(".financials.")[1], x])), keys = Object.keys(map).filter((k) => map[k].filing_form !== "Yahoo" && !/^yahoo:/i.test(map[k].xbrl_tag));
      ok(full.length === keys.length && new Set(rows.map((r) => r.Line)).size === rows.length, `${t}: ${full.length} filed lines, none lost, none twice`, `${full.length} against ${keys.length}`);
      const cover = (k) => k === "shares_outstanding" && map[k].end_date > R.meta.fiscal_year_end;      // counted after the year of the report
      for (const k of keys) {
        const x = facts.get(k), label = String(x.label ?? x.name).replace(/, fiscal year \d+$/, ""), named = label !== k;
        const r = full.find((r) => named ? r.Line === label : r["XBRL tag"] === x.xbrl_tag.replace(/^(derived|proxy):/, "") && +r.Value === x.value);
        if (!r || +r.Value !== x.value || (cover(k) ? r["Fiscal year"] !== "" || !/cover page/.test(r.Note) : +r["Fiscal year"] !== x.fiscal_year) || r["Period end"] !== x.as_of || r["Link to the filing"] !== x.source_url || r["XBRL tag"] !== x.xbrl_tag.replace(/^(derived|proxy):/, "")
          || r.Currency !== (k.startsWith("shares") ? "" : (x.currency || F.currency).split("/")[0])) bad.push(`${k}: ${JSON.stringify(r)} against ${JSON.stringify(x)}`);
        else if (/^(derived|proxy):|\+/.test(x.xbrl_tag) === /^As filed/.test(r["How it was read"])) bad.push(`${k}: ${x.xbrl_tag} said « ${r["How it was read"]} »`);
        else if (/^(lt|st)_debt$/.test(k) && !/other lines are not in it/.test(r.Note)) bad.push(`${k}: a reader may take one line for the whole debt`);
        else if (x.fiscal_year < R.fiscal_year && !/^Older line/.test(r.Note)) bad.push(`${k}: of ${x.fiscal_year}, not said`);
      }
      ok(!bad.length, `${t}: every line equal to the public facts (value, currency, dates, tag, link)`, bad.slice(0, 2).join(" | "));
      ok(full.every((r) => /^https:\/\/(www\.sec\.gov|filings\.xbrl\.org)\//.test(r["Link to the filing"]) && /^\d{4}-\d\d-\d\d$/.test(r["Period end"]) && r["Filing number"]), `${t}: each figure has its date, its filing and a link to the official site`);
      ok(rows.every((r) => r.Value !== "" || /^Empty: /.test(r.Note) && !r.Currency && !r["Link to the filing"]), `${t}: ${rows.length - full.length} empty lines, each with its reason, nothing filled in`);
      ok((await js(`return q(".add-i8").textContent`)).includes(`${full.length} lines`), `${t}: the page announces the right number of lines`);
    }
    ok(await js(`document.dispatchEvent(new CustomEvent("sainhe:currency")); return a(".add-i8").length===1&&a('#sa-head [data-i8]').length===1`), "after a change of currency, still there once");
    ok(await js(`return document.documentElement.scrollWidth <= innerWidth + 1`), "no sideways scroll of the page");
    ok(await js(`return a(".sa [data-i8]").every(b=>{b.scrollIntoView({block:"center",behavior:"instant"});const r=b.getBoundingClientRect();return r.height>=${touch ? 44 : 12}&&r.left>=0&&r.right<=innerWidth})`), "the buttons fit the screen and the finger");
    ok(!/\b(buy|sell|should|better|recommend)\b/i.test(await js(`return q(".add-i8").textContent`)), "no advice");
    ok(!errs.length, "no script error", errs.join(" | "));
  } finally { Ch.close?.(); }
}
await Promise.all([run("computer", 1440, 900, false, "en-US", ["KAP.IL", "RMS.PA", "TSM", "AAPL"]), run("phone", 390, 844, true, "fr-FR", ["GEBN.SW", "XOM", "RACE"])]);
console.log(`i8: ${fails ? fails + " to fix" : "all good"}`);
process.exit(fails ? 1 : 0);

/* A figure that rounds to zero is written without a sign: "-0.0%" says it moved (22 Dec 2026).
   node tests_front/test_zero_sign.mjs [https://night.sainhe.workers.dev]
   On each page: no signed zero percentage in the text (every Rotation view), the reachable formatting functions
   tried with tiny values, and no script that builds a signed percentage without the shared helper. */
import { openChrome } from "./content_contract.mjs";
const URL0 = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, "");
const PAGES = ["/", "/stock-analysis#file=ASML", "/learn", "/contact"];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)); let bad = 0;
const ok = (t, c, info = "") => { if (!c) bad++; console.log(`${c ? "✓" : "✗"} ${t}${c ? "" : "  → " + JSON.stringify(info).slice(0, 900)}`); };

/* runs inside the page */
async function probe() {
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const signed = /(?<![\d.,])[+\-−±]\s?0(?:[.,]0+)?\s?%/, found = new Set();
  const read = () => { const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) { const e = w.currentNode.parentElement; if (e.closest("script,style,template,noscript")) continue;
      const t = e.textContent.trim(); if (signed.test(w.currentNode.nodeValue) || (signed.test(t) && t.length < 60)) found.add((e.className || e.tagName) + ": " + t.slice(0, 80)); } };
  for (let y = 0; y < document.documentElement.scrollHeight; y += 700) { window.scrollTo({ top: y, behavior: "instant" }); await wait(60); }
  await wait(1500); read();
  /* every view of the Rotation grid: the buttons of its box, region × period */
  const sets = [...document.querySelectorAll("#sm-ztabs [data-z]")], tfs = [...document.querySelectorAll("#sm-ptabs [data-tf]")];
  for (const r of sets.length ? sets : [null]) { r?.click(); for (const t of tfs) { t.click(); await wait(30); read(); } }

  const tiny = [-0.0004, 0.0004, 0, -0.00049, -0.000001], wrong = [];
  const F = window.SAINHE_FMT, C = window.SainheCards;
  for (const v of tiny) {
    if (F) for (const d of [0, 1]) { const s = F.fmtPct(v, d); if (s !== (0).toFixed(d) + "%") wrong.push(["fmtPct", v, d, s]); }
    if (F) { const s = F.fmtPct(v / 100); if (s !== "0.00%") wrong.push(["fmtPct", v / 100, 2, s]); }
    if (C) for (const plus of [false, true]) { const s = C.pc(v, plus); if (s !== "0.0%") wrong.push(["SainheCards.pc", v, plus, s]); }
  }
  if (F) for (const [v, d, want] of [[0.0123, 2, "+1.23%"], [-0.0123, 2, "-1.23%"], [0.0006, 1, "+0.1%"], [-0.0006, 1, "-0.1%"]]) if (F.fmtPct(v, d) !== want) wrong.push(["fmtPct changed", v, d, F.fmtPct(v, d)]);
  /* the functions closed inside their box cannot be called: their source must go through the helper */
  const raw = [], own = [...document.scripts].filter((s) => !/json/.test(s.type) && (!s.src || new URL(s.src).pathname.startsWith("/js/")));      // written in the page, or moved to a file; not the libraries
  const code = await Promise.all(own.map((s) => s.src ? fetch(s.src).then((r) => { if (!r.ok) throw new Error(s.src + " " + r.status); return r.text(); }) : s.textContent));
  for (const text of code) for (const line of text.split("\n"))
    if (/toFixed\([^()]*(\([^()]*\))?[^()]*\)\s*\+\s*["'`]%|toFixed\([^()]*\)\}%/.test(line) && !/width|left:|\.left\b|style|allocat|sa-row-w|sa-alloc|toFixed\(\d\)}% \$\{c\.ep|Math\.abs\(c\.ep|pc: \(x, s\)|const (pct|s) =|function signed|pc: function/.test(line)) raw.push(line.trim().slice(0, 110));
  return { found: [...found], wrong, raw, read: code.join("").length, helper: !!F };
}

const ch = await openChrome();
try {
  for (const path of PAGES) {
    const { targetId } = await ch.send("Target.createTarget", { url: "about:blank" });
    const { sessionId: S } = await ch.send("Target.attachToTarget", { targetId, flatten: true });
    await ch.send("Page.enable", {}, S); await ch.send("Emulation.setFocusEmulationEnabled", { enabled: true }, S);
    await ch.send("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" }, S);
    const loaded = new Promise((done) => { const off = ch.on((m) => { if (m.sessionId === S && m.method === "Page.loadEventFired") { off(); done(); } }); setTimeout(done, 30000); });
    await ch.send("Page.navigate", { url: URL0 + path }, S); await loaded; await sleep(path.includes("stock") ? 4000 : 1500);
    const r = await ch.send("Runtime.evaluate", { expression: `(${probe})()`, awaitPromise: true, returnByValue: true }, S);
    if (r.exceptionDetails) throw new Error(path + ": " + r.exceptionDetails.exception?.description);
    const p = r.result.value;
    ok(`${path}: no signed zero percentage on the page`, !p.found.length, p.found.slice(0, 6));
    ok(`${path}: tiny values are written without a sign by the page functions`, p.helper && !p.wrong.length, p.wrong.slice(0, 6));
    ok(`${path}: no percentage built outside the shared helper`, !p.raw.length && p.read > 50000, p.raw.length ? p.raw.slice(0, 8) : `only ${p.read} characters of script read`);
    await ch.send("Target.closeTarget", { targetId });
  }
} finally { await ch.close(); }
console.log(bad ? `zero sign: ${bad} failed` : "zero sign: all passed"); process.exit(bad ? 1 : 0);

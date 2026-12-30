/* Content contract (19 Dec 2026) — the front-end may be redesigned, no content may be lost.
 *
 *   node tests_front/content_contract.mjs baseline [url] [older urls…]   photograph the reference (default https://sainhe.com)
 *   node tests_front/content_contract.mjs check [url|dir]  compare a site or a local build (default ./output)
 *
 * How: a real headless Chrome opens each page, runs its JavaScript, scrolls it (the Lab loads late), opens every
 * fold, then everything a reader can meet is listed:
 *   text     every block of text, hidden or folded ones included
 *   control  buttons, fields, sliders, choices (by label)
 *   tip      tooltips and accessibility labels (title, aria-label, data-tt, data-tip, alt)
 *   link     link targets; anchor: every #id a link on the site points to
 *   meta     title, description, canonical
 *   string   sentences written inside the scripts: shown only in some states (errors, tips, descriptions)
 *
 * Values change every day, so digits become "#", and what is pure data (news, prices, tickers' states) is not
 * compared. The older urls are archived deployments of other days (same code, other data): whatever one of them
 * lacks is "volatile" — a state of the day ("Elevated Fear"). A volatile item passes if the page shows it OR its
 * scripts can still say it; if not even today's scripts hold it, it is data and is dropped. Comparison ignores markup, order, letter case and spaces: a text may move, be folded or be split
 * across new elements; it may not vanish. A text moved to another page is reported, not failed.
 *
 *   node tests_front/content_contract.mjs selftest [dir]   damage a build on purpose: each damage must be caught
 *
 * Removing something on purpose: add it to tests_front/content_exceptions.json with the reason and the date of
 * the owner's agreement. A text reworded rather than removed also gives its new version in "now": that one must be there. No dependency: Node 22+ (WebSocket) and an installed Chrome, Chromium or Edge.
 */
import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { existsSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const BASELINE = join(HERE, "content_baseline.json"), EXCEPTIONS = join(HERE, "content_exceptions.json");
const PAGES = ["/", "/stock-analysis", "/learn", "/contact"];
// Dashboard readings that change with the market: volatile even when the archived days all show the same one
const STATE = /^(expensive|fair|cheap|attractive|neutral|restrictive|accommodative|expansion|contraction|mixed|risk-(on|off)|normal|complacency|elevated fear|panic|flat\b.*|inverted\b.*|steep\b.*|(rising|falling|flat) over .*|(above|below) \d+%|\d+% to \d+%|vix.*)$/i;
const KINDS = ["text", "control", "tip", "link", "anchor", "meta", "string"];

/* ── browser ─────────────────────────────────────────────────────────────── */
function chromePath() {
  const c = [process.env.CHROME_PATH, "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"];
  const p = c.find((x) => x && existsSync(x));
  if (!p) throw new Error("No Chrome found: set CHROME_PATH");
  return p;
}
export async function openChrome() {
  const dir = mkdtempSync(join(tmpdir(), "contract-"));
  const proc = spawn(chromePath(), ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${dir}`, "--no-first-run",
    "--no-default-browser-check", "--disable-extensions", "--window-size=1440,900", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
  const ws = await new Promise((ok, ko) => {
    let buf = ""; const t = setTimeout(() => ko(new Error("Chrome did not start")), 30000);
    proc.stderr.on("data", (d) => { buf += d; const m = /DevTools listening on (ws:\S+)/.exec(buf); if (m) { clearTimeout(t); ok(m[1]); } });
    proc.on("exit", () => ko(new Error("Chrome exited: " + buf.slice(-300))));
  });
  const sock = new WebSocket(ws); await new Promise((ok, ko) => { sock.onopen = ok; sock.onerror = ko; });
  let id = 0; const wait = new Map(), subs = new Set();
  sock.onmessage = (e) => { const m = JSON.parse(e.data);
    if (m.id && wait.has(m.id)) { const { ok, ko } = wait.get(m.id); wait.delete(m.id); m.error ? ko(new Error(m.error.message)) : ok(m.result); }
    else subs.forEach((f) => f(m)); };
  const send = (method, params = {}, sessionId) => new Promise((ok, ko) => { const i = ++id; wait.set(i, { ok, ko }); sock.send(JSON.stringify({ id: i, method, params, sessionId })); });
  return { send, on: (f) => { subs.add(f); return () => subs.delete(f); },
    close: async () => { try { await send("Browser.close"); } catch { /* already gone */ } proc.kill(); await new Promise((r) => setTimeout(r, 300)); try { rmSync(dir, { recursive: true, force: true }); } catch { /* Windows may still hold a file */ } } };
}

/* ── runs inside the page ────────────────────────────────────────────────── */
async function collect() {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  // scroll through the page: late content (Lab, charts, reveal on scroll) loads when it comes near
  for (let y = 0; y < document.documentElement.scrollHeight; y += 700) { window.scrollTo({ top: y, behavior: "instant" }); await sleep(60); }
  const until = Date.now() + 25000;                     // the Lab is the last to arrive
  while (document.getElementById("sa-sec-lab") && !document.querySelector("#sa-rows .sa-row") && Date.now() < until) await sleep(200);
  let last = -1; while (last !== document.body.textContent.length) { last = document.body.textContent.length; await sleep(700); }
  document.querySelectorAll("details").forEach((d) => { d.open = true; });

  const out = { text: [], control: [], tip: [], link: [], anchor: [], meta: [], string: [] };
  const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
  // pure data: changes every day by nature, its presence is checked through headers, labels and controls
  const DATA = "#news-scroll, #ticker, #idx-tb, #ptb, #sm-grid, #sec-scroll, #pt-anomalies, #sa-tbl tbody, #sa-crisis-tbl tbody, #sa-head, #mm-svg, [data-volatile], .ai-snap table, canvas, .ts-age, .box-ts";
  const skip = (e) => e.closest("script,style,noscript,template") || e.closest(DATA);
  const inline = (e) => /^(A|ABBR|B|BDI|CITE|CODE|EM|I|KBD|MARK|Q|S|SMALL|SPAN|STRONG|SUB|SUP|TIME|U|VAR|BR|WBR|TSPAN|LABEL)$/i.test(e.tagName) && !/^(block|flex|grid|table)/.test(getComputedStyle(e).display);
  const blocks = new Map(); const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (tw.nextNode()) { const n = tw.currentNode; if (!n.nodeValue.trim()) continue; let e = n.parentElement; if (!e || skip(e)) continue;
    while (e.parentElement && e !== document.body && inline(e)) e = e.parentElement;
    blocks.set(e, (blocks.get(e) || "") + n.nodeValue); }
  blocks.forEach((t) => out.text.push(clean(t)));
  document.querySelectorAll("button,input,select,textarea,[role=button],summary,option").forEach((e) => { if (skip(e)) return;
    const l = clean(e.getAttribute("aria-label") || (e.labels && e.labels[0] && e.labels[0].textContent) || e.textContent || e.id);
    out.control.push((e.type && e.tagName === "INPUT" ? e.type : e.tagName.toLowerCase()) + ": " + l); });
  document.querySelectorAll("[title],[aria-label],[data-tt],[data-tip],[alt]").forEach((e) => { if (skip(e)) return;
    ["title", "aria-label", "data-tt", "data-tip", "alt"].forEach((a) => { const v = clean(e.getAttribute(a)); if (v.length > 2) out.tip.push(v); }); });
  document.querySelectorAll("a[href]").forEach((e) => { if (skip(e)) return; const h = e.getAttribute("href"); if (h && h !== "#") out.link.push(h); });
  document.querySelectorAll("[id]").forEach((e) => out.anchor.push(e.id));
  out.meta.push("title: " + document.title);
  document.querySelectorAll('meta[name="description"],meta[property^="og:"],link[rel="canonical"]').forEach((e) => out.meta.push((e.name || e.getAttribute("property") || "canonical") + ": " + (e.content || e.getAttribute("href"))));
  // scripts, inline or in files (a redesign may move them): their sentences are content too
  const src = [...document.scripts].filter((s) => !/json/.test(s.type || ""));
  const code = await Promise.all(src.map((s) => !s.src ? s.textContent : s.src.startsWith(location.origin) ? fetch(s.src).then((r) => r.text()).catch(() => "") : ""));
  return JSON.stringify({ ...out, code: code.join("\n;\n"), ready: !document.getElementById("sa-sec-lab") || !!document.querySelector("#sa-rows .sa-row") });
}

/* user-facing sentences in JavaScript: string literals of three words or more, comments and code left out */
function sentences(code) {
  const out = []; const n = code.length; let i = 0, prev = "";
  while (i < n) {
    const c = code[i], d = code[i + 1];
    if (c === "/" && d === "/") { while (i < n && code[i] !== "\n") i++; continue; }
    if (c === "/" && d === "*") { i = code.indexOf("*/", i + 2); if (i < 0) break; i += 2; continue; }
    if (c === "/" && /[=(,:;!&|?{}\[\n]|^$/.test(prev)) { let cls = false; i++;                    // regular expression
      while (i < n && code[i] !== "\n") { if (code[i] === "\\") i += 2; else { if (code[i] === "[") cls = true; else if (code[i] === "]") cls = false; else if (code[i] === "/" && !cls) break; i++; } } i++; prev = "x"; continue; }
    if (c === '"' || c === "'" || c === "`") { let s = ""; i++;
      while (i < n && code[i] !== c) { if (code[i] === "\\") { const e = code[i + 1]; if (e === "u") { s += String.fromCharCode(parseInt(code.slice(i + 2, i + 6), 16) || 32); i += 6; } else { s += e === "n" ? " " : e; i += 2; } } else s += code[i++]; }
      i++; prev = "x";
      const t = s.replace(/<[^>]*>/g, " ").replace(/&[a-z#0-9]+;/gi, " ").replace(/\$\{[^}]*\}/g, " ").replace(/\s+/g, " ").trim();
      if (/[a-z]/i.test(t) && (t.match(/\b[A-Za-z][A-Za-z'’-]+\b/g) || []).length >= 3 && !/[{};]|^[.#@]|=>|:\s*\w+\(|px|rgba?\(|\bvar\(|^\w+-\w+ \w+-\w+/.test(t)) out.push(t);
      continue; }
    if (!/\s/.test(c)) prev = c; else if (c === "\n" && prev === "") prev = "";
    i++;
  }
  return out;
}

/* scripts without the data Jinja writes into them: JSON literals of more than 300 characters are cut out */
function withoutData(code) {
  let out = "", i = 0; const start = /[=(:,\[]\s*(?=[\[{]\s*["{\[])/g; let m;
  while ((start.lastIndex = i, m = start.exec(code))) {
    const a = m.index + m[0].length; let d = 0, j = a, q = false;
    for (; j < code.length; j++) { const c = code[j];
      if (q) { if (c === "\\") j++; else if (c === '"') q = false; } else if (c === '"') q = true; else if (c === "{" || c === "[") d++; else if (c === "}" || c === "]") { if (--d === 0) { j++; break; } } else if (c === "'" || c === "`" || c === ";") { j = -1; break; } }
    let json = false; if (j > a + 300) { try { JSON.parse(code.slice(a, j)); json = true; } catch { /* JavaScript, kept */ } }
    if (json) { out += code.slice(i, a) + "null"; i = j; } else { out += code.slice(i, a + 1); i = a + 1; }
  }
  return out + code.slice(i);
}

/* ── snapshot of a whole site ────────────────────────────────────────────── */
async function snapshot(base) {
  const ch = await openChrome(), site = {};
  try {
    await Promise.all(PAGES.map(async (path) => {
      const { targetId } = await ch.send("Target.createTarget", { url: "about:blank" });
      const { sessionId } = await ch.send("Target.attachToTarget", { targetId, flatten: true });
      await ch.send("Page.enable", {}, sessionId); await ch.send("Runtime.enable", {}, sessionId);
      await ch.send("Emulation.setFocusEmulationEnabled", { enabled: true }, sessionId);          // background tabs keep their timers
      const errors = []; const off = ch.on((m) => { if (m.sessionId === sessionId && m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text); });
      const loaded = new Promise((ok) => { const f = ch.on((m) => { if (m.sessionId === sessionId && m.method === "Page.loadEventFired") { f(); ok(); } }); setTimeout(ok, 30000); });
      await ch.send("Page.navigate", { url: base + path }, sessionId); await loaded;
      const r = await ch.send("Runtime.evaluate", { expression: `(${collect})()`, awaitPromise: true, returnByValue: true }, sessionId);
      if (r.exceptionDetails) throw new Error(path + ": " + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
      const p = JSON.parse(r.result.value); const own = path === "/learn" ? p.code : withoutData(p.code);   // Learn's mind map is written content, not data
      p.string = sentences(own); p.can_say = norm(own); delete p.code; p.errors = errors; off();
      if (!p.ready) throw new Error(path + ": the Allocation Lab did not load, snapshot refused (it would miss content)");
      delete p.ready; site[path] = p;
    }));
  } finally { await ch.close(); }
  return site;
}

/* ── comparison ──────────────────────────────────────────────────────────── */
const decode = (s) => s.replace(/&amp;/g, "&").replace(/&nbsp;/g, " ");
export const norm = (s) => decode(s).toLowerCase().replace(/https:\/\/(preview\.)?sainhe\.(pages\.dev|com)/g, "").replace(/[−–—]/g, "-").replace(/[’‘]/g, "'")
  .replace(/\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b/g, "mon").replace(/[▲▼↑↓]/g, "^")
  .replace(/\d+([.,]\d+)*/g, "#").replace(/[+±-]#/g, "#").replace(/\s+/g, "").replace(/,{2,}/g, ",");         // «, , »: a list of tickers whose names are left out, as long as the day's data make it
/* where an item may legitimately reappear: a button must still be a button, a tooltip may become visible text */
const WHERE = { text: ["text", "control", "tip"], tip: ["tip", "text"], meta: ["meta"], string: ["string", "text", "tip"] };
function index(page) {
  const all = (k) => page[k].map(norm);
  return { hay: Object.fromEntries(Object.entries(WHERE).map(([k, ks]) => [k, ks.map((x) => (x === "control" ? page[x].map((c) => norm(c).replace(/^[a-z-]+:/, "")) : all(x)).join("\u0001")).join("\u0001")])), run: all("text").join(""),
    controls: new Set(page.control.map((c) => norm(c).replace(/^[a-z-]+:/, ""))),
    link: new Set(all("link")), anchor: new Set(page.anchor), say: page.can_say || "" };
}
const has = (ix, kind, item) => { const n = norm(item);
  if (kind === "link") return ix.link.has(n); if (kind === "anchor") return ix.anchor.has(item);
  if (kind === "control") return ix.controls.has(n.replace(/^[a-z-]+:/, ""));
  return ix.hay[kind].includes(n) || (kind !== "meta" && ix.run.includes(n)); };

export function compare(ref, cand, exceptions = []) {
  const ix = Object.fromEntries(Object.entries(cand).map(([p, v]) => [p, index(v)])), lost = [], moved = [];
  const excused = new Set(exceptions.map((e) => [e.page, e.kind, norm(e.item)].join("|")));
  for (const [page, kinds] of Object.entries(ref)) for (const kind of KINDS) for (const item of kinds[kind]) {
    if (ix[page] && has(ix[page], kind, item)) continue;
    if (excused.has([page, kind, norm(item)].join("|"))) continue;
    const other = Object.keys(ix).find((p) => p !== page && has(ix[p], kind, item));
    (other && kind !== "meta" ? moved : lost).push({ page, kind, item, ...(other ? { now_on: other } : {}) });
  }
  for (const e of exceptions) if (e.now && ix[e.page] && !has(ix[e.page], e.kind, e.now) && !ix[e.page].say.includes(norm(e.now))) lost.push({ page: e.page, kind: e.kind, item: "(new wording) " + e.now });
  return { lost, moved };
}
/* states of the day: shown, or still sayable by the scripts */
export function compareVolatile(vol, cand, exceptions = []) {
  const lost = [], excused = new Set(exceptions.map((e) => [e.page, e.kind, norm(e.item)].join("|")));
  for (const [page, items] of Object.entries(vol || {})) { if (!cand[page]) continue; const ix = index(cand[page]);
    for (const { kind, item } of items) if (!has(ix, kind, item) && !ix.say.includes(norm(item)) && !excused.has([page, kind, norm(item)].join("|"))) lost.push({ page, kind, item }); }
  return lost;
}

/* ── local build served like Cloudflare Pages (clean URLs) ───────────────── */
function serve(dir, change = (path, body) => body) {
  const T = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json" };
  const s = createServer((q, r) => { let p = join(dir, decodeURIComponent(new URL(q.url, "http://x").pathname));
    if (!p.startsWith(dir)) { r.writeHead(403); return r.end(); }
    if (existsSync(p) && statSync(p).isDirectory()) p = join(p, "index.html"); if (!existsSync(p) && existsSync(p + ".html")) p += ".html";
    if (!existsSync(p)) { r.writeHead(404); return r.end(); } r.writeHead(200, { "Content-Type": T[extname(p)] || "application/octet-stream" }); const b = readFileSync(p); r.end(/\.(html|js)$/.test(p) ? change(new URL(q.url, "http://x").pathname, b.toString("utf8")) : b); });
  return new Promise((ok) => s.listen(0, "127.0.0.1", () => ok({ url: `http://127.0.0.1:${s.address().port}`, close: () => s.close() })));
}
export async function shoot(where, change) {
  if (/^https?:/.test(where)) return snapshot(where.replace(/\/$/, ""));
  const s = await serve(resolve(where), change); try { return await snapshot(s.url); } finally { s.close(); }
}

/* ── self-test: a guard nobody has seen fail is not a guard ──────────────── */
const DAMAGE = [   // [what, page, find, replace, must be caught]
  ["one word removed from a Learn sentence", "/learn", /(<div class="lrn-panel-row-val">[^<]{30,}? )(\w{5,}) /, "$1", true],
  ["a Lab starting mix removed", "/stock-analysis", /<button class="sa-chip" data-preset="hrp"[\s\S]*?<\/button>/, "", true],
  ["a tooltip emptied", "/stock-analysis", /data-tt="The mix that moved the least[^"]*"/, 'data-tt=""', true],
  ["a sentence removed from a script", "/stock-analysis", /Nothing allocated yet: move a slider[^<']*/, "", true],
  ["an anchor renamed (its links break)", "/stock-analysis", /id="nav-sa-lab"/, 'id="nav-lab-new"', true],
  ["a legal link removed", "/contact", /<a href="https:\/\/www\.cloudflare\.com[^>]*>([^<]*)<\/a>/, "$1", true],
  ["a Dashboard label removed", "/", /Regional splits \(USA, Europe, Asia\) are in/, "", true],
  ["same words, new markup and folded", "/learn", /<div class="lrn-panel-row-val">([^<]{60,}?) ([^<]+)</, '<div class="lrn-panel-row-val" style="display:none"><em>$1</em> <b class="new">$2</b><', false],
];
async function selftest(dir) {
  const ref = await shoot(dir); let bad = 0;
  const run = async ([what, page, find, put, caught]) => {
    let hit = false; const cand = await shoot(dir, (path, body) => { if ((path !== page && !path.startsWith("/js/")) || !find.test(body)) return body; hit = true; return body.replace(find, put); });
    const { lost } = compare(ref, cand), ok = hit && (lost.length > 0) === caught; if (!ok) bad++;
    console.log(`${ok ? "✓" : "✗"} ${what}: ${!hit ? "NOT APPLIED (text not found)" : lost.length ? `caught (${lost.length}) — ${lost[0].item.slice(0, 70)}` : "accepted"}`); };
  for (let i = 0; i < DAMAGE.length; i += 2) await Promise.all(DAMAGE.slice(i, i + 2).map(run));
  console.log(`self-test: ${DAMAGE.length - bad}/${DAMAGE.length}`); process.exitCode = bad ? 1 : 0;
}

/* ── command line ────────────────────────────────────────────────────────── */
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [mode = "check", where] = process.argv.slice(2);
  if (mode === "selftest") await selftest(where || join(HERE, "..", "output"));
  else if (mode === "baseline") {
    const url = where || "https://sainhe.com", older = process.argv.slice(4), site = await shoot(url), past = [];
    for (let i = 0; i < older.length; i += 2) past.push(...await Promise.all(older.slice(i, i + 2).map(shoot)));   // two browsers at a time
    for (const p of Object.values(site)) { delete p.errors; for (const k of KINDS) { const seen = new Set(); p[k] = p[k].filter((x) => { const n = k === "anchor" ? x : norm(x); if (!n || /^[#%.,:;()/|·×+*-]*$/.test(n) || seen.has(n)) return false; seen.add(n); return true; }); } }
    // anchors: only those a link of the site, or the documented deep links, point to
    const targets = new Set(Object.values(site).flatMap((p) => p.link).filter((h) => h.includes("#")).map((h) => h.split("#")[1].replace(/^open-/, "").split("--")[0]));
    for (const p of Object.values(site)) p.anchor = p.anchor.filter((a) => targets.has(a) || /^(nav-|lrn-|learn-|ct-|sa-sec|box-)/.test(a));
    const volatile = {}; let data = 0;
    for (const [path, p] of Object.entries(site)) { volatile[path] = []; const ix = past.map((o) => index(o[path]));
      for (const k of KINDS) p[k] = p[k].filter((item) => { if (ix.every((o) => has(o, k, item)) && !(path === "/" && k === "text" && STATE.test(item))) return true;
        if (p.can_say.includes(norm(item)) && /[a-z]{3}/i.test(item)) volatile[path].push({ kind: k, item }); else { data++; if (process.env.SHOW_DATA) console.log("data  ", path, `[${k}]`, item.slice(0, 120)); }
        return false; }); delete p.can_say; }
    writeFileSync(BASELINE, JSON.stringify({ source: url, taken: new Date().toISOString().slice(0, 10), compared_with: older, pages: site, volatile }, null, 1) + "\n");
    for (const [p, v] of Object.entries(site)) console.log(p.padEnd(16), KINDS.map((k) => `${k} ${v[k].length}`).join(" · "), `· volatile ${volatile[p].length}`);
    console.log(`${data} items dropped as pure data of the day`);
  } else {
    const ref = JSON.parse(readFileSync(BASELINE, "utf8")), exc = existsSync(EXCEPTIONS) ? JSON.parse(readFileSync(EXCEPTIONS, "utf8")) : [];
    const target = where || join(HERE, "..", "output"), cand = await shoot(target), { lost, moved } = compare(ref.pages, cand, exc);
    lost.push(...compareVolatile(ref.volatile, cand, exc));
    const total = Object.values(ref.pages).reduce((s, p) => s + KINDS.reduce((a, k) => a + p[k].length, 0), 0) + Object.values(ref.volatile || {}).reduce((s, v) => s + v.length, 0);
    const errors = Object.entries(cand).flatMap(([p, v]) => v.errors.map((e) => p + " " + e.split("\n")[0]));
    moved.forEach((x) => console.log(`moved  ${x.page} → ${x.now_on}  [${x.kind}] ${x.item.slice(0, 110)}`));
    lost.forEach((x) => console.log(`LOST   ${x.page}  [${x.kind}] ${x.item.slice(0, 160)}`));
    errors.forEach((e) => console.log("JS ERROR  " + e));
    console.log(`\ncontent contract: ${total - lost.length}/${total} items present on ${target} (reference ${ref.source}, ${ref.taken}) · ${moved.length} moved · ${exc.length} agreed exceptions · ${errors.length} script errors`);
    process.exitCode = lost.length || errors.length ? 1 : 0;
  }
}

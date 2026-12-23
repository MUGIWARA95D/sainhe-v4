/*
 * edge/words.js — how a question in plain words is matched with a published id (23 Dec 2026).
 * Whole words only: « RSI » was answered with the yield curve because « inversion » contains the three letters.
 */
export const norm = (s) => String(s ?? "").normalize("NFKD").replace(/[̀-ͯ]/g, "").trim().toLowerCase();
/* « S&P 500 » → « s p 500 », « 10-year », « 10y » and « 10 years » → « 10 year » */
export const plain = (s) => norm(s).replace(/[^a-z0-9]+/g, " ").replace(/\b(\d+) ?(?:y|yr|yrs|years?)\b/g, "$1 year")
  .replace(/\b(\d+) ?(?:m|months?)\b/g, "$1 month").trim();
export const phraseIn = (text, phrase) => !!phrase && (" " + text + " ").includes(" " + phrase + " ");
const FILLER = /\b(what|is|are|the|a|an|of|today|current|currently|latest|level|now|value|price|rate|index|please|show|me|give)\b/g;
export const core = (s) => plain(plain(s).replace(FILLER, " "));

const INDICATORS = {
  "index.^GSPC": ["s p 500", "s p500", "sp500", "sp 500", "spx", "s p", "us stock market", "us stocks"],
  "index.^GSPTSE": ["tsx", "canada stocks", "toronto"],
  "index.^FTSE": ["ftse", "footsie", "uk stocks"],
  "index.^SSMI": ["smi", "swiss market", "swiss stocks"],
  "index.000001.SS": ["shanghai composite", "china stocks"],
  "macro.us_10y": ["us 10 year", "us 10 year yield", "10 year", "10 year yield", "10 year treasury", "10 year treasury yield",
    "us 10 year treasury", "us 10 year treasury yield", "treasury yield", "us treasury yield", "us treasury 10 year"],
  "macro.us_3m": ["us 3 month", "us 3 month yield", "3 month treasury", "3 month bill", "t bill"],
  "macro.bund_10y": ["bund", "german bund", "bund 10 year", "german 10 year", "germany 10 year", "german 10 year yield"],
  "macro.jgb_10y": ["jgb", "japan 10 year", "japan 10 year yield", "japanese 10 year"],
  "macro.uk_10y": ["gilt", "uk gilt", "uk 10 year", "uk 10 year yield"],
  "macro.cgb_10y": ["china 10 year", "china 10 year yield"],
  "macro.us_tips_10y": ["real yield", "us real yield", "tips"],
  "macro.us_breakeven_10y": ["inflation", "us inflation", "breakeven", "expected inflation", "inflation expectations", "breakeven inflation"],
  "macro.yield_curve_10y_3m": ["yield curve", "us yield curve", "term spread"],
  "macro.dxy": ["dollar", "us dollar", "dollar strength"],
  "macro.vix": ["fear", "volatility", "implied volatility", "s p 500 volatility"],
  "macro.cape_us": ["cape", "shiller cape", "shiller pe", "shiller p e", "cyclically adjusted pe"],
  "macro.sp500_pe": ["s p 500 pe", "s p 500 p e", "sp500 pe", "us pe"],
  "macro.erp": ["earnings yield gap", "equity risk premium"],
  "macro.us_m2_yoy": ["m2", "us m2", "money supply", "us money supply", "m2 growth"],
  "macro.eu_m3_yoy": ["m3", "euro m3", "euro area m3", "europe money supply"],
  "macro.china_m2_yoy": ["china m2"], "macro.japan_m2_yoy": ["japan m2"],
  "macro.fed_balance_sheet": ["fed balance sheet", "federal reserve balance sheet", "fed assets"],
  "macro.ecb_balance_sheet": ["ecb balance sheet", "ecb assets"],
  "macro.reverse_repo": ["rrp", "fed reverse repo"], "macro.treasury_general_acct": ["tga", "treasury general account"],
  "macro.hy_oas_us": ["credit spread", "credit spreads", "high yield spread", "junk spread", "us high yield spread"],
};
const ABSENT = {
  gold: { error: "SAINHE publishes no gold price per ounce.", did_you_mean: ["macro.gold_stocks", "macro.copper_gold_ratio"], watchlist: "GLD (SPDR Gold ETF): get_watchlist" },
  bitcoin: { error: "Bitcoin is in the watchlist, not in the indicators.", watchlist: "BTC-USD: get_watchlist" },
  oil: { error: "SAINHE publishes no oil price." },
};

/* → { fact, note } | { near } | { absent } ; `all` = the published facts of market.json */
export function findIndicator(all, asked) {
  const byId = (id) => all.find((x) => norm(x.id) === norm(id));
  const q = norm(asked), short = (s) => ["macro.", "fx.", "index.", "rate."].map((p) => byId(p + s)).find(Boolean);
  const exact = byId(q) || short(q) || short(q.replace(/[\s-]+/g, "_"));
  if (exact) return { fact: exact };
  const legacy = /^[a-z]{3}[ ._]?10y$/.test(q) && byId(`rate.${q.slice(0, 3)}.10y.latest`);
  if (legacy) return { fact: legacy };
  const pair = /^([a-z]{3})\s*[/\s-]?\s*([a-z]{3})(?:=x)?$/.exec(q);
  if (pair && pair[1] !== pair[2] && [pair[1], pair[2]].includes("usd")) {
    const cur = pair[1] === "usd" ? pair[2] : pair[1], f = byId("fx." + cur);
    if (f) return { fact: f, note: `This figure is ${cur.toUpperCase()} for one US dollar${pair[1] === "usd" ? "." : `. ${pair[1].toUpperCase()}/USD, as markets quote it, is 1 divided by it.`}` };
  }
  const forms = [...new Set([plain(asked), core(asked)])].filter(Boolean);
  for (const p of forms) {
    if (ABSENT[p]) return { absent: ABSENT[p] };
    const id = Object.keys(INDICATORS).find((k) => INDICATORS[k].includes(p));
    if (id && byId(id)) return { fact: byId(id), note: `« ${asked} » understood as ${byId(id).label}.` };
  }
  const p = forms.at(-1), words = p ? p.split(" ") : [];
  const near = words.length ? all.filter((x) => words.every((w) => phraseIn(plain(x.label) + " " + plain(x.id), w))) : [];
  if (near.length === 1) return { fact: near[0], note: `« ${asked} » understood as ${near[0].label}.` };
  return { near: near.map((x) => x.id).slice(0, 15) };
}

/* a listed name or ticker: the whole ticker, its part before the dot or the dash, then words of the name */
export function findRows(rows, asked, nameOf = (r) => r.name, tickerOf = (r) => r.ticker) {
  const n = norm(asked), p = plain(asked);
  if (!n) return [];
  const t = rows.filter((r) => norm(tickerOf(r)) === n);
  if (t.length) return t;
  const head = rows.filter((r) => norm(tickerOf(r)).split(/[.-]/)[0] === n);
  if (head.length) return head;
  const whole = rows.filter((r) => phraseIn(plain(nameOf(r)), p));
  return whole.length ? whole : p.length >= 4 ? rows.filter((r) => plain(nameOf(r)).includes(p)) : [];
}

export function scoreTerm(t, asked) {
  const best = (q) => {
    const names = [plain(t.term), plain(t.name), plain(String(t.name).replace(/\([^)]*\)/g, ""))], al = (t.aliases || []).map(plain);
    if (names.includes(q)) return 3;
    if (al.includes(q)) return 2;
    return names.some((n) => phraseIn(n, q)) || al.some((a) => phraseIn(a, q) || (a.length > 3 && phraseIn(q, a))) ? 1 : 0;
  };
  return Math.max(...[plain(asked), core(asked)].filter(Boolean).map(best), 0);
}

/* Markdown page → its sections, then those that hold the words asked */
export function sections(md) {
  const out = []; let cur = null;
  for (const line of String(md).split("\n")) {
    const h = /^(#{1,4})\s+(.*)/.exec(line);
    if (h) { cur = { title: h[2].trim(), level: h[1].length, text: "" }; out.push(cur); } else if (cur) cur.text += line + "\n";
  }
  return out.filter((s) => s.text.trim());
}
export function searchSections(list, asked) {
  const words = core(asked).split(" ").filter((w) => w.length > 1);
  if (!words.length) return [];
  return list.map((s) => {
    const title = plain(s.title), text = plain(s.text), hit = words.filter((w) => phraseIn(title + " " + text, w)).length;
    const n = words.reduce((a, w) => a + Math.min(5, (" " + text + " ").split(" " + w + " ").length - 1), 0);
    return { ...s, score: hit < Math.ceil(words.length / 2) ? 0 : hit * 10 + words.filter((w) => phraseIn(title, w)).length * 15 + n };
  }).filter((s) => s.score > 0).sort((a, b) => b.score - a.score);
}
/* the passage around the first word asked, so that a long section stays readable */
export function passage(text, asked, size = 2500) {
  const t = text.trim(); if (t.length <= size) return t;
  const w = core(asked).split(" ").filter((x) => x.length > 2), low = norm(t);
  const at = Math.min(...w.map((x) => low.indexOf(x)).filter((i) => i >= 0), t.length), from = Math.max(0, Math.min(at - 300, t.length - size));
  return (from ? "… " : "") + t.slice(from, from + size) + (from + size < t.length ? " …" : "");
}

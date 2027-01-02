"""The names a reader can look for in the menu: data/search.json (23 Dec 2026).

Built last, from what the same build has just published: the companies of the deck (decks.json), the sections of the menu
(config.PAGES), the topics and the words explained on Learn and Legal, the boxes of figures of the Dashboard, the indices, sectors and
other companies of its tables. No name is written here
that a page does not show, no figure is copied, and a name whose place is not in the built page is left out, and said in the log.
Read by static/search.js, when the field of the menu is touched. Tests: tests/test_search_index.py, tests_front/test_i7.mjs"""
import html
import json
import re
from pathlib import Path

from config import PAGES
from decks import WHAT
from glossary import GLOSSARY

KINDS = ["Company", "Section", "Indicator", "Market", "Term"]                  # also the order of two names that answer equally well

# word of glossary.py → the place of Learn that explains it: topic, or topic--row. A word Learn does not explain is not listed.
WHERE = {
    "implied_growth": "sa-map--sa-x", "sgr": "sa-map--sa-table", "roic": "sa-method--sa-roic", "wacc": "sa-method--sa-wacc-m", "cost_of_equity": "sa-method--sa-wacc-m",
    "beta": "sa-method--sa-wacc-m", "erp": "sa-method--sa-wacc-m", "earnings_yield_gap": "macro--erp", "risk_free_rate": "sa-map--sa-rf", "epv": "sa-file--sa-four",
    "residual_earnings": "sa-file--sa-four", "consensus": "sa-file--sa-four", "net_debt": "sa-method--sa-netdebt", "minority_interests": "sa-method--sa-netdebt", "fcf_adj": "sa-method--sa-rdcf", "flags": "sa-map--sa-table",
    "n_d": "sa-overview", "n_m": "sa-method--sa-roic", "dma200": "rotation--rot-signals", "mfi": "rotation--rot-signals", "obv": "rotation--rot-signals",
    "momentum_label": "portfolio--pt-score", "breadth": "rotation--rot-breadth", "alpha": "rotation--rot-alpha", "yield_curve": "macro--yc", "hy_oas": "macro--hy", "cape": "macro--val",
    "vix": "macro--vix", "dxy": "macro--dxy", "hrp": "sa-lab--sa-presets", "block_bootstrap": "sa-mc--sa-bootstrap", "turbulence": "sa-crisis--sa-turbulence",
    "volatility": "sa-lab--sa-metrics", "sharpe_ratio": "sa-lab--sa-metrics", "sortino_ratio": "sa-lab--sa-metrics", "max_drawdown": "sa-lab--sa-metrics",
    "correlation": "sa-crisis--sa-turbulence", "inflation": "macro--realrates", "etf": "sectors",
}
ADVICE = {"buy", "sell", "avoid", "watch"}                           # other names of the trend labels: never offered as an answer

# figure of the Dashboard → the words written on its box (id « ind-… » in box_01_macro.html); its name is the one of its card (decks.WHAT)
BOXES = {
    "vix": "Fear Index", "erp": "", "yield_curve_10y_3m": "Yield Curve (10Y − 3M)", "dxy": "DXY",
    "hy_oas_us": "US HY OAS", "hy_oas_eu": "EU HY OAS", "hy_oas_em": "EM HY OAS",
    "us_10y": "USA 10Y Yield", "us_tips_10y": "TIPS 10Y Real Yield", "us_breakeven_10y": "10Y Inflation Breakeven", "bund_10y": "Bund;Europe 10Y Yield",
    "jgb_10y": "JGB 10Y", "cgb_10y": "CGB 10Y",
    "global_cb_trend": "CB Trend", "fed_balance_sheet": "", "ecb_balance_sheet": "", "treasury_general_acct": "Treasury Acct (TGA)", "reverse_repo": "RRP",
    "us_m2_yoy": "M2 YoY", "eu_m3_yoy": "M3 YoY", "japan_m2_yoy": "M2 YoY", "china_m2_yoy": "M2 YoY",
    "sp500_pe": "USA P/E", "pe_eu": "", "pe_jp": "", "pe_cn": "", "pe_em": "EM P/E", "cape_us": "", "copper_price": "", "copper_gold_ratio": "", "gold_stocks": "",
    "jpy_usd": "USD / JPY", "cnh_usd": "CNH;USD / Yuan", "eur_usd": "", "aud_usd": "",
}
NAMES = {"reverse_repo": "Reverse Repo", "pe_em": "Emerging markets P/E", "copper_price": "Copper Price", "gold_stocks": "Gold / S&P 500 Ratio",      # boxes that have no card
         "eur_usd": "EUR/USD", "aud_usd": "AUD/USD"}

text = lambda s: html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s))).strip()


def guides(page: str) -> list[dict]:
    """The topics of a page (Learn, Legal): tab, name, id of the section it stands in, and its rows [(row id or None, label, text)]"""
    names, guide = {}, ""
    for m in re.finditer(r'<div class="section-lbl" id="([^"]+)"|<button[^>]*\blrn-toc-link\b[^>]*data-tab="([^"]+)"[^>]*>(.*?)</button>', page, re.S):
        if m[1]: guide = m[1]; continue
        names[m[2]] = (re.sub(r"^\W+|^\d+\s+", "", text(re.sub(r"</span>", " ", m[3]))), guide)
    out = []
    for part in re.split(r'(?=<div class="lrn-tab-panel" id=")', page)[1:]:
        tab = re.match(r'<div class="lrn-tab-panel" id="lrn-([^"]+)"', part)[1]
        rows = [(i[1] if (i := re.search(r'\bid="lrn-row-([^"]+)"', m[1])) else None, text(m[2]), text(m[3]))
                for m in re.finditer(r'<div class="lrn-panel-row\b([^>]*)>\s*<div class="lrn-panel-row-lbl">(.*?)</div>\s*<div class="lrn-panel-row-val">(.*?)</div>', part, re.S)]
        if tab in names: out.append({"tab": tab, "name": names[tab][0], "guide": names[tab][1], "rows": rows})
    return out


def markets(data: Path, known: set) -> list[tuple]:
    """The rows of the Dashboard's tables that have neither a company file nor a box of their own: (section, id of the row, name, ticker)"""
    def rows(name, key):
        f = data / f"{name}.json"
        return (json.loads(f.read_text(encoding="utf-8")).get("data") or {}).get(key) or [] if f.exists() else []
    slug = lambda s: re.sub(r"[^a-z0-9]+", "-", s.lower())          # SAINHE_FMT.rowId writes the same id on the row
    found = [("nav-indices", x) for r in dict(rows("indices", "par_region") or {}).values() for x in r] + [("nav-sectors", x) for x in rows("sectors", "secteurs")] + [("nav-portfolio", x) for x in rows("portfolio", "tickers")]
    return [(where, "row-" + where[4:] + "-" + slug(x["nom"]), x["nom"], x.get("ticker") or "") for where, x in found if x.get("nom") and x["nom"] not in known and (x.get("ticker") or "-") not in known]


def build(out: Path) -> dict:
    out = Path(out); items, lost = [], []
    pages = [re.sub(r"<!--.*?-->", "", (out / p["output"]).read_text(encoding="utf-8"), flags=re.S) for p in PAGES]
    ids = [set(re.findall(r'\bid="([^"]+)"', h)) for h in pages]

    def add(kind, page, name, target, words=(), where=None, there=True):
        """there: is the place in the page as built?"""
        if not there: return lost.append(name)
        items.append([KINDS.index(kind), page, name, target, ";".join(w for w in dict.fromkeys(words) if w and w.lower() != name.lower()), *([where] if where else [])])

    for c in json.loads((out / "data" / "decks.json").read_text(encoding="utf-8"))["companies"]:
        add("Company", 1, c["n"], "file=" + c["t"], [c["t"]], there="nav-sa-file" in ids[1])
    for i, p in enumerate(PAGES):
        add("Section", i, p["title"] or "Dashboard", "", ["Get in Touch"] if p["id"] == "contact" else [], "whole page")
        for l in p["nav"]: add("Section", i, l["label"], l["href"][1:], there=l["href"][1:] in ids[i])
    for k, words in BOXES.items():
        add("Indicator", 0, NAMES.get(k) or WHAT[k][0], "ind-" + k, words.split(";"), there=f'"ind-{k}"' in pages[0])
    label = {l["href"][1:]: l["label"] for l in PAGES[0]["nav"]}
    for where, row, name, ticker in markets(out / "data", {x[2] for x in items if x[0] == 2} | {x[4] for x in items if x[0] == 0}):
        add("Market", 0, name, row, [ticker], label[where], where in ids[0])

    topics = {i: guides(pages[i]) for i, p in enumerate(PAGES) if p["id"] in ("learn", "contact")}
    learn = next(i for i, p in enumerate(PAGES) if p["id"] == "learn")
    labels = [l for t in topics.values() for g in t for l in {l for _, l, _ in g["rows"]}]         # « What it is », « Example »: the title of many rows names none
    places = {g["tab"]: None for g in topics[learn]} | {f'{g["tab"]}--{r}': l for g in topics[learn] for r, l, _ in g["rows"] if r}
    for i, t in topics.items():
        guide = {l["href"][1:]: l["label"] for l in PAGES[i]["nav"]}
        for g in t:
            name = f'{guide[g["guide"]]} overview' if g["name"] == "Overview" else g["name"]
            add("Section", i, name, ("open-lrn-" if i == learn else "lrn-") + g["tab"], [l for r, l, _ in g["rows"] if not r and labels.count(l) == 1])
    named = set()
    for x in GLOSSARY:
        to = WHERE.get(x["term"])
        if not to: continue
        first = [] if to in named else [places.get(to)]              # the title of the row is a second name of the first word it explains
        named.add(to); add("Term", learn, x["name"], "open-lrn-" + to, [*first, *(a for a in x["aliases"] if a not in ADVICE)], there=to in places)
    for g in topics[learn]:
        for r, l, t in g["rows"]:
            short = re.findall(r"\b([A-Z]{3,5}) \(", t) if r == "sa-short" else []      # « Short names in full »: found by each of them
            if r and f'{g["tab"]}--{r}' not in named: add("Term", learn, l, f'open-lrn-{g["tab"]}--{r}', short, g["name"])
    (out / "data" / "search.json").write_text(json.dumps({"kinds": KINDS, "pages": [[p["path"], p["title"] or "Dashboard"] for p in PAGES], "items": items},
                                                         ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return {**{k: sum(KINDS[x[0]] == k for x in items) for k in KINDS}, "left out": lost}

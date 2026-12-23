"""The names of the menu's search: true ones, each with its place.   py tests/test_search_index.py
The pages of the build are read in tests_front/test_i7.mjs; here, the rules: what is kept, what is left out, and that a word of the
glossary leads to a row of Learn that speaks of it."""
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import search_index
from config import PAGES
from decks import WHAT
from glossary import GLOSSARY

fails = n = 0


def check(name, got, want):
    global fails, n
    ok = got == want; fails += not ok; n += 1
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


# 1. the word and its place, in the templates of Learn
page = "".join((ROOT / "templates" / p).read_text(encoding="utf-8") for p in ("learn.html", "partials/learn/_topics_dashboard.html", "partials/learn/_topics_stock.html"))
rows = {g["tab"] + (f"--{r}" if r else ""): (l + " " + t).lower() for g in search_index.guides(page) for r, l, t in [(None, "", " ".join(x[1] + " " + x[2] for x in g["rows"])), *[x for x in g["rows"] if x[0]]]}
words = {x["term"]: [re.sub(r"\s*\(.*?\)", "", x["name"]).lower(), *re.findall(r"\(([^)]*)\)", x["name"].lower()), *(a.lower() for a in x["aliases"])] for x in GLOSSARY}
words["residual_earnings"].append("residual earnings:"); words["consensus"].append("analyst median:")      # the names the row uses
check("every word named here is in the glossary", sorted(set(search_index.WHERE) - set(words)), [])
check("every place exists on Learn", sorted(set(search_index.WHERE.values()) - set(rows)), [])
check("and speaks of the word", [k for k, to in search_index.WHERE.items() if not any(w in rows.get(to, "") for w in words[k])], [])
check("words of the glossary that Learn does not explain", sorted(set(words) - set(search_index.WHERE)), ["as_of", "dupont", "fraction", "golden_cross", "home_listing", "market_cap", "stale_financials"])
check("a figure has the name of its card, or its own", sorted(k for k in search_index.BOXES if k not in WHAT and k not in search_index.NAMES), [])

# 2. a small build: what is missing in the page is left out, and said
ROW = '<div class="lrn-panel-row"{}><div class="lrn-panel-row-lbl">{}</div><div class="lrn-panel-row-val">{}</div></div>'
TOPIC = '<div class="lrn-tab-panel" id="lrn-{}">{}</div>'
LEARN = ('<div class="section-lbl" id="learn-dashboard"></div><button class="lrn-toc-link lrn-toc-overview" data-tab="overview"><span class="lrn-toc-num">↳</span> Overview</button>'
         '<button class="lrn-toc-link" data-tab="macro"><span class="lrn-toc-num">01</span> Macro &amp; rates</button>'
         + TOPIC.format("overview", ROW.format("", "What it is", "x") + ROW.format("", "Ticker tape", "x"))
         + TOPIC.format("macro", ROW.format("", "What it is", "x") + ROW.format(' id="lrn-row-vix"', "VIX — Fear Index", "The VIX") + ROW.format(' id="lrn-row-fx"', "FX Rate", "x"))
         + '<!-- <div id="learn-mindmap"></div> -->')
with tempfile.TemporaryDirectory() as d:
    out = Path(d); (out / "data").mkdir()
    for p in PAGES: (out / p["output"]).write_text("<p></p>", encoding="utf-8")
    (out / "index.html").write_text('<h2 id="nav-macro"></h2><h2 id="nav-indices"></h2><h2 id="nav-portfolio"></h2><script>addCard("ind-vix")</script>', encoding="utf-8"); (out / "learn.html").write_text(LEARN, encoding="utf-8")
    (out / "stock-analysis.html").write_text('<div id="nav-sa-file"></div>', encoding="utf-8")
    (out / "data/indices.json").write_text(json.dumps({"data": {"par_region": {"EU": [{"ticker": "^FCHI", "nom": "CAC 40"}, {"ticker": "^VIX", "nom": "VIX"}]}}}), encoding="utf-8")
    (out / "data/portfolio.json").write_text(json.dumps({"data": {"tickers": [{"ticker": "NESN.SW", "nom": "Nestlé"}, {"ticker": "LMT", "nom": "Lockheed Martin"}]}}), encoding="utf-8")
    (out / "data/decks.json").write_text(json.dumps({"companies": [{"t": "NESN.SW", "n": "Nestlé"}]}), encoding="utf-8")
    info = search_index.build(out); d1 = json.loads((out / "data/search.json").read_text(encoding="utf-8")); got = [[d1["kinds"][x[0]], *x[1:]] for x in d1["items"]]
    (out / "stock-analysis.html").write_text("<p>Coming soon</p>", encoding="utf-8"); search_index.build(out); closed = json.loads((out / "data/search.json").read_text(encoding="utf-8"))["items"]
check("the company, with its ticker", [x for x in got if x[0] == "Company"], [["Company", 1, "Nestlé", "file=NESN.SW", "NESN.SW"]])
check("a section only if the page has it, a note does not count", [x[2] for x in got if x[0] == "Section" and x[3] and "lrn-" not in x[3]], ["Macro", "Indices", "Portfolio", "Company file", "Dashboard"])
check("a row of a table, unless it has its own box or company file", [x[2:] for x in got if x[0] == "Market"], [["CAC 40", "row-indices-cac-40", "^FCHI", "Indices"], ["Lockheed Martin", "row-portfolio-lockheed-martin", "LMT", "Portfolio"]])
check("the box that is drawn, not the others", [x[2:4] for x in got if x[0] == "Indicator"], [["VIX", "ind-vix"]])
check("a topic, with the titles that are its own", [x[2:5] for x in got if "open-lrn" in x[3] and "--" not in x[3] and x[0] == "Section"], [["Dashboard overview", "open-lrn-overview", "Ticker tape"], ["Macro & rates", "open-lrn-macro", ""]])
check("the word, then the rows no word leads to", [x[2:4] for x in got if x[0] == "Term"], [["VIX", "open-lrn-macro--vix"], ["FX Rate", "open-lrn-macro--fx"]])
check("what is left out is said", "The route" in info["left out"] and "Shiller CAPE" in info["left out"], True)
check("no company while Stock Analysis is closed", [x for x in closed if x[0] == 0], [])
check("no word of advice", [x for x in got if re.search(r"\b(buy|sell|avoid|watch)\b", " ".join(map(str, x)), re.I)], [])
print(f"search index: {n - fails}/{n}"); sys.exit(1 if fails else 0)

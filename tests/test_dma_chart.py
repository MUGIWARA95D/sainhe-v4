"""dma_chart.py: the curve of the opened row in Portfolio is the average of the closes on record, nothing else. No network.   PYTHONPATH=. py tests/test_dma_chart.py"""
import json, math, random, sqlite3, sys, tempfile
from datetime import date, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import dma_chart
from config import DMA_CHART_SESSIONS, DMA_LONG
from scripts.calc import calc_dma, load_prices
bad = 0
def ok(c, n, why=""):
    global bad; bad += not c; print("✓" if c else "✗", n, "" if c else f"→ {why}")
con = sqlite3.connect(":memory:"); con.execute("CREATE TABLE prices (ticker, date, open, high, low, close, adj_close, volume, UNIQUE(ticker, date))")
def put(t, n, hole=None):
    r, p, d, out = random.Random(t), 100.0, date(2024, 1, 1), []
    while len(out) < n:
        if d.weekday() < 5:
            p *= math.exp(r.gauss(0, .01)); out.append((d.isoformat(), None if len(out) == hole else p))
        d += timedelta(days=1)
    con.executemany("INSERT INTO prices VALUES (?,?,1,1,1,?,?,1)", [(t, d, None if x is None else x * 1.1, x) for d, x in out]); return out      # close apart from adj_close: the average is that of adj_close
def plain(rows, i): return math.fsum(x for _, x in rows[i - DMA_LONG + 1:i + 1]) / DMA_LONG       # no pandas: a sum and a division
L, S, H = put("LONG", 600), put("SHORT", DMA_LONG - 1), put("HOLE", 600, hole=580); put("EDGE", DMA_LONG)
d = dma_chart.line(con, "LONG", None); k = len(L) - DMA_CHART_SESSIONS
ok(len(d["close"]) == len(d["dma"]) == len(d["dates"]) == DMA_CHART_SESSIONS and d["dates"] == [x for x, _ in L[k:]], "one year of sessions, each with its own day")
ok(all(abs(a - plain(L, k + i)) < 1e-4 for i, a in enumerate(d["dma"])), "every point is the sum of the 200 last closes divided by 200")
ok(all(abs(c - L[k + i][1]) < 1e-4 for i, c in enumerate(d["close"])), "every price is a close on record, adjusted")
ok(abs(d["dma"][-1] - calc_dma(load_prices(con, "LONG"))[1]) < 1e-4, "the last point is the DMA200 of the table")
cut = dma_chart.line(con, "LONG", L[-4][0]); ok(cut["dates"][-1] == L[-4][0] and abs(cut["dma"][-1] - plain(L, 596)) < 1e-4 and cut["n"] == 597, "the curve stops on the day of the price shown, later closes do not count", cut["dates"][-1])
s = dma_chart.line(con, "SHORT", None); ok(s["n"] == DMA_LONG - 1 and len(s["close"]) == DMA_LONG - 1 and set(s["dma"]) == {None}, "199 closes: the price is drawn, no average of fewer days")
e = dma_chart.line(con, "EDGE", None); ok(e["dma"][-1] is not None and set(e["dma"][:-1]) == {None}, "200 closes: one average, on the last day")
h = dma_chart.line(con, "HOLE", None); i = h["dates"].index(H[580][0]); ok(h["close"][i] is None and h["dma"][i] is None and h["dma"][i - 1] is not None, "a missing close stays empty, and no average is worked out over it")
ok(dma_chart.line(con, "NONE", None) == {"dates": [], "close": [], "dma": [], "n": 0}, "no close: an empty file, not an error")
with tempfile.TemporaryDirectory() as tmp:
    old = Path(tmp) / "data/dma200/GONE.json"; old.parent.mkdir(parents=True); old.write_text("{}")
    dma_chart.write(Path(tmp), con, [{"ticker": "LONG", "native_devise": "EUR", "price_date": None}, {"ticker": "GAZP", "native_devise": "RUB", "price_date": None}]); f = {p.stem: json.loads(p.read_text()) for p in old.parent.glob("*.json")}
    ok(set(f) == {"LONG", "GAZP"} and f["LONG"]["currency"] == "EUR" and f["LONG"]["window"] == DMA_LONG, "one file per company of the day, with its currency; a company taken out leaves none", list(f))
    ok(f["LONG"]["adjusted"] and not f["GAZP"]["adjusted"], "« adjusted » is not said of Moscow's bare closes")
put("^GSPC", 260); put("^TNX", 260); IDX = dma_chart.indices({"USA": [{"ticker": "^GSPC", "nom": "S&P 500", "native_devise": "USD", "price_date": None}, {"ticker": "^TNX", "nom": "US 10Y", "native_devise": "USD", "price_date": None}]})
with tempfile.TemporaryDirectory() as tmp:
    dma_chart.write(Path(tmp), con, IDX); f = {p.stem: json.loads(p.read_text()) for p in Path(tmp).glob("data/dma200/*.json")}
    ok(set(f) == {"GSPC", "TNX"} and [f[k]["unit"] for k in ("GSPC", "TNX")] == ["Points", "Percent"] and not f["GSPC"]["adjusted"] and f["GSPC"]["name"] == "S&P 500", "indices: levels in points, rates in percent, no ^ in the address, « adjusted » not said", f.keys())
    try: dma_chart.write(Path(tmp), con, IDX + [IDX[0] | {"ticker": "GSPC"}]); ok(False, "two lines with the same address: refused")
    except FileExistsError: ok(True, "two lines with the same address: refused")
from config import INDICES, WATCHLIST
names = [t.replace("^", "") for t in [*INDICES, *WATCHLIST]]; ok(len(set(names)) == len(names), "the lists of the site: no two lines share an address"); ok(dma_chart.RATES <= set(INDICES), "the two rates are in the list of indices")
page = (ROOT / "templates/partials/learn/_topics_dashboard.html").read_text(encoding="utf-8"); k = page.index("The 4 regions"); lesson = page[k:page.index("lrn-panel-row-lbl", k)]      # 2 Jan 2027: it named five indices that are not in the table
ok(not [v["nom"] for v in INDICES.values() if v["nom"].replace("&", "&amp;") not in lesson] and len(INDICES) == 15 and "fifteen" in lesson, "Learn names the fifteen lines of the table", [v["nom"] for v in INDICES.values() if v["nom"].replace("&", "&amp;") not in lesson])
ok(not [x for x in ("Nasdaq", "Dow Jones", "Euro Stoxx", "CSI 300", "MSCI World") if x in lesson], "Learn names no index the table does not have")
print("dma chart:", "all good" if not bad else f"{bad} to fix"); sys.exit(1 if bad else 0)

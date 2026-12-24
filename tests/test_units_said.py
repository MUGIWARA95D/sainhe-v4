"""What the site says of a unit or a source is what the code computes or reads.   python tests/test_units_said.py

Audit of 24 Dec 2026: the text tables said « returns in local terms » when calc.py converts them to dollars (CAC 40 over a year:
-6.6 % in dollars, +3.1 % in euros); the gold ratio read ten GLD shares for an ounce (8 % too low); two sources of the Macro box
were wrong, and its yen and yuan pairs were written upside down."""
import json, re, sqlite3, sys, tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import pandas as pd
import ai_layer, calc, facts
import fetch_macro_liquidity as liq
from boxes import box_02_indices, box_04_sectors, box_06_portfolio
from render_html import _envelope
from scripts import db_init

fails = n = 0


def check(name, ok, detail=""):
    global fails, n
    fails += not ok; n += 1
    print("✓" if ok else "✗", name, "" if ok else detail)


# ── returns: a euro index that stands still while the euro gains 10 % in the last days ──
with tempfile.TemporaryDirectory() as d:
    db = Path(d) / "x.db"; con = sqlite3.connect(db); con.executescript(db_init.DDL)
    days = [(date.today() - timedelta(days=i)).isoformat() for i in range(420, 0, -1)]
    for t, kind in (("^FCHI", "index"), ("SAF.PA", "watchlist")):
        con.execute("INSERT INTO ticker_info (ticker, nom, type, region, secteur, devise) VALUES (?,?,?,'EU','Energy','EUR')", (t, t, kind))
        con.executemany("INSERT INTO prices (ticker, date, close) VALUES (?,?,100)", [(t, x) for x in days])
    con.executemany("INSERT INTO fx_daily (pair, date, rate) VALUES ('USD_EUR', ?, ?)", [(x, 1.0 if x < days[-5] else 1 / 1.1) for x in days])
    con.commit(); calc.DB_PATH = str(db); calc.main()
    out = Path(d) / "data"; out.mkdir()
    for name, box in (("indices", box_02_indices), ("portfolio", box_06_portfolio), ("sectors", box_04_sectors)):
        (out / f"{name}.json").write_text(json.dumps(_envelope(name, box.render(con)["data"], {}, f"{date.today()} 10:00 UTC")), encoding="utf-8")
    con.close()
    x = json.loads((out / "indices.json").read_text(encoding="utf-8"))["data"]["par_region"]["EU"][0]
    check("the calculation: the day in the index's own currency, the month and the year in dollars", (x["chg_pct"], round(x["ret_1m"], 3), round(x["ret_1y"], 3)) == (0, .1, .1), str(x))
    notes = {t.caption: t.note for t in ai_layer.dashboard_tables(out)[1]}
    facts.build(Path(d), f"{date.today()} 10:00 UTC", False, [])
    said = {f: json.loads((out / "facts" / f"{f}.json").read_text(encoding="utf-8")) for f in ("market", "watchlist", "sectors")}
for name in ("Global indices", "Sectors, world (sector ETFs)", "Watchlist"):
    check(f"text table « {name} »: longer returns said in US dollars", "in US dollars" in notes.get(name, "") and "local" not in notes.get(name, ""), notes.get(name))
for name, x in (("an index", said["market"]["indices"][0]), ("the watchlist", said["watchlist"]), ("the sectors", said["sectors"])):
    check(f"API and MCP, {name}: the currency of the returns is given", "US dollars" in (x.get("returns_currency") or ""), x.get("returns_currency"))
passed = said["watchlist"]["note"], said["sectors"]["source"]          # the fields that edge/core.js hands over
check("the API and MCP answers carry it too (watchlist, sectors)", all("US dollars" in x for x in passed), passed)


# ── gold: the price of an ounce, on the last day both have ──
class Ticker:
    closes = {"GC=F": [("2026-12-23", 3618.6), ("2026-12-24", 3662.9)], "^GSPC": [("2026-12-22", 7318.07), ("2026-12-23", 7378.44)], "GLD": [("2026-12-23", 331.31)]}
    def __init__(self, t): self.t = t; self.fast_info = type("F", (), {"last_price": self.closes[t][-1][1]})
    def history(self, **k): r = self.closes[self.t]; return pd.DataFrame({"Close": [c for _, c in r]}, index=pd.DatetimeIndex([x for x, _ in r]).tz_localize("America/New_York"))


liq.yf.Ticker, liq.time.sleep = Ticker, lambda s: None
got = liq._gold_stocks_ratio()
check("gold / S&P 500: an ounce over the index, same day for both (3618.60 / 7378.44)", got == 0.4904, got)
Ticker.closes = {**Ticker.closes, "GC=F": [("2026-12-20", 3600.0)]}
check("gold / S&P 500: no common day, no figure", liq._gold_stocks_ratio() is None)
check("gold / S&P 500: the source given is the one read", "GC=F" in facts.MACRO["gold_stocks"][1] and "GLD" not in facts.MACRO["gold_stocks"][1], facts.MACRO["gold_stocks"][1])

# ── the Macro box: its sources and its pairs ──
box = (ROOT / "templates/partials/boxes/box_01_macro.html").read_text(encoding="utf-8")
src = lambda k: re.search(rf'id:"ind-{k}".*?src:(.*?), *(?:why|learn):', box)[1]
check("China 10-year: ChinaBond, as in the API", "ChinaBond" in src("cgb_10y") and "FRED" not in src("cgb_10y"), src("cgb_10y"))
check("Japan M2: Bank of Japan, as in the API", "Bank of Japan" in src("japan_m2_yoy") and "FRED" not in src("japan_m2_yoy"), src("japan_m2_yoy"))
upside = re.compile(r"(?:JPY|CNH|Yuan) ?/ ?USD|(?:JPY|CNH)USD=X")
files = [ROOT / "search_index.py", *ROOT.glob("boxes/*.py"), *ROOT.glob("templates/**/*.html")]
bad = [f"{f.name}: {m[0]}" for f in files for m in upside.finditer(f.read_text(encoding="utf-8"))]
check("yen and yuan per dollar are written USD/JPY and USD/CNH everywhere", not bad, bad)
print(f"units said: {n - fails}/{n}")
sys.exit(1 if fails else 0)

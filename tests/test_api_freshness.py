"""A dataset is as old as its data, not as its last build.   python tests/test_api_freshness.py

22 Dec 2026: sectors, watchlist and market carried the hour of the build as as_of, so /api/freshness and the MCP answered
"stale: false" for as long as builds went on, even with a dead fetch (prices stood still from 10 to 14 Dec)."""
import json
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import decks
import facts
from boxes import box_01_macro, box_02_indices, box_04_sectors, box_06_portfolio
from config import SECTOR_TICKERS
from render_html import _build_macro_dataset, _envelope
from scripts import db_init

NOW = datetime(2026, 12, 22, 17, 56, tzinfo=timezone.utc)
BUILD, BUILD_TXT = NOW.strftime("%Y-%m-%dT%H:%M:%SZ"), NOW.strftime("%Y-%m-%d %H:%M UTC")
ETF = SECTOR_TICKERS["Tech & Semis"]["USA"]
day = lambda n: (NOW - timedelta(days=n)).strftime("%Y-%m-%d")
fails = n = 0


def check(name, got, want):
    global fails, n
    ok = got == want; fails += not ok; n += 1
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


def stale(d):
    """edge/core.js: a plain date counts to the end of that day, an unknown date is stale."""
    if not d["as_of"]:
        return True
    t = datetime.fromisoformat((d["as_of"] + "T23:59:59Z" if len(d["as_of"]) == 10 else d["as_of"]).replace("Z", "+00:00"))
    return (NOW - t).total_seconds() / 3600 > d["stale_after_hours"]


def built(close, read, gazp="2026-11-20", pe=22.19):
    """A build of today, on closes of the day `close` and sources read at `read`, through the site's own code."""
    con = sqlite3.connect(":memory:"); con.executescript(db_init.DDL)
    try: con.execute("ALTER TABLE fx_rates ADD COLUMN source TEXT")
    except sqlite3.OperationalError: pass
    for t, kind, d in ((ETF, "etf_sector", close), ("KO", "watchlist", close), ("GAZP", "watchlist", gazp), ("^GSPC", "index", close), ("^VIX", "index", close)):
        con.execute("INSERT INTO ticker_info (ticker, nom, type, region, secteur, devise) VALUES (?,?,?,'USA','Energy','USD')", (t, t, kind))
        con.execute("INSERT INTO prices (ticker, date, close) VALUES (?,?,100)", (t, d))
        con.execute("INSERT INTO snapshot (ticker, close, ret_3m, ts_update) VALUES (?,100,0.1,?)", (t, BUILD))
    con.execute("INSERT INTO macro_bandeau (ts, vix, us10y, sp500_pe) VALUES (?,17,5.01,?)", (BUILD, pe))
    con.execute("INSERT INTO macro_liquidity (date, ts, pe_eu) VALUES (?,?,15.7)", (read[:10], read))
    con.execute("INSERT INTO app_state VALUES ('sp500_pe', '22.19', ?)", (read,))
    with tempfile.TemporaryDirectory() as d:
        data = Path(d) / "data"; data.mkdir()
        put = lambda f, o: (data / f"{f}.json").write_text(json.dumps(o), encoding="utf-8")
        put("macro", _build_macro_dataset(box_01_macro.render(con)["data"], BUILD))
        for f, box in (("indices", box_02_indices), ("sectors", box_04_sectors), ("portfolio", box_06_portfolio)):
            put(f, _envelope(f, box.render(con)["data"], {}, BUILD_TXT))
        facts.build(Path(d), BUILD_TXT, False, [("USD_EUR", 0.87, read, "ECB"), ("USD_SAR", 3.75, BUILD, None)])
        decks.build(Path(d))
        load = lambda f: json.loads((data / f).read_text(encoding="utf-8"))
        files = {k: load(f"facts/{k}.json") for k in ("market", "sectors", "watchlist")}
        return load("facts/manifest.json")["datasets"], files, load("decks.json")


D, F, deck = built(day(10), day(10) + "T21:04:00Z")
for k in ("sectors", "watchlist", "market"):
    check(f"{k}: closes and readings 10 days old, build of today → stale", stale(D[k]), True)
    check(f"{k}: the file and the manifest give the same date", F[k]["as_of"], D[k]["as_of"])
D, F, deck = built(day(1), day(1) + "T21:04:00Z")
for k in ("sectors", "watchlist", "market"):
    check(f"{k}: yesterday's closes → not stale", stale(D[k]), False)
check("sectors, watchlist: dated by their closes", [D[k]["as_of"] for k in ("sectors", "watchlist")], [day(1)] * 2)
check("market: dated by its slowest fetch", D["market"]["as_of"], day(1) + "T21:04:00Z")
check("the sector cards of the pages show the day of their closes, not of the build", deck["sectors_as_of"], day(1))
D, F, deck = built(day(10), BUILD)
check("market: exchange rates read today do not hide closes 10 days old", (D["market"]["as_of"], stale(D["market"])), (day(10), True))
D, F, deck = built(day(1), day(10) + "T21:04:00Z")
check("market: fresh closes do not hide readings 10 days old", stale(D["market"]), True)
check("one coin, or one fresh market in three, does not hide the others", (facts._reached([day(0)] + [day(10)] * 27), facts._reached([day(1)] * 5 + [day(10)] * 10)), (day(10), day(10)))
check("a holiday in one region does not make the set old", facts._reached([day(1)] * 6 + [day(4)] * 9), day(1))
check("no date at all: unknown", facts._reached([None]), None)
D, F, deck = built(day(10), day(10) + "T21:04:00Z", gazp=day(0))
check("GAZP, another source, never makes the watchlist fresh", (D["watchlist"]["as_of"], stale(D["watchlist"])), (day(10), True))
print(f"freshness of the API: {n - fails}/{n}"); sys.exit(1 if fails else 0)

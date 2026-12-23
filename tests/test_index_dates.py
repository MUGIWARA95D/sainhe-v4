"""An index or a watchlist line names the two days its day change compares.   python tests/test_index_dates.py

Follows test_sector_dates.py (22 Dec 2026). With a session missing at the source, two sessions passed for one day in the indices
box and in the watchlist. The figures come from the table snapshot and the days from the table prices: when the calculation did not
run after a fetch, or failed, the days must stay those of the close that is shown, not those of a newer close nobody computed."""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import ai_layer
import facts
from boxes import box_02_indices, box_06_portfolio
from boxes._base import last_two_days
from render_html import _envelope
from scripts import db_init

BUILD = "2026-12-22 18:51 UTC"
WEEKEND, HOLE = [("2026-12-17", 99), ("2026-12-18", 100), ("2026-12-21", 101)], [("2026-12-16", 35.445), ("2026-12-17", 36.195), ("2026-12-21", 37.025)]
BEHIND = [("2026-12-17", 50), ("2026-12-18", 51), ("2026-12-21", 52), ("2026-12-22", 60)]            # 22 Dec was fetched, not computed
# ticker → (kind, currency, closes, how many of them the calculation had read)
LINES = {"^GSPC": ("index", "USD", WEEKEND, 3), "^GDAXI": ("index", "EUR", HOLE, 3), "^HSI": ("index", "HKD", BEHIND, 3),
         "^FTSE": ("index", "GBP", WEEKEND, None),                                                    # the history was rewritten: its close is no longer in it
         "KO": ("watchlist", "USD", WEEKEND, 3), "SAF.PA": ("watchlist", "EUR", HOLE, 3), "NESN.SW": ("watchlist", "CHF", BEHIND, 3),
         "ANT": ("watchlist", "USD", WEEKEND[-1:], 1), "GAZP": ("watchlist", "RUB", [("2026-11-19", 120), ("2026-11-20", 121)], 2)}
fails = n = 0


def check(name, got, want):
    global fails, n
    ok = got == want; fails += not ok; n += 1
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


con = sqlite3.connect(":memory:"); con.executescript(db_init.DDL)
for t, (kind, cur, rows, k) in LINES.items():
    con.execute("INSERT INTO ticker_info (ticker, nom, type, region, secteur, devise) VALUES (?,?,?,'USA','Energy',?)", (t, t, kind, cur))
    con.executemany("INSERT INTO prices (ticker, date, close) VALUES (?,?,?)", [(t, d, c) for d, c in rows])
    seen = [c for _, c in rows[:k]] if k else [70, 77]
    con.execute("INSERT INTO snapshot (ticker, close, chg_pct, ret_3m, ts_update) VALUES (?,?,?,0.1,'2026-12-22T18:51:00Z')", (t, seen[-1], seen[-1] / seen[-2] - 1 if len(seen) > 1 else None))
ind, port = box_02_indices.render(con)["data"], box_06_portfolio.render(con)["data"]
with tempfile.TemporaryDirectory() as d:
    data = Path(d) / "data"; data.mkdir()
    for f, x in (("indices", ind), ("portfolio", port)):
        (data / f"{f}.json").write_text(json.dumps(_envelope(f, x, {}, BUILD)), encoding="utf-8")
    facts.build(Path(d), BUILD, False, [])
    load = lambda f: json.loads((data / "facts" / f"{f}.json").read_text(encoding="utf-8"))
    market, watch = load("market"), load("watchlist")
    tables = {t.caption: [dict(zip(t.headers, r)) for r in t.rows] for t in ai_layer.dashboard_tables(data)[1]}

box = {x["ticker"]: x for x in [i for r in ind["par_region"].values() for i in r] + port["tickers"]}
check("the box: a week-end, a hole, a calculation that is behind, a history rewritten, one close only", {t: x.get("change_days") for t, x in box.items() if t != "GAZP"},
      {"^GSPC": "18 → 21 Dec", "^GDAXI": "17 → 21 Dec", "^HSI": "18 → 21 Dec", "^FTSE": None, "KO": "18 → 21 Dec", "SAF.PA": "17 → 21 Dec", "NESN.SW": "18 → 21 Dec", "ANT": None})
check("the close is dated by its own session", {t: x["price_date"] for t, x in box.items()},
      {"^GSPC": "2026-12-21", "^GDAXI": "2026-12-21", "^HSI": "2026-12-21", "^FTSE": None, "KO": "2026-12-21", "SAF.PA": "2026-12-21", "NESN.SW": "2026-12-21", "ANT": "2026-12-21", "GAZP": "2026-11-20"})
check("the JSON: the day before the last close", {t: box[t].get("previous_price_date") for t in ("^GSPC", "^GDAXI", "KO", "SAF.PA", "ANT")},
      {"^GSPC": "2026-12-18", "^GDAXI": "2026-12-17", "KO": "2026-12-18", "SAF.PA": "2026-12-17", "ANT": None})
check("the change does not move", (round(box["^GDAXI"]["chg_pct"], 4), round(box["SAF.PA"]["chg_pct"], 4), box["KO"]["chg_pct"]), (0.0229, 0.0229, 101 / 100 - 1))
idx = {f["id"][6:]: f for f in market["indices"]}
check("API and MCP, index: the two days beside the change", {t: (f["observation_date"], f.get("previous_close_date")) for t, f in idx.items()},
      {"^GSPC": ("2026-12-21", "2026-12-18"), "^GDAXI": ("2026-12-21", "2026-12-17"), "^HSI": ("2026-12-21", "2026-12-18"), "^FTSE": (None, None)})
check("API: a close of unknown day is not dated by the hour of the calculation", idx["^FTSE"]["as_of"], None)
rows = {r["ticker"]: r for r in watch["rows"]}
check("API and MCP, watchlist: the two days beside the change", {t: (r.get("close_date"), r.get("previous_close_date")) for t, r in rows.items()},
      {"KO": ("2026-12-21", "2026-12-18"), "SAF.PA": ("2026-12-21", "2026-12-17"), "NESN.SW": ("2026-12-21", "2026-12-18"), "ANT": ("2026-12-21", None), "GAZP": ("2026-11-20", "2026-11-19")})
text = {r["Ticker"]: (r["Day"], r.get("Closes compared")) for c in ("Global indices", "Watchlist") for r in tables[c]}
check("text tables: the two days beside the change", {t: text[t] for t in ("^GSPC", "^GDAXI", "SAF.PA", "^FTSE", "ANT")},
      {"^GSPC": ("+1.00%", "2026-12-18 → 2026-12-21"), "^GDAXI": ("+2.29%", "2026-12-17 → 2026-12-21"), "SAF.PA": ("+2.29%", "2026-12-17 → 2026-12-21"), "^FTSE": ("+10.00%", "N/D"), "ANT": ("N/D", "2026-12-21")})
check("text table: a frozen price shows no change, so no days", text["GAZP"], ("N/D", "N/D"))
check("the pages write the days under the change", ["change_days" in (ROOT / "templates/partials/boxes" / f).read_text(encoding="utf-8") for f in ("box_02_indices.html", "box_06_portfolio.html")], [True, True])
con.execute("UPDATE prices SET close = 100 WHERE ticker = '^GSPC'"); con.execute("UPDATE snapshot SET close = 100, chg_pct = 0 WHERE ticker = '^GSPC'")
check("an unchanged close: the newest two days", last_two_days(con, ["^GSPC"]), {"^GSPC": ("2026-12-18", "2026-12-21")})
con.execute("UPDATE prices SET adj_close = close * 0.99 WHERE ticker = 'KO' AND date < '2026-12-21'"); con.execute("UPDATE snapshot SET chg_pct = 101 / 99.0 - 1 WHERE ticker = 'KO'")
check("closes adjusted for a dividend, as the calculation reads them", last_two_days(con, ["KO"]), {"KO": ("2026-12-18", "2026-12-21")})
print(f"days of the indices and of the watchlist: {n - fails}/{n}"); sys.exit(1 if fails else 0)

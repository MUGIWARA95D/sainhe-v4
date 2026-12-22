"""Each macro value carries the time it was read at its source, not the time the page was built.   python tests/test_fact_dates.py

22 Dec 2026: the S&P 500 P/E read on Friday evening was published with "as_of 2026-12-22T00:53", the hour of the build; the
Europe, Japan and China P/E, the yen, the yuan, copper/gold and gold/stocks too. The values themselves do not change."""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import facts
from boxes import box_01_macro
from render_html import _build_macro_dataset
from scripts import db_init

BUILD, PE_READ, LIQ_READ = "2026-12-22T00:53:10Z", "2026-12-19T21:04:00Z", "2026-12-20T03:30:00Z"
fails = n = 0


def check(name, got, want):
    global fails, n
    ok = got == want; fails += not ok; n += 1
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


def published(pe_state=True, closes=None):
    """The market facts, from an empty database with one row of each table, through the site's own code."""
    con = sqlite3.connect(":memory:")
    con.executescript(db_init.DDL)
    con.execute("INSERT INTO macro_bandeau (ts, vix, us10y, us3m, dxy, erp, yield_curve, sp500_pe, sp500_earnings_yield) VALUES (?,17,5.01,4.3,106.2,-0.005,0.7,22.19,0.0451)", (BUILD,))
    con.execute("INSERT INTO macro_liquidity (date, ts, pe_eu, pe_jp, pe_cn, jpy_usd, cnh_usd, copper_gold_ratio, gold_stocks, jgb_10y, jgb_2y, jgb_10y_date, us_tips_10y, us_tips_date) "
                "VALUES ('2026-12-20', ?, 15.7, 16.8, 10.8, 161.49, 6.7, 0.15, 0.45, 2.7, 1.9, '2026-12-18', 2.84, '2026-12-17')", (LIQ_READ,))
    if pe_state:
        con.execute("INSERT INTO app_state VALUES ('sp500_pe', '22.19', ?)", (PE_READ,))
    ds = _build_macro_dataset(box_01_macro.render(con)["data"], BUILD)
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "macro.json").write_text(json.dumps(ds), encoding="utf-8")
        if closes:
            (Path(d) / "indices.json").write_text(json.dumps({"as_of": BUILD, "data": {"par_region": {"x": [
                {"ticker": t, "nom": t, "close": v, "price_date": closes} for t, v in (("^VIX", 17), ("^TNX", 5.01), ("^IRX", 4.3), ("DX-Y.NYB", 106.2))]}}}), encoding="utf-8")
        out = facts.market_facts(facts.Registry(), Path(d), [], None)
    return {f["id"][6:]: f for f in out["indicators"]}


f = published()
check("S&P 500 P/E: the hour it was read at Yahoo", f["sp500_pe"]["as_of"], PE_READ)
check("earnings yield gap: as old as its P/E", f["erp"]["as_of"], PE_READ)
for k in ("pe_eu", "pe_jp", "pe_cn", "jpy_usd", "cnh_usd", "copper_gold_ratio", "gold_stocks"):
    check(f"{k}: the hour of the liquidity fetch", f[k]["as_of"], LIQ_READ)
check("2-year JGB: same observation day as the 10-year", f["jgb_2y"].get("observation_date"), "2026-12-18")
check("a value with its own observation day keeps it", f["us_tips_10y"].get("observation_date"), "2026-12-17")
check("the values do not move", [f[k]["value"] for k in ("sp500_pe", "pe_eu", "jpy_usd")], [22.19, 15.7, 161.49])
for k in ("us_tips_10y", "jgb_10y"):
    check(f"{k}: read by the liquidity fetch, not by the build", f[k]["as_of"], LIQ_READ)
with tempfile.TemporaryDirectory() as d:      # the freshness given to the API: the newest reading, neither the hour of the build nor the date of the first figure
    (Path(d) / "macro.json").write_text(json.dumps({"as_of": BUILD, "data": {"a": {"read_at": PE_READ}, "b": {"read_at": LIQ_READ}, "c": {}}}), encoding="utf-8")
    ind = [{"id": f"macro.{k}", "value": 1, "as_of": BUILD} for k in "abc"]
    check("the whole market set is as old as its newest reading, not as its build", facts._market_asof(Path(d), {"indicators": ind, "indices": [], "fx": []}), LIQ_READ)
f = published(closes="2026-12-18")
for k in ("vix", "us_10y", "us_3m", "dxy", "yield_curve_10y_3m"):
    check(f"{k}: dated by its last close", (f[k]["as_of"][:10], f[k].get("observation_date")), ("2026-12-18", "2026-12-18"))
f = published(pe_state=False)
check("reading time unknown: the build time, never an invented one", f["sp500_pe"]["as_of"], BUILD)
print(f"dates of the facts: {n - fails}/{n}"); sys.exit(1 if fails else 0)

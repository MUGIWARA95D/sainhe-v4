"""The S&P 500 P/E read each run must reach the site (22 Dec 2026).   python tests/test_macro_pe.py

fetch_fundamentals.py stores Yahoo's SPY trailing P/E in app_state; calc.py only copied the previous row of
macro_bandeau, so the published P/E stayed at 25.98 while Yahoo said 22.19 (SPY, IVV and VOO alike), and the
earnings yield gap built on it with it."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.calc import _sp500_pe

fails = 0


def check(name, got, want):
    global fails
    ok = got == want; fails += not ok
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


def base():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE app_state (key TEXT PRIMARY KEY, value TEXT, ts TEXT)")
    con.execute("CREATE TABLE macro_bandeau (ts TEXT, sp500_pe REAL)")
    con.execute("INSERT INTO macro_bandeau VALUES ('2026-12-19T00:30:00Z', 25.9809)")
    return con


con = base(); con.execute("INSERT INTO app_state VALUES ('sp500_pe', '22.190031', '2026-12-22T00:20:00Z')")
check("the P/E fetched this run is the one published", _sp500_pe(con), 22.190031)
con = base()
check("nothing fetched yet: the last published one", _sp500_pe(con), 25.9809)
con = base(); con.execute("INSERT INTO app_state VALUES ('sp500_pe', 'n/a', '2026-12-22T00:20:00Z')")
check("unreadable value: the last published one", _sp500_pe(con), 25.9809)
con = base(); con.execute("INSERT INTO app_state VALUES ('sp500_pe', '-3', '2026-12-22T00:20:00Z')")
check("impossible value (zero or below): the last published one", _sp500_pe(con), 25.9809)
con = sqlite3.connect(":memory:"); con.execute("CREATE TABLE macro_bandeau (ts TEXT, sp500_pe REAL)")
check("empty database without app_state: None, no crash", _sp500_pe(con), None)
# Europe, Japan and China: published as trailing P/E, so never a forward one in its place (23 Dec 2026)
import scripts.fetch_macro_liquidity as L
pe = lambda info: (setattr(L, "_yf_info", lambda t: info), L._pe_proxies())[1]
NONE = {"pe_eu": None, "pe_jp": None, "pe_cn": None}
check("regions: the trailing P/E", pe({"trailingPE": 15.84, "forwardPE": 11.1}), {k: 15.8 for k in NONE})
check("regions: only a forward P/E given: nothing stored", pe({"forwardPE": 11.1}), NONE)
check("regions: a trailing P/E of zero or absent: nothing stored", (pe({"trailingPE": 0, "forwardPE": 11.1}), pe({})), (NONE, NONE))
print(f"macro P/E: {8 - fails}/8"); sys.exit(1 if fails else 0)

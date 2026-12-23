"""Closes once stored one day early are read again, and only those (23 Dec 2026).   python tests/test_wrong_dates.py"""
import sqlite3, sys
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scripts.fetch_prices as fp
bad = 0
def check(what, got, want):
    global bad; ok = got == want; bad += not ok; print("✓" if ok else "✗", what, "" if ok else f"got {got}, want {want}")
days = [d for d in (date.today() - timedelta(days=k) for k in range(300, 0, -1)) if d.weekday() < 5]      # real sessions
row = lambda t, d, c: (t, d.isoformat(), c, c, c, c, c, 1)
def base(shift, t="^AXJO"):
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE prices (id INTEGER PRIMARY KEY, ticker TEXT, date TEXT, open REAL, high REAL, low REAL, close REAL, adj_close REAL, volume INTEGER, UNIQUE(ticker,date))")
    con.executemany("INSERT INTO prices (ticker,date,open,high,low,close,adj_close,volume) VALUES (?,?,?,?,?,?,?,?)", [row(t, d - timedelta(days=shift), 100 + i) for i, d in enumerate(days)]); return con
right = [row("^AXJO", d, 100 + i) for i, d in enumerate(days)]
con = base(1); n = fp._misdated(con, "^AXJO"); check("Monday's closes dated on Sunday are seen", n > 40, True)
fp._replace_window(con, "^AXJO", right); fp.insert_prices(con, right)
check("every close is back on its day", con.execute("SELECT date, close FROM prices WHERE date>=? ORDER BY date", (right[0][1],)).fetchall(), [(r[1], r[5]) for r in right])
check("nothing left to repair: read once only", fp._misdated(con, "^AXJO"), 0)
con = base(1); check("a short answer changes nothing", (fp._replace_window(con, "^AXJO", right[::2]), con.execute("SELECT COUNT(*) FROM prices").fetchone()[0]), (0, len(days)))
check("right dates: not asked again", fp._misdated(base(0), "^AXJO"), 0)
check("bitcoin and Saudi Aramco trade at the weekend", (fp._misdated(base(1, "BTC-USD"), "BTC-USD"), fp._misdated(base(1, "2222.SR"), "2222.SR")), (0, 0))
con = base(0, "^NSEI"); con.execute("INSERT INTO prices (ticker,date,close) VALUES ('^NSEI', ?, 1)", ((days[0] - timedelta(days=days[0].weekday() + 1)).isoformat(),))
check("one special Sunday session is not a wrong calendar", fp._misdated(con, "^NSEI"), 0)
print("wrong dates:", "all passed" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)

"""A silent source must not empty the site (22 Dec 2026).   python tests/test_macro_carry.py

The ECB timed out at 06:52 UTC; the day's row was rewritten without M3 and the site showed nothing, although
October's 3.56 % was still the latest published figure. The last known value is kept WITH ITS OWN DATE, and only
while it can still be the latest one: past that age, the figure stays empty."""
import datetime as dt
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.fetch_macro_liquidity import CARRY, _carry_last_known

fails = n = 0
TODAY = dt.date(2026, 12, 22)


def check(name, got, want=True):
    global fails, n
    n += 1; ok = got == want; fails += not ok
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


def base(*rows):
    con = sqlite3.connect(":memory:")
    cols = sorted({c for v, d, _ in CARRY for c in (*v, d)})
    con.execute(f"CREATE TABLE macro_liquidity (date TEXT PRIMARY KEY, {', '.join(cols)})")
    for r in rows:
        con.execute(f"INSERT INTO macro_liquidity ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", list(r.values()))
    return con


def carried(row, *rows):
    _carry_last_known(base(*rows), row, TODAY); return row


M3 = {"date": "2026-12-21", "eu_m3_yoy": 3.56, "eu_m3_date": "2026-10"}
r = carried({}, M3)
check("ECB silent: the last M3 is kept, with its own date", (r.get("eu_m3_yoy"), r.get("eu_m3_date")), (3.56, "2026-10"))
r = carried({}, M3, {"date": "2026-12-22", "eu_m3_yoy": None, "eu_m3_date": None})
check("an empty row written earlier today is skipped", r.get("eu_m3_yoy"), 3.56)
r = carried({"eu_m3_yoy": 3.7, "eu_m3_date": "2026-11"}, M3)
check("a value read this run is never replaced", (r["eu_m3_yoy"], r["eu_m3_date"]), (3.7, "2026-11"))
r = carried({"eu_m3_yoy": 0.0, "eu_m3_date": "2026-11"}, M3)
check("zero is a value", r["eu_m3_yoy"], 0.0)
r = carried({"eu_m3_yoy": None, "eu_m3_date": "2026-11"}, M3)
check("an unusable reading does not lend its date to the old value", (r["eu_m3_yoy"], r["eu_m3_date"]), (3.56, "2026-10"))
check("too old: stays empty", carried({}, {**M3, "eu_m3_date": "2026-06"}).get("eu_m3_yoy"), None)
check("without a date: stays empty", carried({}, {**M3, "eu_m3_date": None}).get("eu_m3_yoy"), None)
check("daily spread, 20 days old: stays empty", carried({}, {"date": "2026-12-03", "hy_oas_us": 280, "hy_oas_us_date": "2026-12-02"}).get("hy_oas_us"), None)
r = carried({}, {"date": "2026-12-21", "bund_10y": 2.8, "bund_2y": 2.1, "bund_spread": 0.7, "bund_signal": "NORMAL", "bund_date": "2026-12-18"})
check("a curve is kept whole", (r.get("bund_10y"), r.get("bund_2y"), r.get("bund_spread"), r.get("bund_date")), (2.8, 2.1, 0.7, "2026-12-18"))
r = carried({"bund_10y": 2.9, "bund_date": "2026-12-21"}, {"date": "2026-12-21", "bund_10y": 2.8, "bund_2y": 2.1, "bund_spread": 0.7, "bund_date": "2026-12-18"})
check("two days are never mixed in one curve", r.get("bund_2y"), None)
check("a compact month (202611) is understood", carried({}, {"date": "2026-12-21", "japan_m2_yoy": 1.5, "japan_m2_date": "202611"}).get("japan_m2_yoy"), 1.5)
con = sqlite3.connect(":memory:"); row = {"rrp_b": 1.0, "rrp_date": "2026-12-21"}; _carry_last_known(con, row, TODAY)
check("no table yet: no crash", row["rrp_b"], 1.0)

# the kept columns exist in the real table
import re
sql = (ROOT / "scripts/db_init.py").read_text(encoding="utf-8")
missing = [c for v, d, _ in CARRY for c in (*v, d) if not re.search(rf"^\s+{c}\s+(REAL|TEXT)", sql, re.M)]
check("every kept column exists in the database", missing, [])
print(f"macro carry: {n - fails}/{n}"); sys.exit(1 if fails else 0)

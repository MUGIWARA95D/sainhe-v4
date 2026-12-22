"""Last daily bar (19 Dec 2026): cases copied from Yahoo's real answers.   python tests/test_fetch_prices.py"""
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.fetch_prices import _delete_orphans, _session_day, _settle_last_bar

T = lambda s: int(datetime.strptime("2026-" + s, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp())
D = lambda t: datetime.fromtimestamp(t, tz=timezone.utc).strftime("%m-%d")
fails = 0


def case(name, bars, start, end, rmt, rmp, now, want):
    global fails
    ts = [T(b[0]) for b in bars]; c = [b[1] for b in bars]
    meta = {"regularMarketTime": T(rmt), "regularMarketPrice": rmp, "currentTradingPeriod": {"regular": {"start": T(start), "end": T(end)}}}
    t, q, a = _settle_last_bar("X", ts, {"close": c, "open": c, "high": c, "low": c, "volume": [1] * len(c)}, c, meta, T(now))
    got = [(D(x), y) for x, y in zip(t, q["close"])][-len(want):]
    ok = got == want and len(t) == len(a) == len(q["volume"]); fails += not ok
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


AX = [("12-15 23:00", 8721.8), ("12-16 23:00", 8724.4), ("12-17 23:00", None)]
case("ASX before the closing auction: left out", AX + [("12-18 05:11", 8781.2)], "12-17 23:00", "12-18 05:12", "12-18 05:11", 8781.2, "12-18 05:13", [("12-15", 8721.8), ("12-16", 8724.4)])
case("ASX one minute after the end: still too early", AX + [("12-18 05:13", 8781.2)], "12-17 23:00", "12-18 05:12", "12-18 05:13", 8781.2, "12-18 05:14", [("12-15", 8721.8), ("12-16", 8724.4)])
case("ASX settled: one session, one date", AX + [("12-18 06:00", 8788.3)], "12-17 23:00", "12-18 05:12", "12-18 06:00", 8788.3, "12-18 09:00", [("12-16", 8724.4), ("12-17", 8788.3)])
DX = [("12-16 05:00", 106.62), ("12-17 05:00", None)]
case("dollar index, session open past midnight UTC", DX + [("12-18 03:00", 105.95)], "12-17 05:00", "12-18 04:59", "12-18 03:00", 105.95, "12-18 03:01", [("12-16", 106.62)])
case("dollar index, last trade long before the official end", [("12-17 05:00", 106.05), ("12-18 05:00", 106.441)], "12-18 05:00", "12-19 04:59", "12-18 21:59", 106.441, "12-19 08:00", [("12-17", 106.05), ("12-18", 106.441)])
PA = [("12-17 08:00", 1168.0), ("12-18 08:00", None)]
case("Paris closed, bar still null: official close", PA, "12-18 08:00", "12-18 16:30", "12-18 16:35", 1172.0, "12-18 23:00", [("12-17", 1168.0), ("12-18", 1172.0)])
case("Paris still trading", PA, "12-18 08:00", "12-18 16:30", "12-18 14:00", 1170.0, "12-18 14:01", [("12-17", 1168.0)])
case("New York closed", [("12-17 14:30", 327.0), ("12-18 14:30", 326.5)], "12-18 14:30", "12-18 21:00", "12-18 21:00", 326.5, "12-18 22:00", [("12-17", 327.0), ("12-18", 326.5)])
case("New York, hours already those of the next day", [("12-17 14:30", 327.0), ("12-18 14:30", None)], "12-21 14:30", "12-21 21:00", "12-18 21:00", 326.5, "12-19 09:00", [("12-17", 327.0), ("12-18", 326.5)])
case("Bitcoin, day in progress", [("12-17 00:00", 45000.0), ("12-18 00:00", 44000.0), ("12-18 10:00", 44100.0)], "12-18 00:00", "12-18 23:59", "12-18 10:00", 44100.0, "12-18 10:01", [("12-17", 45000.0)])

con = sqlite3.connect(":memory:"); con.execute("CREATE TABLE prices (ticker TEXT, date TEXT, close REAL, PRIMARY KEY(ticker, date))")
good = [f"2026-12-{d:02d}" for d in range(1, 19)]
con.executemany("INSERT INTO prices VALUES ('X', ?, 1)", [(d,) for d in good + ["2026-12-19"]]); con.execute("INSERT INTO prices VALUES ('Y', '2026-12-19', 1)")
rows = [("X", d) for d in good]
n = _delete_orphans(con, "X", rows); left = con.execute("SELECT COUNT(*) FROM prices").fetchone()[0]
few = _delete_orphans(con, "X", rows[-3:])          # truncated answer: nothing may be deleted
ok = (n, left, few) == (1, 19, 0); fails += not ok; print("✓" if ok else "✗", "orphan rows: one removed, other tickers and truncated answers untouched", (n, left, few))
# 22 Dec 2026: a session is dated by the day of the place that trades it (ASX 18 Dec was stored as 17 Dec).
for name, ts, meta, want in [
    ("ASX opens 23:00 UTC: the day in Sydney", T("12-17 23:00"), {"exchangeTimezoneName": "Australia/Sydney", "gmtoffset": 39600}, "2026-12-18"),
    ("New York: the same day", T("12-18 14:30"), {"exchangeTimezoneName": "America/New_York", "gmtoffset": -18000}, "2026-12-18"),
    ("London currency bar in summer, midnight BST: the day in London", int(datetime(2026, 7, 14, 23, 0, tzinfo=timezone.utc).timestamp()), {"exchangeTimezoneName": "Europe/London", "gmtoffset": 0}, "2026-07-15"),
    ("no time zone name: Yahoo's offset", T("12-17 23:00"), {"gmtoffset": 39600}, "2026-12-18"),
    ("nothing known: UTC, as before", T("12-17 23:00"), {}, "2026-12-17"),
]:
    got = _session_day(ts, meta); ok = got == want; fails += not ok
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")
print(f"fetch_prices: {16 - fails}/16"); sys.exit(1 if fails else 0)

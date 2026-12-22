"""Last daily bar (19 Dec 2026): cases copied from Yahoo's real answers.   python tests/test_fetch_prices.py"""
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scripts.fetch_prices as fp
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
# 22 Dec 2026: Yahoo leaves the bar of a finished session empty for days. The date IS listed: the good close already stored
# must stay (19 closes of 18 Dec were deleted, so a move over two sessions was published as the day's change).
def check(name, got, want):
    global fails
    ok = got == want; fails += not ok; print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


class Answer:
    status_code = 200
    def __init__(self, r): self.r = r
    def json(self): return {"chart": {"result": [self.r]}}


def fetch(ticker, bars, meta, now, prev, last5, div=False):
    """fetch_one on Yahoo's answers: the daily chart, then range=1d (previous close) and range=5d (five-minute prices)."""
    c = [b[1] for b in bars]; asked = []
    daily = {"meta": meta, "timestamp": [T(b[0]) for b in bars], "indicators": {"quote": [{k: list(c) for k in ("open", "high", "low", "close", "volume")}], "adjclose": [{"adjclose": list(c)}]}}
    def get(url, params=None, **_):
        asked.append(params.get("range"))
        if params.get("range") == "1d":
            return Answer({"meta": {**meta, "chartPreviousClose": prev}, **({"events": {"dividends": {"1": {"amount": 1}}}} if div else {})})
        if params.get("range") == "5d":
            return Answer({"meta": meta, "timestamp": [T(x[0]) for x in last5], "indicators": {"quote": [{"close": [x[1] for x in last5]}]}})
        return Answer(daily)
    old = fp.cffi.get, fp.time.time
    fp.cffi.get, fp.time.time = get, lambda: T(now)
    try: out = fp.fetch_one(ticker, 0, 1)
    finally: fp.cffi.get, fp.time.time = old
    return [(r[1][5:], r[5]) for r in out[0]][-3:], out, asked


HK = {"exchangeTimezoneName": "Asia/Hong_Kong", "gmtoffset": 28800, "currency": "HKD", "regularMarketTime": T("12-22 02:15"), "regularMarketPrice": 64.0,
      "currentTradingPeriod": {"regular": {"start": T("12-22 01:30"), "end": T("12-22 08:10")}}}
BARS = [("12-16 01:30", 66.52), ("12-17 01:30", 66.0), ("12-18 01:30", None), ("12-21 01:30", None), ("12-22 01:30", 64.0)]
L5 = [("12-18 08:05", 66.3), ("12-21 07:50", 65.62), ("12-22 02:10", 64.0)]
got, out, _ = fetch("3191.HK", BARS, HK, "12-22 02:16", 65.76, L5)
check("3191.HK, next session open: Monday's empty bar takes Yahoo's previous close", got, [("12-16", 66.52), ("12-17", 66.0), ("12-21", 65.76)])
check("a dividend taken off today lowers the previous close: left out", fetch("3191.HK", BARS, HK, "12-22 02:16", 65.76, L5, div=True)[0][-1], ("12-17", 66.0))
check("a previous close far from the last trade is left out", fetch("3191.HK", BARS, HK, "12-22 02:16", 64.9, L5)[0][-1], ("12-17", 66.0))
check("no five-minute price of that day: left out", fetch("3191.HK", BARS, HK, "12-22 02:16", 65.76, L5[2:])[0][-1], ("12-17", 66.0))
early = {**HK, "regularMarketTime": T("12-21 08:08"), "regularMarketPrice": 65.76}
check("open but nothing traded yet: the previous close is Friday's, never Monday's", fetch("3191.HK", BARS[:4] + [("12-22 01:30", None)], early, "12-22 01:31", 66.3, L5)[0][-1], ("12-18", 66.3))
check("full bars: nothing more is asked of Yahoo", fetch("3191.HK", [(d, c or 65.0) for d, c in BARS], HK, "12-22 02:16", 65.76, L5)[2], [None])

con = sqlite3.connect(":memory:"); con.execute("CREATE TABLE prices (ticker TEXT, date TEXT, close REAL, PRIMARY KEY(ticker, date))")
con.executemany("INSERT INTO prices VALUES ('X', ?, 1)", [(d,) for d in good + ["2026-12-19"]])
n = _delete_orphans(con, "X", [r for r in rows if r[1] != "2026-12-17"], set(good))
check("a session listed with an empty close keeps its stored close, an unlisted date still goes", (n, con.execute("SELECT COUNT(*) FROM prices WHERE date='2026-12-17'").fetchone()[0]), (1, 1))
check("the empty session is reported as listed, the one in progress is not", sorted(out[2])[-2:] if len(out) > 2 else None, ["2026-12-18", "2026-12-21"])
print(f"fetch_prices: {24 - fails}/24"); sys.exit(1 if fails else 0)

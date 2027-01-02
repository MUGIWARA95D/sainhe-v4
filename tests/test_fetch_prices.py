"""Last daily bar (19 Dec 2026): cases copied from Yahoo's real answers.   python tests/test_fetch_prices.py"""
import logging
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scripts.fetch_prices as fp
from scripts import db_init
from scripts.fetch_prices import _delete_closed_days, _delete_orphans, _session_day, _settle_last_bar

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
# 2 Jan 2027: five prices of Saudi Aramco on days when its market was closed.
def closed(ticker, rows, listed=frozenset()):
    con = sqlite3.connect(":memory:"); con.execute("CREATE TABLE prices (ticker TEXT, date TEXT, close REAL, PRIMARY KEY(ticker, date))")
    con.executemany("INSERT INTO prices VALUES (?, ?, 1)", [(ticker, d) for d in EID_BASE])
    return _delete_closed_days(con, ticker, [(ticker, d) for d in rows], listed), con.execute("SELECT COUNT(*) FROM prices").fetchone()[0]


EID_BASE = ["2026-05-20", "2026-05-21", "2026-05-24", "2026-05-25", "2026-05-26", "2026-05-27", "2026-05-28", "2026-05-31", "2026-06-01"]
EID_TRUE = ["2026-05-20", "2026-05-21", "2026-05-31", "2026-06-01"]
for name, got, want in [
    ("closed days: the five false prices go, the sessions stay", closed("2222.SR", EID_TRUE), (5, 4)),
    ("closed days: a day that Yahoo lists is kept", closed("2222.SR", EID_TRUE, {"2026-05-26"}), (4, 5)),
    ("closed days: an answer that starts later removes nothing", closed("2222.SR", EID_TRUE[2:]), (0, 9)),
    ("closed days: another market is not touched", closed("SHEL.L", EID_TRUE), (0, 9)),
]:
    ok = got == want; fails += not ok; print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")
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
# 23 Dec 2026. Holes older than the session just before the last trade: nothing in Yahoo's chart API gives their close. Tried on
# 46 real holes of 27 funds: the previous close asked from a later day is the NEWEST close; the last intraday price is the close in
# 2 to 50 % of 2,049 full sessions (no closing auction); weekly bars and shorter ranges skip the hole. So: empty, and said.
class Lines(logging.Handler):
    def emit(self, r): said.append(r.getMessage())
said = []; fp.log.addHandler(Lines())
def fetch_said(*a, **k):
    said.clear(); return (*fetch(*a, **k), [x for x in said if "left empty" in x])


got, out, asked, lines = fetch_said("3191.HK", BARS, HK, "12-22 02:16", 65.76, L5)
check("older_hole: Friday stays empty beside Monday's true close, and the log says so", (got[-2:], ["2026-12-18" in x for x in lines]), ([("12-17", 66.0), ("12-21", 65.76)], [True]))
got, out, asked, lines = fetch_said("EXV1.DE", BARS[:3] + [("12-21 01:30", 65.76), BARS[4]], HK, "12-22 02:16", 65.76, L5)
check("older_hole: only an older one: nothing useful to ask, still said", (got[-2:], asked, ["2026-12-18" in x for x in lines]), ([("12-17", 66.0), ("12-21", 65.76)], [None], [True]))

# Yahoo leaves a session out of its daily list altogether: its close must not land on the session before
N5 = [("12-18 08:05", 65.9), ("12-21 07:50", 65.62), ("12-22 02:10", 64.0)]           # Friday and Monday 0.4 % apart: the price alone cannot tell
got, out, _, lines = fetch_said("3191.HK", BARS[:3] + BARS[4:], HK, "12-22 02:16", 65.76, N5)
check("omitted_session: Monday not listed, Friday empty: the close goes to Monday, never to Friday", got[-2:], [("12-17", 66.0), ("12-21", 65.76)])
FULL = [("12-16 01:30", 66.52), ("12-17 01:30", 66.0), ("12-18 01:30", 65.9)]
got, out, *_ = fetch_said("3191.HK", FULL + BARS[4:], HK, "12-22 02:16", 65.76, N5)
check("omitted_session: no empty bar at all: Monday is still found", got[-2:], [("12-18", 65.9), ("12-21", 65.76)])
got, out, _, lines = fetch_said("3191.HK", FULL + BARS[4:], HK, "12-22 02:16", 65.76, N5, div=True)
check("omitted_session: no sure close: empty, said, and listed so that a stored close survives", (got[-1], "2026-12-21" in out[2], ["2026-12-21" in x for x in lines][-1:]), (("12-18", 65.9), True, [True]))
got, out, asked, _ = fetch_said("3191.HK", FULL + BARS[4:], HK, "12-22 02:16", 65.9, [N5[0], N5[2]])
check("a holiday is not an omitted session: nothing added", (got[-1], "2026-12-21" in out[2], asked), (("12-18", 65.9), False, [None, "5d"]))
got, *_ = fetch_said("3191.HK", FULL + [("12-21 01:30", None)], HK, "12-22 02:16", 65.76, N5)
check("omitted_session: today not listed yet: its live price never becomes yesterday's close", got[-1], ("12-21", 65.76))
DXM = {"exchangeTimezoneName": "America/New_York", "gmtoffset": -18000, "regularMarketTime": T("12-22 01:20"), "regularMarketPrice": 106.3,
       "currentTradingPeriod": {"regular": {"start": T("12-21 05:00"), "end": T("12-22 04:59")}}}
got, *_ = fetch_said("DX-Y.NYB", [("12-17 05:00", 106.05), ("12-18 05:00", 106.441), ("12-20 05:00", None), ("12-21 05:00", 106.3)], DXM, "12-22 01:21", 106.441,
                     [("12-18 21:55", 106.441), ("12-21 04:55", 106.354), ("12-22 01:15", 106.3)])
check("dollar index: its Sunday bar, always empty, never takes Friday's close", got[-1], ("12-18", 106.441))
old_window = [("01-05 01:30", 50.0), ("01-06 01:30", 51.0), ("01-07 01:30", None)]
check("an old window (backfill) asks nothing more and takes no recent close", (lambda r: (r[0], r[2]))(fetch("3191.HK", old_window, HK, "12-22 02:16", 65.76, N5)), ([("01-05", 50.0), ("01-06", 51.0)], [None]))

# 23 Dec 2026, Yahoo's real answers: the previous close of six indices was still that of 18 Dec, two sessions late (Shanghai: 0.48 % from the last trade)
SS = {"exchangeTimezoneName": "Asia/Shanghai", "gmtoffset": 28800, "regularMarketTime": T("12-23 07:00"), "regularMarketPrice": 3578.627,
      "currentTradingPeriod": {"regular": {"start": T("12-23 01:30"), "end": T("12-23 07:00")}}}
SH = [("12-17 01:30", 3616.04), ("12-18 01:30", 3619.74), ("12-21 01:30", 3624.26), ("12-22 01:30", None), ("12-23 01:30", 3578.63)]
got, *_ = fetch_said("000001.SS", SH, SS, "12-23 13:40", 3619.74, [("12-18 06:55", 3616.69), ("12-21 06:55", 3626.76), ("12-22 06:55", 3602.52), ("12-23 07:00", 3578.63)])
check("a previous close that is an older session's close is refused", got[-2:], [("12-21", 3624.26), ("12-23", 3578.63)])
got, *_ = fetch_said("000001.SS", SH, SS, "12-23 13:40", 3619.74, [("12-22 06:55", 3619.74), ("12-23 07:00", 3578.63)])
check("unless the session really ended on that same price", got[-2:], [("12-22", 3619.74), ("12-23", 3578.63)])

# A bar filled from one price (no volume) never replaces a complete stored row
def store(*rows):
    c = sqlite3.connect(":memory:"); c.executescript(db_init.DDL); fp.insert_prices(c, [("X", *r) for r in rows]); return c
line = lambda c, d: c.execute("SELECT open, high, low, close, adj_close, volume FROM prices WHERE ticker='X' AND date=?", (d,)).fetchone()
whole, flat = ("2026-12-21", 65.0, 66.0, 64.5, 65.76, 65.7, 900), ("2026-12-21", 65.76, 65.76, 65.76, 65.76, 65.76, None)
c = store(whole); fp.insert_prices(c, [("X", *flat)]); check("a filled bar leaves a complete stored row as it is", line(c, "2026-12-21"), whole[1:])
c = store(flat); fp.insert_prices(c, [("X", *whole)]); check("Yahoo's complete bar replaces a filled one", line(c, "2026-12-21"), whole[1:])
c = store(("2026-12-21", None, None, None, 65.7, 65.7, None)); fp.insert_prices(c, [("X", *flat)]); check("an incomplete stored row takes the filled one", line(c, "2026-12-21"), flat[1:])
with tempfile.TemporaryDirectory() as d:                    # a split seen the same night: the stored row is on the old scale, the filled one on the new
    keep = fp.db.connect, fp._all_tickers, fp.fetch_one; path = str(Path(d) / "t.db")
    c = sqlite3.connect(path); c.executescript(db_init.DDL)
    fp.insert_prices(c, [("X", x, 100, 100, 100, 100, 100, 5) for x in good]); c.close()
    fp.db.connect, fp._all_tickers = lambda: sqlite3.connect(path), lambda: ["X"]
    fp.fetch_one = lambda *a: ([("X", x, 50, 50, 50, 50.0, 50.0, None if x == good[-1] else 10) for x in good], None, set(good))
    try: fp.main()
    finally: fp.db.connect, fp._all_tickers, fp.fetch_one = keep
    c = sqlite3.connect(path); check("after a split, no row stays on the old scale", {x for (x,) in c.execute("SELECT close FROM prices")}, {50.0}); c.close()
# 29 Dec 2026: Hong Kong closes at noon on the eves of holidays, and Yahoo's daily bar can then keep the last trade before the closing auction.
# 24 Dec 2026: 2807.HK 47.66 in the daily bar, 47.40 at the auction (Tencent, Sina and Yahoo's last price agree); 3191.HK had no trade in the auction.
DAY = {"exchangeTimezoneName": "Asia/Hong_Kong", "gmtoffset": 28800}
def periods(*ends): return [[{"start": T(e[:5] + " 01:30"), "end": T(e), "gmtoffset": 28800}] for e in ends]
WEEK_HK = periods("12-22 08:10", "12-23 08:10", "12-24 04:06", "12-28 08:10")
def auction(ticker, last5, tp=WEEK_HK, status=200):
    asked = []
    def get(url, params=None, **_):
        asked.append(params["interval"]); r = Answer({"meta": {**DAY, "tradingPeriods": tp}, "timestamp": [T(x[0]) for x in last5], "indicators": {"quote": [{"close": [x[1] for x in last5]}]}}); r.status_code = status
        return r
    old = fp.cffi.get; fp.cffi.get = get
    try: return fp._auction_closes(ticker), asked
    finally: fp.cffi.get = old
A2807 = [("12-23 08:10", 46.08), ("12-24 03:35", 47.66), ("12-24 04:05", None), ("12-24 04:06", 47.4), ("12-28 08:05", 46.2), ("12-28 08:10", 46.0)]
check("bar_before_auction: the half day's close is the price of its auction, full days are left alone", auction("2807.HK", A2807)[0], {"2026-12-24": 47.4})
check("bar_before_auction: 3191.HK, no trade in the auction: nothing to correct", auction("3191.HK", [("12-24 03:55", 61.52), ("12-24 04:06", None)])[0], {})
check("bar_before_auction: a week of full days", auction("2807.HK", A2807, periods("12-22 08:10", "12-23 08:10", "12-28 08:10"))[0], {})
check("bar_before_auction: other places are not asked", auction("AAPL", A2807), ({}, []))
check("bar_before_auction: Yahoo refuses: nothing invented", auction("2807.HK", A2807, status=429)[0], {})
def official(con, ticker, rows, found):
    old = fp._auction_closes; fp._auction_closes = lambda t: found
    try: return fp._half_day_closes(con, ticker, rows)
    finally: fp._auction_closes = old
R = [("2807.HK", "2026-12-23", 47.24, 47.24, 45.9, 46.08, 46.08, 35800), ("2807.HK", "2026-12-24", 45.16, 48.26, 45.16, 47.66, 47.66, 20900)]
c = sqlite3.connect(":memory:"); c.executescript(db_init.DDL)
got = official(c, "2807.HK", R, {"2026-12-24": 47.4}); check("bar_before_auction: 47.40 is stored for 24 Dec, the rest is as read", got, [R[0], R[1][:5] + (47.4, 47.4, 20900)])
check("bar_before_auction: two months later Yahoo no longer gives the auction: the close stays", official(c, "2807.HK", R, {}), got)
half = [r[:2] + tuple(x / 2 for x in r[2:7]) + r[7:] for r in R]
check("bar_before_auction: after a split the old price is not written on the new scale", official(c, "2807.HK", half, {}), half)
check("bar_before_auction: a price far from the bar is refused", official(sqlite3.connect(":memory:"), "2807.HK", R, {"2026-12-24": 60.0}), R)
div = [R[1][:6] + (23.83, 20900)]; check("bar_before_auction: the dividend-adjusted price moves with the close", round(official(c, "2807.HK", div, {})[0][6], 4), 23.7)
check("bar_before_auction: another ticker's row is not touched", official(c, "3191.HK", [("3191.HK",) + R[1][1:]], {}), [("3191.HK",) + R[1][1:]])
# 25 Dec 2026: the shares were closed, Bitcoin was not. Its close was missing, and the catch-up dropped the day as a holiday:
# the change of 26 Dec was computed against 24 Dec (+0.22 % published, −1.12 % against the 25th).
from datetime import date, datetime, timedelta
def closes(who, last="2026-12-26"):
    c = sqlite3.connect(":memory:"); c.executescript(db_init.DDL); d = date(2026, 9, 1)
    while d <= date.fromisoformat(last):
        for t, (days, gone) in who.items():
            if d.weekday() in days and d.isoformat() not in gone: c.execute("INSERT INTO prices(ticker,date,close) VALUES (?,?,1)", (t, d.isoformat()))
        d += timedelta(days=1)
    return c
SHARES = {f"S{i}": (range(5), ("2026-12-25",)) for i in range(30)}; NOW = datetime.fromisoformat("2026-12-27T08:23:00+00:00")
late = lambda who: fp.missing_closes(closes(who), list(who), NOW)
check("holiday_bitcoin: closed for the shares, 25 Dec is still asked for Bitcoin", late({**SHARES, "BTC-USD": (range(7), ("2026-12-25",))}), {"BTC-USD": ["2026-12-25"]})
check("holiday_bitcoin: nothing missing, nothing asked", late({**SHARES, "BTC-USD": (range(7), ())}), {})
check("holiday_bitcoin: a share that trades on weekdays keeps its holiday", late({**SHARES, "HOLE": (range(5), ("2026-12-23", "2026-12-25"))}), {"HOLE": ["2026-12-23"]})
print(f"fetch_prices: {53 - fails}/53"); sys.exit(1 if fails else 0)

"""Closes of the finished sessions, from Yahoo's raw answers. Used by the audit only: NOT the pipeline's code, on purpose.

Three traps, all seen on 21 Dec 2026:
  1. the bar of a finished session stays empty for days (Europe, Hong Kong): the official close is then the
     "previous close" that Yahoo gives for the session after it;
  2. on the day a dividend is taken off, that "previous close" is lowered by the dividend (XLP 88.25 for a real close
     of 89.14), so it must not replace a good bar;
  3. a bar can hold an average instead of the close: when the bar and the "previous close" disagree, the last
     five-minute price of that session says which one is the close. Under 0.5 % apart that price cannot tell (it comes
     before the closing auction): the two readings are kept, `other` holds the second one.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo


def day(ts, m=None):
    """Day of the session where the place trades it (ASX opens 23:00 UTC the day before): its time zone, else its offset, else UTC."""
    m = m or {}
    try:
        tz = ZoneInfo(m["exchangeTimezoneName"])
    except Exception:
        tz = timezone(timedelta(seconds=int(m.get("gmtoffset") or 0)))
    return datetime.fromtimestamp(ts, tz).strftime("%Y-%m-%d")


def finished(chart, prev, now, last_trade=None, other=None):
    """[(date, close, adjusted close)] of the finished sessions.
    chart: Yahoo's daily chart · prev: its previous close (range=1d) · last_trade(date): last five-minute price of a session."""
    m, q = chart["meta"], chart["indicators"]["quote"][0]["close"]
    a = (chart["indicators"].get("adjclose") or [{}])[0].get("adjclose") or q
    bars = [[t, c, x] for t, c, x in zip(chart.get("timestamp") or [], q, a)]
    at, px = m.get("regularMarketTime"), m.get("regularMarketPrice")
    # the live quote sometimes comes as a second bar of the same session (ASX): one session, one bar
    if len(bars) > 1 and bars[-1][0] - bars[-2][0] < 14 * 3600:
        live = bars.pop()
        if bars[-1][1] is None:
            bars[-1][1:] = live[1:]
    if not bars or not at:
        return [(day(t, m), c, x) for t, c, x in bars if c is not None]
    k = max((i for i, b in enumerate(bars) if b[0] <= at), default=len(bars) - 1)       # the session of the last quote
    same = lambda quote, bar: bool(quote and bar) and (abs(quote / bar - 1) < 1e-3 or round(bar, 2) == quote)      # a quote can be rounded to two decimals
    if k == len(bars) - 2 and same(px, bars[-1][1]):
        # the quote's time can be behind its own session (DXY, 25 Dec 2026): it then closes the last bar, and the « previous close » is that of session k.
        # Session k without a bar: the « previous close » is its own only if it is not the close of the session before.
        if same(prev, bars[k][1]) if bars[k][1] is not None else k and prev and not same(prev, bars[k - 1][1]):
            k += 1
    per = m.get("currentTradingPeriod", {}).get("regular", {})
    if k and prev:
        b = bars[k - 1]
        if b[1] is None:
            b[1:] = [prev, prev]
        elif abs(prev / b[1] - 1) <= 0.005:
            if other is not None:
                other[day(b[0], m)] = prev
        else:
            seen = last_trade(day(b[0], m)) if last_trade else None
            if seen and abs(prev - seen) < abs(b[1] - seen):
                b[1:] = [prev, prev]
    if per.get("start") and bars[k][0] >= per["start"] - 60 and now < per["end"]:
        bars = bars[:k]                                                                  # still trading: not a close
    elif px:
        bars[k][2] = px if bars[k][1] is None else bars[k][2] * px / bars[k][1]
        bars[k][1] = px
    return [(day(t, m), c, x) for t, c, x in bars if c is not None]


def plant(pool, n, judge):
    """([falsified copies], [ids set aside]): +2 % on a close, +0.5 point on a return, on n figures the audit finds right as published.
    A figure already wrong is no place for a trap: 23 Dec 2026, XLV was 0.4 point low (dividend not taken off yet) and
    the planted +0.5 landed on the truth. Such a figure is counted by the audit itself, as DIFF."""
    put, aside = [], []
    for x in pool:
        if len(put) == n: break
        if judge(x) not in ("OK", "STALE"):
            aside.append(x["id"]); continue
        put.append(dict(x, value=x["value"] * 1.02 if x["kind"].endswith("close") else x["value"] + 0.005))
    return put, aside

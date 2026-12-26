"""The audit must read Yahoo right, or it cries wolf (14 gaps on 21 Dec 2026, none of the 13 closes checked was wrong).
Cases copied from Yahoo's real answers of that day.   python tests/test_audit_values.py"""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from yahoo_closes import finished, plant

T = lambda s: int(datetime.strptime("2026-" + s, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp())
fails = 0


def case(name, bars, prev, px, at, start, end, now, want, last=None, tz=None):
    global fails
    c = [b[1] for b in bars]
    chart = {"timestamp": [T(b[0]) for b in bars], "indicators": {"quote": [{"close": c}], "adjclose": [{"adjclose": c}]},
             "meta": {"regularMarketPrice": px, "regularMarketTime": T(at), "currentTradingPeriod": {"regular": {"start": T(start), "end": T(end)}}}}
    if tz:
        chart["meta"].update(tz)
    got = [(d[5:], round(x, 3)) for d, x, _ in finished(chart, prev, T(now), lambda d: last)][-len(want):]
    ok = got == want; fails += not ok
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


US = [("12-17 14:30", 88.02), ("12-18 14:30", 89.14), ("12-21 14:30", 87.35)]
O = ("12-21 14:30", "12-21 21:00")
case("XLP, dividend day, session open: the real close is kept", US, 88.2488, 87.35, "12-21 18:31", *O, "12-21 18:32", [("12-17", 88.02), ("12-18", 89.14)], 89.12)
case("XLP, dividend day, after the close", US, 88.2488, 87.35, "12-21 21:00", *O, "12-21 22:00", [("12-18", 89.14), ("12-21", 87.35)], 89.12)
case("a bar holding an average gives way to the official close", [("12-17 14:30", 50.0), ("12-18 14:30", 50.6), ("12-21 14:30", 52.0)], 51.2, 52.0, "12-21 18:31", *O, "12-21 18:32", [("12-17", 50.0), ("12-18", 51.2)], 51.19)
EU = [("12-17 08:00", 36.195), ("12-18 08:00", None), ("12-21 08:00", 37.025)]
case("EXV1.DE: Friday's empty bar is filled", EU, 36.65, 37.025, "12-21 16:36", "12-21 08:00", "12-21 16:30", "12-21 18:32", [("12-17", 36.195), ("12-18", 36.65), ("12-21", 37.025)])
HK = [("12-17 01:30", 66.0), ("12-18 01:30", None), ("12-21 01:30", None)]
case("3191.HK: two empty bars, next session not begun", HK, 66.3, 65.76, "12-21 07:53", "12-22 01:30", "12-22 08:10", "12-21 18:32", [("12-17", 66.0), ("12-18", 66.3), ("12-21", 65.76)])
AX = [("12-16 23:00", 8724.4), ("12-17 23:00", 8788.3), ("12-20 23:00", None), ("12-21 05:50", 8875.3)]
case("ASX: the live quote is the same session, not another one", AX, 8788.3, 8875.3, "12-21 05:50", "12-21 23:00", "12-22 05:12", "12-21 18:32", [("12-17", 8788.3), ("12-20", 8875.3)])
# 22 Dec 2026: a session is dated by the day of the place that trades it. ASX opens at 10:00 in Sydney, 23:00 UTC the day before.
SYD = {"exchangeTimezoneName": "Australia/Sydney", "gmtoffset": 39600}
case("ASX, dated in Sydney: Friday 18 and Monday 21", AX, 8788.3, 8875.3, "12-21 05:50", "12-21 23:00", "12-22 05:12", "12-21 18:32", [("12-18", 8788.3), ("12-21", 8875.3)], tz=SYD)
case("no time zone name: Yahoo's offset of the place", AX, 8788.3, 8875.3, "12-21 05:50", "12-21 23:00", "12-22 05:12", "12-21 18:32", [("12-18", 8788.3), ("12-21", 8875.3)], tz={"gmtoffset": 39600})
case("New York, dated in New York: nothing changes", [("12-17 14:30", 10.0), ("12-18 14:30", 11.0)], 10.0, 11.0, "12-18 21:00", "12-18 14:30", "12-18 21:00", "12-19 09:00", [("12-17", 10.0), ("12-18", 11.0)], tz={"exchangeTimezoneName": "America/New_York", "gmtoffset": -18000})
case("ordinary closed day: nothing changes", [("12-17 14:30", 10.0), ("12-18 14:30", 11.0)], 10.0, 11.0, "12-18 21:00", "12-18 14:30", "12-18 21:00", "12-19 09:00", [("12-17", 10.0), ("12-18", 11.0)])
case("159928.SZ: 0.2 % apart, nobody can tell: the bar stays", [("12-17 01:30", 0.725), ("12-18 01:30", 0.7277), ("12-21 01:30", None)], 0.729, 0.724, "12-21 07:00", "12-22 01:30", "12-22 07:00", "12-21 18:32", [("12-18", 0.728), ("12-21", 0.724)], 0.728)
# 25 Dec 2026: Yahoo's quote of the dollar index carried a time (04:59) earlier than the session it closes (bar of 14:30): the close of the 24th was written on the 23rd too, change 0
case("DXY: a quote dated before its own session closes that session, not the one before", [("12-22 05:00", 106.11), ("12-23 05:00", 106.37), ("12-24 14:30", 106.064)], 106.37, 106.06, "12-24 04:59", "12-24 05:00", "12-25 04:59", "12-25 05:15",
     [("12-22", 106.11), ("12-23", 106.37), ("12-24", 106.06)], tz={"exchangeTimezoneName": "America/New_York"})
case("the same with a quote rounded to two decimals on a low price", [("12-23 05:00", 10.37), ("12-24 14:30", 10.064)], 10.37, 10.06, "12-24 04:59", "12-24 05:00", "12-25 04:59", "12-25 05:15", [("12-23", 10.37), ("12-24", 10.06)], tz={"exchangeTimezoneName": "America/New_York"})
NY = {"exchangeTimezoneName": "America/New_York"}
DAY = ("12-24 04:59", "12-24 05:00", "12-25 04:59", "12-25 05:15")
case("the same on a quiet day, a move under 0.1 %", [("12-22 05:00", 106.02), ("12-23 05:00", 106.10), ("12-24 14:30", 106.15)], 106.10, 106.15, *DAY, [("12-22", 106.02), ("12-23", 106.10), ("12-24", 106.15)], tz=NY)
case("the same when the bar of the day before is empty", [("12-22 05:00", 106.11), ("12-23 05:00", None), ("12-24 14:30", 106.064)], 106.37, 106.06, *DAY, [("12-22", 106.11), ("12-23", 106.37), ("12-24", 106.06)], tz=NY)
case("the same on a price near 1, where two decimals hide more than 0.1 %", [("12-23 05:00", 1.2312), ("12-24 14:30", 1.2584)], 1.23, 1.26, *DAY, [("12-23", 1.231), ("12-24", 1.26)], tz=NY)
AVG = [("12-17 14:30", 50.0), ("12-18 14:30", 50.6), ("12-21 14:30", 51.2)]
case("before the opening, a bar that only repeats the last price: the official close still replaces the average", AVG, 50.0, 51.2, "12-18 21:00", "12-21 14:30", "12-21 21:00", "12-21 12:00", [("12-17", 50.0), ("12-18", 51.2), ("12-21", 51.2)])
case("the same with an empty bar for the last session", [AVG[0], ("12-18 14:30", None), AVG[2]], 50.0, 51.2, "12-18 21:00", "12-21 14:30", "12-21 21:00", "12-21 12:00", [("12-17", 50.0), ("12-18", 51.2), ("12-21", 51.2)])
# 23 Dec 2026: XLV was already wrong on the site (+0.01 % for a real +0.41 %, dividend not taken off): +0.5 point landed on the truth.
TRUE = {"xlv": 0.00414, "ixj": 0.003884, "late": 0.02}
judge = lambda x: "NOSRC" if x["id"] == "none" else "DIFF" if abs(x["value"] - TRUE[x["id"]]) > 0.0015 else "STALE" if x["id"] == "late" else "OK"
pool = [{"id": "xlv", "kind": "sector_return", "value": 0.000112}, {"id": "none", "kind": "sector_return", "value": 0.01},
        {"id": "ixj", "kind": "sector_return", "value": 0.003884}, {"id": "late", "kind": "sector_return", "value": 0.02}]
put, aside = plant(pool, 2, judge)
for name, got, want in [("planted only on figures the audit finds right before", [x["id"] for x in put], ["ixj", "late"]), ("the others are said, not hidden", aside, ["xlv", "none"]),
                        ("every plant is then caught", [judge(x) for x in put], ["DIFF", "DIFF"]), ("the published figures are not touched", pool[2]["value"], 0.003884),
                        ("a close moves by 2 %", plant([{"id": "ixj", "kind": "sector_close", "value": 100.0}], 1, lambda x: "OK")[0][0]["value"], 102.0)]:
    ok = got == want; fails += not ok; print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")
# 23 Dec 2026. A session that Yahoo lists without a close did not exist for the audit: a change over two sessions passed for one day's
# (EXV1.DE +2.29 % for about +1.02 %), and right figures were called wrong (3191.HK). The whole script runs here, on a false site and a false Yahoo.
import json, runpy, tempfile, time
from datetime import date, timedelta
import curl_cffi.requests as web

DAYS = [d for d in (date.today() - timedelta(days=k) for k in range(70, 0, -1)) if d.weekday() < 5]      # sessions, up to yesterday's
at = lambda d, h=8: int(datetime(d.year, d.month, d.day, h, tzinfo=timezone.utc).timestamp())


class Reply:
    status_code, text = 200, ""
    def __init__(self, j): self.j = j
    def raise_for_status(self): pass
    def json(self): return self.j


def audit(funds):
    """{id: (verdict, note)}. funds: ticker → (closes of the last sessions, previous close, published close, its day as a rank from the end, returns)"""
    bars = {}
    for t, (last, *_, extra) in funds.items():
        b = [(d, 30.0) for d in DAYS[:-len(last)]] + list(zip(DAYS[-len(last):], last))
        for d, c in extra.items(): b = sorted([x for x in b if x[0] != d] + [(d, c)])
        bars[t] = b
    def get(url, **_):
        if "/facts/market" in url: return Reply({k: [] for k in ("indicators", "rates", "fx", "indices")})
        if "/facts/watchlist" in url: return Reply({"rows": []})
        if "/facts/sectors" in url:
            return Reply({"source": "Yahoo", "as_of": DAYS[-1].isoformat(), "sectors": [{"sector": t, "regions": {"EU": {"etf": t, "close": c, "returns": r, **({"close_date": DAYS[k].isoformat()} if k else {})}}} for t, (_, _, c, k, r, _) in funds.items()]})
        if "/chart/" not in url: return Reply({"rates": {}})
        t = url.split("/chart/")[1].split("?")[0]; b = [x for x in bars[t] if "range=1d" not in url or x[0] == DAYS[-1]]; five = "interval=5m" in url
        c = [x[1] if x[1] or not five else 36.7 for x in b]                                       # a session without a daily close did trade
        return Reply({"chart": {"result": [{"timestamp": [at(x[0]) for x in b], "indicators": {"quote": [{"close": c}], "adjclose": [{"adjclose": c}]},
                      "meta": {"currency": "USD", "chartPreviousClose": funds[t][1], "regularMarketPrice": b[-1][1], "regularMarketTime": at(b[-1][0], 16), "currentTradingPeriod": {"regular": {"start": at(DAYS[-1]), "end": at(DAYS[-1], 16)}}}}]}})
    class Session:
        def __init__(self, **_): self.get = get
    old = web.get, web.Session, sys.argv; out = Path(tempfile.mkdtemp()) / "a.json"
    web.get, web.Session, sys.argv = get, Session, ["audit_values.py", "--site", "http://false", "--out", str(out)]
    try: runpy.run_path(str(Path(__file__).resolve().parent.parent / "scripts/audit_values.py"), run_name="__main__")
    except SystemExit: pass
    finally: web.get, web.Session, sys.argv = old
    return {r["id"].split(".", 1)[1]: (r["verdict"], r["check"]) for r in json.loads(out.read_text(encoding="utf-8"))}


EXV1, two = [36.195, None, 37.025, 37.275], 37.025 / 36.195 - 1
sunday = max(d for d in (date.today() - timedelta(days=k) for k in range(1, 15)) if d.weekday() == 6 and d > DAYS[0] and any(x > d for x in DAYS)); monday = min(x for x in DAYS if x > sunday); k = DAYS.index(monday) - len(DAYS)
MONDAY = "STALE" if (date.today() - monday).days > 4 else "OK"          # at the weekend that Monday is past MAX_LATE_DAYS: checked, then called late
flat = lambda n: [30.0 + i / 10 for i in range(n)]
R = audit({"TWO.DE": (EXV1, 37.025, 37.025, -2, {"chg_pct": two}, {}), "NODATE.DE": (EXV1, 37.025, 37.025, 0, {"chg_pct": two}, {}), "STORED.DE": (EXV1, 37.025, 37.025, -2, {"chg_pct": 37.025 / 36.65 - 1}, {}),
           "KNOWN.DE": (EXV1[:3], 36.65, 37.025, -1, {"chg_pct": 37.025 / 36.65 - 1}, {}), "WRONG.DE": (EXV1[:3], 36.65, 37.025, -1, {"chg_pct": two}, {}),
           "EMPTY.DE": ([36.6, 36.195, None, 37.025], 36.6, 36.65, -2, {"chg_pct": 36.65 / 36.195 - 1}, {}), "FULL.DE": ([36.195, 36.65, 37.025], 36.65, 37.025, -1, {"chg_pct": 37.025 / 36.65 - 1}, {}),
           "SUNDAY": (flat(12), flat(12)[-2], flat(12)[k], k, {"chg_pct": flat(12)[k] / flat(12)[k - 1] - 1}, {sunday: None})})
for name, key, want in [
    ("empty_session: a change over two sessions is never OK", "TWO.DE.EU.chg_pct", "NOSRC"), ("empty_session: nor when the site gives no date", "NODATE.DE.EU.chg_pct", "NOSRC"),
    ("empty_session: the right change is not called wrong either: nobody can check it", "STORED.DE.EU.chg_pct", "NOSRC"),
    ("empty_session: with the official previous close, the right change is OK", "KNOWN.DE.EU.chg_pct", "OK"), ("empty_session: and the change over two sessions is a gap", "WRONG.DE.EU.chg_pct", "DIFF"),
    ("empty_session: a close of the empty session itself cannot be checked, its previous close being an older one", "EMPTY.DE.EU.close", "NOSRC"), ("empty_session: nor its change", "EMPTY.DE.EU.chg_pct", "NOSRC"),
    ("full bars: judged as before", "FULL.DE.EU.chg_pct", "OK"), ("an empty Sunday bar (dollar index) is not a session", "SUNDAY.EU.chg_pct", MONDAY)]:
    ok = R[key][0] == want; fails += not ok; print("✓" if ok else "✗", name, "" if ok else f"got {R[key]}, want {want}")
ok = DAYS[-3].isoformat() in R["TWO.DE.EU.chg_pct"][1]; fails += not ok; print("✓" if ok else "✗", "empty_session: the note names the empty day", "" if ok else R["TWO.DE.EU.chg_pct"][1])
print(f"audit_values: {'all good' if not fails else str(fails) + ' to fix'}")
sys.exit(1 if fails else 0)

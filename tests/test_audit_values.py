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
print(f"audit_values: {'all good' if not fails else str(fails) + ' to fix'}")
sys.exit(1 if fails else 0)

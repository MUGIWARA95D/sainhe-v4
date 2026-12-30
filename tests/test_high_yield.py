"""High-yield spreads: their own past, never a level of ours.   python tests/test_high_yield.py
27 Dec 2026, owner: « Fais la B degage le stress […] c trop Arbitraire »."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import decks
import high_yield_past as hy
import schema

fails = n = 0


def check(name, got, want):
    global fails, n
    ok = got == want; fails += not ok; n += 1
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


# 600 made-up days at 3.00 %, one at 5.00 %, one at 2.00 %, one holiday: average (1800 + 5 + 2) / 602 = 3.0017 %
days = [f"D{i:03},3.00" for i in range(600)] + ["HIGH,5.00", "HOLIDAY,", "LOW,2.00"]
got = hy.past("observation_date,X\n" + "\n".join(days) + "\n")
check("lowest, average and highest, in basis points, with their days", got, {"from": "D000", "to": "LOW", "days": 602, "low": 200, "low_date": "LOW", "average": 300, "high": 500, "high_date": "HIGH"})
try: hy.past("observation_date,X\nD1,3.00\n"); check("a cut answer is refused", "accepted", "refused")
except ValueError: check("a cut answer is refused", "refused", "refused")

M = {m["key"]: m for m in schema.MACRO_METRICS if m["key"].startswith("hy_oas")}
check("the three spreads have a past and no threshold", {k: (m["thresholds"], m["past"]["low"] < m["past"]["average"] < m["past"]["high"]) for k, m in M.items()}, {k: (None, True) for k in hy.SERIES})
check("the file is the one its script writes", {k: v["id"] for k, v in schema.HY["series"].items()}, hy.SERIES)
check("and so are the older peaks", schema.HY["peaks"], json.loads(json.dumps(hy.PEAKS)))
fact = {"unit": "bps", "value": 271.0, "display": "271 bps", "source": "FRED", "as_of": "2026-12-27", "observation_date": "2026-12-23"}
card = decks.macro_card({**fact, "past": {**got, "from": "2023-12-26", "to": "2026-12-23"}}, "US", "what")
check("the card shows the past, with its period", (card["t"], card["tl"]), ([["lowest", 200], ["average", 300], ["highest", 500]], "26 Dec 2023 to 23 Dec 2026"))
check("a figure with marks keeps them", decks.macro_card({**fact, "thresholds": {"high": 30}}, "VIX", "what")["t"], [["high", 30]])

learn = (ROOT / "templates/partials/learn/_topics_dashboard.html").read_text(encoding="utf-8")
topics = [learn[m.start():].split("lrn-row-")[0] for m in re.finditer(r"The High-Yield Option-Adjusted|The three HY OAS cards", learn)]
check("Learn: neither « stress » nor a mark for high yield", [bool(re.search(r"stress|threshold|[<>]\s?\d{3}bp|&[lg]t;\d{3}bp", t, re.I)) for t in topics], [False, False])
print(f"high yield: {n - fails}/{n}"); sys.exit(1 if fails else 0)

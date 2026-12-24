"""Implied growth on the last four quarters.   python tests/test_last_quarters.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from last_quarters import add, last_quarters

bad = 0


def check(what, got, want=True):
    global bad
    ok = got == want
    bad += not ok
    print("✓" if ok else "✗", what, "" if ok else f"got {got!r}, want {want!r}")


row = {"ticker": "X", "wacc": .08, "implied_growth": .03, "rdcf": {"ev": 1000.0, "fcf_adj": 40.0}}
ttm = lambda f, **k: {"ttm": {"available": True, "fcf_adj": f, "period_end": "2026-09-30", **k}}
q = last_quarters(row, ttm(50.0))
check("(0.08 × 1000 − 50) / (1000 + 50)", (q["implied_growth"], q["why"], q["period_end"]), (round(30 / 1050, 6), None, "2026-09-30"))
g = q["implied_growth"]
check("put back in the formula, it gives the enterprise value", abs(50 * (1 + g) / (.08 - g) - 1000) < .05)
for f in (0, -5.0):
    q = last_quarters(row, ttm(f))
    check(f"a cash flow of {f}: N/D, and why", (q["implied_growth"], "below zero" in q["why"]), ("N/D", True))
for r in ("secondary source: quarterly statements not used", "no 10-Q after the last annual report", "foreign private issuers file no 10-Q", "European issuers publish half-year reports", None):
    q = last_quarters(row, {"ttm": {"available": False, "reason": r}} if r else {})
    check(f"no quarterly accounts ({r}): N/D, and why in few words", (q["implied_growth"], 0 < len(q["why"]) <= 60), ("N/D", True))
q = last_quarters({"implied_growth": "N/D", "wacc": .08, "rdcf": {"ev": None}}, ttm(50.0))
check("no enterprise value: the first reason is named, not a second one", (q["implied_growth"], q["why"]), ("N/D", "same reason as for the last year"))
# on the figures of the day: what must hold whatever the day
S = ROOT / "data/stock"
v = add(json.loads((S / "valuation_map.json").read_text(encoding="utf-8")), lambda t: json.loads((S / f"{t}_report.json").read_text(encoding="utf-8")))
check("every company has the figure or its reason, never both, never neither", [r["ticker"] for r in v["rows"] if (r["last_quarters"]["implied_growth"] == "N/D") != bool(r["last_quarters"]["why"])], [])
check("with the cash flow of the year, the same formula gives the engine's own figure", [r["ticker"] for r in v["rows"] if isinstance(r["implied_growth"], float) and abs(
    last_quarters(r, ttm(r["rdcf"]["fcf_adj"]))["implied_growth"] - r["implied_growth"]) > 2e-5], [])
check("a larger cash flow means a lower growth assumed", [r["ticker"] for r in v["rows"] if isinstance(r["last_quarters"]["implied_growth"], float) and isinstance(r["implied_growth"], float)
                                                         and (r["last_quarters"]["fcf_adj"] > r["rdcf"]["fcf_adj"]) != (r["last_quarters"]["implied_growth"] < r["implied_growth"])], [])
print("last quarters:", "all passed" if not bad else f"{bad} failed")
sys.exit(1 if bad else 0)

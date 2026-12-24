"""What a reader or a program sees never carries the inside name of an indicator, nor a date later than the data.   python tests/test_text_labels.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import facts
import schema
from ai_layer import MACRO_LABELS

bad = 0


def check(what, got, want):
    global bad
    ok = got == want
    bad += not ok
    print("✓" if ok else "✗", what, "" if ok else f"got {got!r}, want {want!r}")


check("every indicator of the text pages has a name in words", [m["key"] for m in schema.MACRO_METRICS if m["key"] not in MACRO_LABELS], [])
f = lambda day: {"as_of": {"price": day}}
check("valuations are as old as their prices, not dated by the run that follows", facts._valuation_asof({"A": f("2026-12-23"), "B": f("2026-12-23"), "C": f("2026-12-22"), "D": f(None)}), "2026-12-23")
check("one market open on a holiday does not speak for the others", facts._valuation_asof({"A": f("2026-12-25"), **{k: f("2026-12-24") for k in "BCDE"}}), "2026-12-24")
print("labels and dates:", "all passed" if not bad else f"{bad} failed")
sys.exit(1 if bad else 0)

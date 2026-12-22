"""A figure that rounds to zero is written without a sign (API, MCP, texts of the boxes).   PYTHONPATH=. py tests/test_zero_sign.py"""
import sys

from boxes._base import fmt_pct
from facts import display

bad = 0
for got, want in [(display(-0.00001, "fraction"), "0.00%"), (display(0.00001, "fraction"), "0.00%"), (display(-0.0004, "percent"), "0.000%"), (display(0.004, "pct_points"), "0.00 pts"),
                  (display(-0.004, "pct_points"), "0.00 pts"), (display(-0.0123, "fraction"), "−1.23%"), (display(-0.45, "pct_points"), "−0.45 pts"), (display(0.45, "pct_points"), "+0.45 pts"),
                  (display(-0.001, "percent"), "−0.001%"), (fmt_pct(-0.00001), "0.00%"), (fmt_pct(0.0234), "+2.34%"), (fmt_pct(-0.0234), "-2.34%")]:
    if got != want: bad += 1; print("✗", got, "instead of", want)
print("zero sign: all good" if not bad else f"zero sign: {bad} to fix"); sys.exit(bool(bad))

"""The Shiller CAPE comes from its author's own workbook, last month built on published prices only (23 Dec 2026).
   python tests/test_cape.py [--live]"""
import sys
from datetime import date
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import xlrd
import fetch_macro_liquidity as f
bad = 0
def check(what, got, want=True):
    global bad; ok = got == want; bad += not ok; print("✓" if ok else "✗", what, "" if ok else f"got {got}, want {want}")
class Sheet:
    """The end of the real file of December 2026, in the shape xlrd gives it."""
    def __init__(self, note, last=38.33): self.rows = [["", "Cyclically", "CAPE"], ["Date", "P", "CAPE"], [1871.01, 4.44, "NA"], [2026.09, 7669.41, 40.34], [2026.1, 7726.69, 40.27], [2026.11, 7390.2, 38.37], [2026.12, 7405.98, last], ["", "Dec price is Dec 3rd close", note]]; self.nrows = len(self.rows)
    def row_values(self, r): return self.rows[r]
    def cell_value(self, r, c): return self.rows[r][c]
real = xlrd.open_workbook
def read(*a):
    xlrd.open_workbook = lambda **k: type("B", (), {"sheet_by_name": lambda s, n: Sheet(*a)})()
    try: return f.cape_from_workbook(b"")
    finally: xlrd.open_workbook = real
check("the months whose consumer prices are estimated are left out", read("Nov/Dec CPI estimated"), (40.27, "2026-10-31"))
check("one estimated month", read("Dec CPI estimated"), (38.37, "2026-11-30"))
check("nothing estimated: the last month", read(""), (38.33, "2026-12-31"))
check("an impossible figure is refused", read("", 412.0), None)
if "--live" in sys.argv:
    v = f._cape_shiller(); print(v)
    check("live: between 10 and 60, less than 100 days old", bool(v) and 10 < v[0] < 60 and (date.today() - date.fromisoformat(v[1])).days < 100)
print("cape:", "all passed" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)

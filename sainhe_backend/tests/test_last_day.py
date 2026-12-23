"""A close that Yahoo has not given yet is not a day without a move (23 Dec 2026: Safran and Rolls-Royce at 0 % on 21 Dec).
    python tests/test_last_day.py        (from sainhe_backend/, no network)"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pandas as pd
import portfolio_runner as pr

bad = 0
def ok(name, got, want):
    global bad
    bad += got != want; print(("✓ " if got == want else "✗ ") + name + ("" if got == want else f"  got {got}, want {want}"))

D = pd.bdate_range("2026-12-01", "2026-12-22")
S = lambda last, missing=(): pd.Series(1.0, index=[d for d in D if d <= pd.Timestamp(last) and str(d.date()) not in missing])
end = lambda **k: str(pr.last_common_day(k, D).date())
ok("every place is up to date: nothing is cut", end(SPY=S("2026-12-22"), PAR=S("2026-12-22")), "2026-12-22")
ok("Paris is two days late: all stop on the last common day", end(SPY=S("2026-12-22"), PAR=S("2026-12-18")), "2026-12-18")
ok("a hole in the middle, the next close known: nothing is cut", end(SPY=S("2026-12-22"), PAR=S("2026-12-22", ("2026-12-18",))), "2026-12-22")
ok("a price frozen for weeks does not hold the others back", end(SPY=S("2026-12-22"), GAZP=S("2026-12-02")), "2026-12-22")
sunday = pd.Series(1.0, index=list(D[:-2]) + [pd.Timestamp("2026-12-20")])
ok("a place whose last close is a Sunday counts for the Friday before", end(SPY=S("2026-12-22"), RIYADH=sunday), "2026-12-18")
src = open(pr.__file__, encoding="utf-8").read(); m = src[src.index("def main("):]
ok("the runner cuts before it computes or exports anything", m.index("last_common_day(") < m.index("closes = {t: s.loc[HISTORY_START:]") < m.index("export_lab_data("), True)
sys.exit(1 if bad else 0)

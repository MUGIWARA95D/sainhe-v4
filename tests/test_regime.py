"""The Regime chip: VIX and yield curve, nothing else; N/D when one is missing.   python tests/test_regime.py
28 Dec 2026, owner: the high-yield spread leaves it, its marks (400 and 600 bps) were arbitrary."""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from boxes.box_05_rotation import _fetch_regime

fails = n = 0
for vix, curve, want in ((14.8, .70, "RISK-ON"), (19.99, .01, "RISK-ON"), (20, .70, "NEUTRAL"), (14.8, 0, "NEUTRAL"), (14.8, -.5, "NEUTRAL"), (30, .70, "NEUTRAL"), (30.01, .70, "RISK-OFF"), (35, -1, "RISK-OFF"),
                         (None, .70, "N/D"), (14.8, None, "N/D"), (None, None, "N/D")):
    con = sqlite3.connect(":memory:"); con.execute("CREATE TABLE macro_bandeau (ts, vix, yield_curve)")
    con.execute("INSERT INTO macro_bandeau VALUES ('2026-12-28', ?, ?)", (vix, curve)); got = _fetch_regime(con)
    ok = got["label"] == want and set(got) == {"label", "vix", "curve"}; fails += not ok; n += 1
    print("✓" if ok else "✗", f"VIX {vix}, curve {curve}: {got}", "" if ok else f"want {want}")
ok = _fetch_regime((lambda c: (c.execute("CREATE TABLE macro_bandeau (ts, vix, yield_curve)"), c)[1])(sqlite3.connect(":memory:")))["label"] == "N/D"; fails += not ok; n += 1
print("✓" if ok else "✗", "no reading at all: N/D")
print(f"regime: {n - fails}/{n}"); sys.exit(1 if fails else 0)

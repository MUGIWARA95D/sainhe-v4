"""The company cards carry every fact they show, with its unit.   python tests/test_decks.py
23 Dec 2026: a comment written in the middle of a line swallowed « "c": currency ». Fanuc's 6,034 yen were shown as dollars on night,
and every test passed: none compared a card with the file it is made from."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import decks

fails = n = 0


def check(name, got, want):
    global fails, n
    ok = got == want; fails += not ok; n += 1
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


ROWS = [{"ticker": t, "price": p, "currency": c, "implied_growth": .03, "sgr": .05, "sgr_status": "ok", "roic_years_above_wacc": "4/5", "wacc": .08,
         "epv_vs_price_pct": -12.5, "source": "SEC EDGAR 10-K", "fiscal_year_end": "2025-12-31"} for t, p, c in (("KO", 70.5, "USD"), ("6954.T", 6034.0, "JPY"), ("NESN.SW", 85.91, "CHF"))]
with tempfile.TemporaryDirectory() as d:
    data = Path(d) / "data"; (data / "stock").mkdir(parents=True)
    (data / "stock/valuation_map.json").write_text(json.dumps({"as_of": "2026-12-23", "rows": ROWS}), encoding="utf-8")
    for r in ROWS: (data / f"stock/{r['ticker']}_report.json").write_text(json.dumps({"meta": {"price_date": "2026-12-22"}}), encoding="utf-8")
    decks.build(Path(d)); got = {c["t"]: c for c in json.loads((data / "decks.json").read_text(encoding="utf-8"))["companies"]}
for card, field in {"p": "price", "c": "currency", "ig": "implied_growth", "sg": "sgr", "w": "wacc", "ep": "epv_vs_price_pct", "ro": "roic_years_above_wacc", "s": "source", "fy": "fiscal_year_end"}.items():
    check(f"« {field} » reaches the card, for each company", {t: c.get(card) for t, c in got.items()}, {r["ticker"]: r[field] for r in ROWS})
check("the day of the price", {c.get("pd") for c in got.values()}, {"2026-12-22"})
print(f"decks: {n - fails}/{n}"); sys.exit(1 if fails else 0)

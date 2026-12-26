"""The first screen of the Dashboard says what its seven sections say, dates every figure, and says N/D with a reason.   python tests/test_first_screen.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import first_screen as F
from config import PAGES

bad = 0


def case(name, got, want):
    global bad
    ok = got == want; bad += not ok
    print("✓" if ok else "✗", name, "" if ok else f"→ {got}, want {want}")


NAV = next(p for p in PAGES if p["id"] == "dashboard")["nav"]
FULL = {
    "box_01_macro": {"ts": "2026-12-26T04:50:00Z", "erp": {"valeur": -0.00574, "pe_read_at": "2026-12-24T22:10:00Z"}},
    "box_02_indices": {"par_region": {"USA": [{"ticker": "^IXIC", "chg_pct": .5}, {"ticker": "^GSPC", "chg_pct": 0.0071, "change_days": "23 → 24 Dec"}]}},
    "box_03_news": {"total": 12, "map": {"headlines": [{"titre": "First", "source": "Paper", "ts_pub": "2026-12-25T23:30:00Z"}, {"titre": "Second", "source": "Other"}]}},
    "box_04_sectors": {"secteurs": [{"nom": "A", "regions": {"MONDE": {"ticker": "A1", "chg_pct": 0.01}}}, {"nom": "B", "regions": {"MONDE": {"ticker": "B1", "chg_pct": -0.02}}},
                                    {"nom": "C", "regions": {"MONDE": None}}, {"nom": "D", "regions": {"MONDE": {"ticker": "D1", "chg_pct": 0.00001}}}],
                       "price_dates": {"A1": "2026-12-24", "B1": "2026-12-26"}, "change_days": {"B1": "25 → 26 Dec"}},
    "box_05_rotation": {"breadth": {"count_above": 24, "count_total": 55}},
    "box_06_portfolio": {"tickers": [{"above_dma200": 1, "price_date": "2026-12-24"}, {"above_dma200": 0, "price_date": "2026-12-23"}, {"above_dma200": None, "price_date": "2026-11-25", "price_stale": True}]},
}
MAP = {"companies": [{"read_on": "2026-12-20"}, {"read_on": "2026-12-24"}]}
rows = lambda data, m=MAP: {r["name"]: (r["figure"], r["says"], r["days"]) for r in F.rows(lambda k: data.get(k, {}), m, NAV)}

r = rows(FULL)
case("the seven sections, in the order of the menu", list(r), [n["label"] for n in NAV])
case("macro: under its mark, both readings dated", r["Macro"], ("−0.57%", "yield gap, under the 1% mark", "read 24–26 Dec"))
case("indices: the S&P 500, not another one", r["Indices"], ("S&P 500 +0.71%", "last close, against the one before", "23 → 24 Dec"))
case("news: the newest, on its day in Paris", r["News"], ("First", "Paper · 12 on 26 Dec", ""))
case("valuation: widest move whatever its sign; a flat sector is not up", r["Valuation"], ("B −2.00%", "widest move, 1 of 3 up", "25 → 26 Dec"))
case("rotation", r["Rotation"], ("24 of 55", "funds above their 200-day average", "24–26 Dec"))
case("portfolio: counted as in its section, a frozen price does not date it", r["Portfolio"], ("1 of 3", "above their 200-day average", "23–24 Dec"))
case("ownership", r["Ownership"], ("2 companies", "and what each one owns", "read 24 Dec"))

mark = lambda v: rows({"box_01_macro": {"erp": {"valeur": v}}})["Macro"][:2]
case("on the lower mark: between", mark(.01), ("1.00%", "yield gap, between 1% and 2%"))
case("on the upper mark: above", mark(.02), ("2.00%", "yield gap, above the 2% mark"))
case("a zero has no sign", F._pct(-0.00001), "0.00%")
case("two years", F._span(["2027-01-02", "2026-12-30"]), "30 Dec – 2 Jan")

e = rows({}, {})
case("nothing read: N/D everywhere but the news, which can be empty", [k for k, v in e.items() if v[0] != "N/D"], ["News"])
case("each N/D says why, without a date", all(v[1] and not v[2] for v in e.values()), True)
print("first screen:", "all good" if not bad else f"{bad} to fix")
sys.exit(1 if bad else 0)

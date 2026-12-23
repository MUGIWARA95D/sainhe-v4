"""A sector figure carries the day of its own close, and its day change names the two days compared.   python tests/test_sector_dates.py

22 Dec 2026: the sector cards said 22 Dec (the build) over closes of 21, 18 and 17 Dec, and EXV1.DE published +2.29 % as the change
of one day while it ran from 17 to 21 Dec (Yahoo had left 18 Dec empty; the real one-day figure was about +1.02 %)."""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ai_layer
import decks
import facts
from boxes import box_04_sectors, box_05_rotation
from boxes._base import day_span
from config import SECTOR_TICKERS
from render_html import _envelope
from scripts import db_init

SECTOR, BUILD = "Finance & Transac.", "2026-12-22 18:51 UTC"
T = SECTOR_TICKERS[SECTOR]
CLOSES = {T["MONDE"]: [("2026-12-18", 100), ("2026-12-21", 101)], T["USA"]: [("2026-12-18", 100), ("2026-12-21", 101)],
          T["EU"]: [("2026-12-16", 35.445), ("2026-12-17", 36.195), ("2026-12-21", 37.025)],      # 18 Dec missing
          T["ASIE"]: [("2026-12-16", 1.349), ("2026-12-17", 1.3563)]}                             # its last close is older
fails = n = 0


def check(name, got, want):
    global fails, n
    ok = got == want; fails += not ok; n += 1
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


con = sqlite3.connect(":memory:"); con.executescript(db_init.DDL)
for t, rows in CLOSES.items():
    con.execute("INSERT INTO ticker_info (ticker, nom, type, region, secteur, devise) VALUES (?,?,'etf_sector','USA','x','USD')", (t, t))
    con.executemany("INSERT INTO prices (ticker, date, close) VALUES (?,?,?)", [(t, d, c) for d, c in rows])
    con.execute("INSERT INTO snapshot (ticker, close, chg_pct, ret_3m, ts_update) VALUES (?,?,?,0.1,'2026-12-22T18:51:00Z')", (t, rows[-1][1], rows[-1][1] / rows[-2][1] - 1))
with tempfile.TemporaryDirectory() as d:
    data = Path(d) / "data"; data.mkdir()
    sec, rot = box_04_sectors.render(con)["data"], box_05_rotation.render(con)["data"]
    for f, x in (("sectors", sec), ("rotation", rot)):
        (data / f"{f}.json").write_text(json.dumps(_envelope(f, x, {}, BUILD)), encoding="utf-8")
    facts.build(Path(d), BUILD, False, [])
    decks.build(Path(d))
    load = lambda f: json.loads((data / f).read_text(encoding="utf-8"))
    deck, fact = load("decks.json"), load("facts/sectors.json")
    table = next(t for t in ai_layer.dashboard_tables(data)[1] if t.caption.startswith("Sectors"))

card = next(s for s in deck["sectors"] if s["n"] == SECTOR)["r"]
check("cards: each fund has the day of its own close", {z: c.get("d") for z, c in card.items()}, {"MONDE": "2026-12-21", "USA": "2026-12-21", "EU": "2026-12-21", "ASIE": "2026-12-17"})
check("cards: the common date is a day of closes, not of the build", deck["sectors_as_of"], "2026-12-21")
check("sectors.json: the day before the last close", sec.get("previous_price_dates"), {t: r[-2][0] for t, r in sorted(CLOSES.items())})
check("sector box: a change over a hole names its two days", sec.get("change_days", {}).get(T["EU"]), "17 → 21 Dec")
check("sector box: a week-end needs no rule, its days are named too", sec.get("change_days", {}).get(T["USA"]), "18 → 21 Dec")
check("rotation box: the same two days", {z: rot["grid"][z][SECTOR].get("change_days") for z in T}, {"MONDE": "18 → 21 Dec", "USA": "18 → 21 Dec", "EU": "17 → 21 Dec", "ASIE": "16 → 17 Dec"})
regions = next(s for s in fact["sectors"] if s["sector"] == SECTOR)["regions"]
check("API and MCP: the two days beside the change", {z: (r.get("close_date"), r.get("previous_close_date")) for z, r in regions.items()},
      {"MONDE": ("2026-12-21", "2026-12-18"), "USA": ("2026-12-21", "2026-12-18"), "EU": ("2026-12-21", "2026-12-17"), "ASIE": ("2026-12-17", "2026-12-16")})
check("the formula did not move", round(regions["EU"]["returns"]["chg_pct"], 4), 0.0229)
row = dict(zip(table.headers, next(r for r in table.rows if r[0] == SECTOR)))
check("text table: the two days beside the change", (row["Day"], row.get("Closes compared")), ("+1.00%", "2026-12-18 → 2026-12-21"))
check("two months, two years, one close only", [day_span("2026-11-30", "2026-12-01"), day_span("2026-12-30", "2027-01-04"), day_span(None, "2026-12-21"), day_span(None, None)],
      ["30 Nov → 1 Dec", "30 Dec 2026 → 4 Jan 2027", "21 Dec", None])
print(f"days of the sector figures: {n - fails}/{n}"); sys.exit(1 if fails else 0)

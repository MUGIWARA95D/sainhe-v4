"""Two figures left empty although their own publisher gives them (23 Dec 2026).   PYTHONPATH=. python tests/test_macro_official.py

China M2: « no free source since 2019 » was true of FRED only; the People's Bank of China writes the yearly change in each
monthly Financial Statistics Report. Emerging P/E: Yahoo gives 4.4 for VWO (impossible, dropped); Vanguard, which runs the
fund, gives its own ratio with its month-end. Extracts below are the published texts."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import schema
from scripts.fetch_macro_liquidity import CARRY, _pboc_latest, _pboc_m2, _vanguard_pe

fails = n = 0


def check(name, got, want):
    global fails, n
    ok = got == want; fails += not ok; n += 1
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


INDEX = ('<li><a href="/en/3688247/3688978/3709137/index.html">Financial Statistics Reports</a></li>'
         '<a href="/en/3688247/3688978/3709137/2026121811005357789/index.html" title="x">Financial Statistics Report (November&nbsp;2026)</a>'
         '<a href="/en/3688247/3688978/3709137/2026111713594664567/index.html">Financial Statistics Report (October&nbsp;2026)</a>')
U = "https://www.pbc.gov.cn/en/3688247/3688978/3709137/"
check("the newest report of the list", _pboc_latest(INDEX), (U + "2026121811005357789/index.html", 2026))
check("a list without report", _pboc_latest("<a href='x'>Data</a>"), None)
T = "3. Broad money rose by 7.1 percent</p><p>At end-November, broad money supply (M2) stood at RMB361.04 trillion, rising by 7.1&nbsp;percent year on year. Narrow money supply (M1), at RMB117.67 trillion, grew by 4.2 percent year on year."
check("November 2026: 7.1 %, as published", _pboc_m2(T, 2026), (7.1, "2026-11"))
check("a whole number (June 2026: 8 percent)", _pboc_m2(T.replace("7.1&nbsp;percent", "8 percent").replace("November", "June"), 2026), (8.0, "2026-06"))
check("a fall keeps its sign", _pboc_m2(T.replace("rising by", "falling by"), 2026), (-7.1, "2026-11"))
check("a verb never seen: nothing rather than a guessed sign", _pboc_m2(T.replace("rising by", "moving by"), 2026), None)
check("M1 is never taken for M2", _pboc_m2(T.split("</p><p>At")[0] + " Narrow money supply (M1), at RMB117.67 trillion, grew by 4.2 percent year on year.", 2026), None)

V = {"equityCharacteristic": {"fund": {"priceEarningsRatio": "14.6x", "priceEarningsRatioDate": "2026-11-30T00:00:00-05:00"}}}
check("Vanguard: 14.6 at 30 November", _vanguard_pe(V), (14.6, "2026-11-30"))
for bad in ({}, {"equityCharacteristic": {"fund": {"priceEarningsRatio": "—", "priceEarningsRatioDate": "2026-11-30"}}}, {"equityCharacteristic": {"fund": {"priceEarningsRatio": "14.6x"}}},
            {"equityCharacteristic": {"fund": {"priceEarningsRatio": "4.4x", "priceEarningsRatioDate": "2026-11-30"}}}):
    check("unreadable, undated or implausible: empty", _vanguard_pe(bad), None)
from scripts.fetch_macro_liquidity import _recent
import datetime as _d
check("a page that stopped moving is not published for ever", [_recent("2026-11", _d.date(2026, 12, 23)), _recent("2026-06", _d.date(2026, 12, 23)), _recent("2026-11-30", _d.date(2026, 12, 23)), _recent("2027-01-31", _d.date(2026, 12, 23))], [True, False, True, False])
check("both are published with their own date", [m.get("date_path") for m in schema.MACRO_METRICS if m["key"] in ("china_m2_yoy", "pe_em")], [("liq", "china_m2_date"), ("liq", "pe_em_date")])
check("a silent day keeps the dated figure, like every monthly series", sorted((v[0], d) for v, d, _ in CARRY if v[0] in ("china_m2_yoy", "pe_em")), [("china_m2_yoy", "china_m2_date"), ("pe_em", "pe_em_date")])
print(f"official macro sources: {n - fails}/{n}"); sys.exit(1 if fails else 0)

"""Lowest, average and highest high-yield spread of the last three years, one line per region → data/high_yield.json.

    py scripts/high_yield_past.py          by hand, four times a year with RESULTS_DATES (config.py)

Why three years: since April 2026 FRED only serves the last three years of the ICE BofA indices, so no longer average can be computed from the
source. The two older peaks of the United States are published by the CFA Institute; they are copied here with their address.
No agreed level from which a spread is abnormal was found: SAINHE sets none (owner, 27 Dec 2026: « trop arbitraire »).
"""
import csv
import io
import json
import sys
from datetime import date
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent.parent / "data" / "high_yield.json"
SERIES = {"hy_oas_us": "BAMLH0A0HYM2", "hy_oas_eu": "BAMLHE00EHYIOAS", "hy_oas_em": "BAMLEMHBHYCRPIOAS"}
URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
MIN_DAYS = 600                                                   # about 780 closes in three years: far fewer = a cut answer, not a history
PEAKS = {"source": "CFA Institute, Enterprising Investor, Martin Fridson, 2 June 2025 (ICE BofA US High Yield Index)",
         "url": "https://rpc.cfainstitute.org/blogs/enterprising-investor/2025/think-weve-seen-the-last-1000-bps-high-yield-spread-think-again",
         "us": [{"when": "2008–2009", "bp": 2147}, {"when": "23 March 2020", "bp": 1087}],
         "other_reading": "Copies of the FRED series give 2,182bp in December 2008."}


def past(text: str) -> dict:
    """The CSV of FRED (percent, empty on a holiday) → low, average and high in basis points, with their days."""
    rows = [(r[0], float(r[1]) * 100) for r in list(csv.reader(io.StringIO(text)))[1:] if len(r) == 2 and r[1] not in ("", ".")]
    if len(rows) < MIN_DAYS:
        raise ValueError(f"only {len(rows)} days")
    low, high = min(rows, key=lambda r: r[1]), max(rows, key=lambda r: r[1])
    return {"from": rows[0][0], "to": rows[-1][0], "days": len(rows), "low": round(low[1]), "low_date": low[0],
            "average": round(sum(v for _, v in rows) / len(rows)), "high": round(high[1]), "high_date": high[0]}


def main():
    series = {}
    for k, i in SERIES.items():
        r = requests.get(URL + i, timeout=40)
        r.raise_for_status()
        series[k] = {"id": i, **past(r.text)}
    OUT.write_text(json.dumps({"read": date.today().isoformat(), "unit": "bps", "source": "FRED, ICE BofA indices", "series": series, "peaks": PEAKS}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(OUT, {k: (v["low"], v["average"], v["high"]) for k, v in series.items()})


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

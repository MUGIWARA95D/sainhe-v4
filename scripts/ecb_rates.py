"""Every exchange rate the European Central Bank has published since 1999, read in its own file: free, no key, one call (26 Dec 2026).

Used by the guests' currencies (guest/build.py) and by the tickers they add (user_tickers.py). Not Frankfurter for the history: on 26 Dec 2026
it answered with Brazilian rates of 2000, which the ECB publishes since 2008 only.
SAINHE_ECB_FILE: a copy of the file, for the tests."""
import csv
import io
import os
import zipfile

URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip"
SUBUNITS = {"GBp": "GBP", "GBX": "GBP", "ILA": "ILS", "ZAc": "ZAR"}      # prices quoted in hundredths: the same change over time


def read() -> dict[str, dict[str, float]]:
    """{day: {currency: units for one US dollar}}, oldest first. The file gives units for one euro."""
    here = os.environ.get("SAINHE_ECB_FILE")
    if here: raw = open(here, "rb").read()
    else:
        import requests
        r = requests.get(URL, timeout=60); r.raise_for_status(); raw = r.content
    z, out = zipfile.ZipFile(io.BytesIO(raw)), {}
    for row in csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8")):
        if row.get("USD") in ("N/A", "", None): continue
        usd = float(row["USD"]); out[row["Date"]] = {"EUR": 1 / usd, **{c: float(v) / usd for c, v in row.items() if c and c not in ("Date", "USD") and v not in ("N/A", "", None)}}
    if not out: raise ValueError("the file of the ECB holds no rate")
    return dict(sorted(out.items()))


def one(rates: dict, cur: str) -> dict[str, float]:
    """{day: units of `cur` for one US dollar}; empty when the ECB does not publish it (Taiwan, Saudi Arabia, Russia since 2022)."""
    c = SUBUNITS.get(cur, cur); return {d: v[c] for d, v in rates.items() if c in v}

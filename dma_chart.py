"""The price and its 200-day average, for the row opened in Portfolio and in Indices (2 Jan 2027): output/data/dma200/<TICKER>.json.

Only closes read and averages worked out from them by scripts/calc.py, the functions that give the table its own DMA200: nothing is filled,
smoothed or extended. Fewer than DMA_LONG closes: no average on that day (null), and the page says how many closes there are.
The prices are those of the average: in the currency of the listing, adjusted for dividends and splits (Yahoo). The curve stops on the day of the
price shown in the table. One small file per company, asked for when its row opens: the page keeps its weight, /data/portfolio.json and the
API keep no price series. Tests: tests/test_dma_chart.py, tests_front/test_dma_chart.mjs"""
import json
import shutil
from pathlib import Path

from config import DMA_CHART_SESSIONS, DMA_LONG, PRICE_SOURCES
from scripts.calc import dma_long, load_prices

RATES = {"^TNX", "^IRX"}      # US 10-year and 3-month yields: their level is a percentage


def _num(x) -> float | None:
    return None if x != x else round(float(x), 4)


def line(con, ticker: str, last: str | None) -> dict:
    """{dates, close, dma, n}: the last sessions up to « last », n = closes on record that day"""
    close = load_prices(con, ticker)["close"]
    if last:
        close = close[close.index <= last]
    avg = dma_long(close)
    close, avg, n = close.iloc[-DMA_CHART_SESSIONS:], avg.iloc[-DMA_CHART_SESSIONS:], int(close.notna().sum())
    return {"dates": [d.strftime("%Y-%m-%d") for d in close.index], "close": [_num(x) for x in close], "dma": [_num(x) for x in avg], "n": n}


def write(out: Path, con, tickers: list[dict]) -> int:
    """tickers: the lines of box_06 and of box_02 (ticker, native_devise, price_date; « unit » for an index). The folder starts empty: a line
    taken out leaves no file. Two lines never share one (^GSPC is written GSPC.json: no ^ in an address)."""
    folder = Path(out) / "data" / "dma200"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    for t in tickers:
        d = {"ticker": t["ticker"], "currency": t["native_devise"], "window": DMA_LONG, **line(con, t["ticker"], t.get("price_date")),
             "adjusted": not t.get("unit") and t["ticker"] not in PRICE_SOURCES}      # an index pays nothing; Moscow publishes bare closes
        if t.get("unit"):
            d |= {"name": t["nom"], "unit": t["unit"]}
        with open(folder / f"{t['ticker'].replace('^', '')}.json", "x", encoding="utf-8") as f:
            json.dump(d, f, separators=(",", ":"), allow_nan=False)
    return len(tickers)


def indices(par_region: dict) -> list[dict]:
    """The lines of box_02 with the unit of their level: points, or percent for the two rates"""
    return [x | {"unit": "Percent" if x["ticker"] in RATES else "Points"} for lines in par_region.values() for x in lines]

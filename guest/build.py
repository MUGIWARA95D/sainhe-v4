"""What the page of an invited guest needs besides SAINHE's own files (26 Dec 2026): output/guest/.

  data.js     SAINHE's two lists of the day, the indices and funds suggested, the figures of the sector funds already read, the exchange rates
  fx/GBP.json the history of a currency on the days of the Allocation Lab, for the currencies the Lab does not have
  layer.js, layer.css   the lists of the guest laid over the pages; the pages without an account never ask for them (partials/_head.html)

Built only where accounts exist (render_html.ACCOUNTS); anywhere else the folder is removed. To take the guests' lists out of the site: delete this
folder and the lines marked « guest » in templates/ and render_html.py. Tests: tests/test_guest_build.py, tests_front/test_guest.mjs."""
import hashlib
import json
import logging
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "scripts")]
import ecb_rates

log = logging.getLogger("guest")
HELD_DAYS, COVERED = 5, 0.98      # a closed day keeps the last rate, 5 days at most (sainhe_backend/portfolio_runner.py); a period covered less than this is left out
SUGGESTED = {"^NDX": "Nasdaq 100", "^IXIC": "Nasdaq Composite", "^DJI": "Dow Jones Industrial Average", "^RUT": "Russell 2000", "^STOXX50E": "Euro Stoxx 50", "^KS11": "KOSPI",
             "QQQ": "Invesco QQQ, Nasdaq 100", "SPY": "SPDR S&P 500", "VT": "Vanguard Total World Stock", "IWDA.AS": "iShares Core MSCI World"}
CURRENCY = {"USD": "US dollar", "EUR": "Euro", "CHF": "Swiss franc", "HKD": "Hong Kong dollar", "AUD": "Australian dollar", "BGN": "Bulgarian lev", "BRL": "Brazilian real", "CAD": "Canadian dollar", "CNY": "Chinese yuan",
            "CZK": "Czech koruna", "DKK": "Danish krone", "GBP": "British pound", "HUF": "Hungarian forint", "IDR": "Indonesian rupiah", "ILS": "Israeli shekel", "INR": "Indian rupee", "ISK": "Icelandic króna", "JPY": "Japanese yen",
            "KRW": "South Korean won", "MXN": "Mexican peso", "MYR": "Malaysian ringgit", "NOK": "Norwegian krone", "NZD": "New Zealand dollar", "PHP": "Philippine peso", "PLN": "Polish złoty", "RON": "Romanian leu",
            "SEK": "Swedish krona", "SGD": "Singapore dollar", "THB": "Thai baht", "TRY": "Turkish lira", "ZAR": "South African rand"}
REGION = {"MONDE": "World", "USA": "USA", "EU": "Europe", "ASIE": "Asia"}
dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def series(own: dict[str, float], days: list[str]) -> list | None:
    """US dollars for one unit on each of these days, never a later rate put on an earlier day; None when the period is not covered."""
    known, held, i, dates, out = None, 0, 0, list(own), []
    for d in days:
        fresh = False
        while i < len(dates) and dates[i] <= d: known, fresh, i = own[dates[i]], dates[i] == d, i + 1
        held = 0 if fresh else held + 1
        out.append(float(f"{1 / known:.7g}") if known and held <= HELD_DAYS else None)
    return out if out and sum(v is not None for v in out) >= COVERED * len(out) else None


def funds(con) -> list[dict]:
    """The sector funds of the Dashboard, with the columns of the portfolio table: offered at once, no fetch needed."""
    from boxes._base import day_span, last_two_days
    from boxes.box_06_portfolio import _compute_signal
    cols = ["ticker", "secteur", "region", "native_devise", "close", "chg_pct", "ret_1m", "ret_3m", "ret_1y", "above_dma200", "rvol", "mfi", "obv_dir", "sparkline"]
    rows = [dict(zip(cols, r)) for r in con.execute("SELECT s.ticker, ti.secteur, ti.region, ti.devise, s.close, s.chg_pct, s.ret_1m, s.ret_3m, s.ret_1y, s.above_dma200, s.rvol, s.mfi, s.obv_dir, s.sparkline_json "
            "FROM snapshot s JOIN ticker_info ti ON ti.ticker = s.ticker WHERE ti.type = 'etf_sector' AND ti.actif = 1 ORDER BY ti.secteur, ti.region")]
    from config import ALL_SECTOR_ETFS
    rows = [r for r in rows if r["ticker"] in ALL_SECTOR_ETFS]; days = last_two_days(con, [r["ticker"] for r in rows])
    for r in rows:
        a, b = days.get(r["ticker"], (None, None)); r |= {"name": f"{r.pop('secteur')}, {REGION.get(r['region'], r['region'])}", "price_date": b, "previous_price_date": a, "change_days": day_span(a, b) if a else None, "signal": _compute_signal(r)}; r.pop("region")
    return rows


def currencies(out: Path, lab: dict | None) -> dict:
    """{code: name, units for one dollar, date}; the history of those the Lab lacks goes to out/fx. The ECB silent: none, and the page says so."""
    try: rates = ecb_rates.read()
    except Exception as e: log.warning("the ECB's file was not read (%s): the guests keep the site's four currencies", type(e).__name__); return {}
    day = max(rates); last = rates[day]; windows = {"main": lab["main"]["dates"], **{k: v["dates"] for k, v in lab["crises"].items()}} if lab else {}
    (out / "fx").mkdir(parents=True); left = {}
    for c in sorted(last):
        if not lab or c in lab["main"]["fx_usd"]: continue
        own = ecb_rates.one(rates, c); w = {k: series(own, d) for k, d in windows.items()}; left[c] = [k for k, v in w.items() if v is None]
        (out / "fx" / f"{c}.json").write_text(dump({"source": "ECB reference rate, a closed day keeps the last one", **w}), encoding="utf-8")
    if any(left.values()): log.info("periods the ECB does not cover, left out: %s", {c: g for c, g in left.items() if g})
    return {c: {"n": CURRENCY.get(c, c), "rate": float(f"{last.get(c, 1):.7g}"), "date": day} for c in ["USD", *sorted(last)]}


def build(output: Path, con, boxes: dict, lab_file: Path) -> str:
    """Writes output/guest and returns the mark of its content, put behind the names of its files."""
    out = Path(output) / "guest"; remove(output); out.mkdir(parents=True)
    port, idx = boxes["box_06_portfolio"]["tickers"], [x for r in boxes["box_02_indices"]["par_region"].values() for x in r]
    lab = json.loads(lab_file.read_text(encoding="utf-8")) if lab_file.exists() else None
    data = {"picks": {x["ticker"]: x["nom"] for x in port}, "indices": {x["ticker"]: x["nom"] for x in idx}, "suggested": {t: n for t, n in SUGGESTED.items() if t not in {x["ticker"] for x in idx}}, "funds": funds(con),
            "owners": [c["ticker"] for c in json.loads((HERE.parent / "data" / "ownership_map.json").read_text(encoding="utf-8"))["companies"]], "fx": currencies(out, lab)}
    (out / "data.js").write_text(f"window.SAINHE_GUEST = {dump(data)};\n", encoding="utf-8")
    for f in ("layer.js", "layer.css"): shutil.copyfile(HERE / f, out / f)
    log.info("guests: %d companies, %d indices, %d funds, %d currencies", len(data["picks"]), len(data["indices"]), len(data["funds"]), len(data["fx"]))
    return hashlib.sha256(b"".join((out / f).read_bytes() for f in ("data.js", "layer.js", "layer.css"))).hexdigest()[:12]


def remove(output: Path):
    """The preview and the live site are built one after the other in the same folder: nothing of the first may leave with the second."""
    shutil.rmtree(Path(output) / "guest", ignore_errors=True)

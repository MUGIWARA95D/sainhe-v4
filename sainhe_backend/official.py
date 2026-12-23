"""Three files of official facts for the site, each with its date and its link. Nothing is computed, estimated or deduced here.

    python official.py            writes data/stock/filings.json, data/stock/stakes.json and data/calendar.json

filings.json   what the companies of SAINHE filed at the SEC in the last 90 days, the day it lands
stakes.json    what they hold in other companies: amounts of their own accounts, and named stakes read in a filing (config.NAMED_STAKES)
calendar.json  the next official dates: rate decisions (Federal Reserve), GDP and consumer spending (BEA), prices and jobs (FRED's
               calendar of the releases of the Bureau of Labor Statistics). A date not announced yet is left out.
A source that does not answer keeps the last list, with the day it was read.
"""
from __future__ import annotations
import datetime as dt
import html
import json
import logging
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

log = logging.getLogger("sainhe.official")
DATA = Path(__file__).resolve().parent.parent / "data"
FORMS = {"8-K": "Current report", "10-Q": "Quarterly report", "10-K": "Annual report", "20-F": "Annual report", "6-K": "Report of a foreign company",
         "NT 10-Q": "Notice of a late quarterly report", "NT 10-K": "Notice of a late annual report"}
# Names of the items of form 8-K, as the SEC gives them (shortened)
ITEMS = {"1.01": "material agreement signed", "1.02": "material agreement ended", "1.05": "cybersecurity incident", "2.01": "acquisition or sale completed", "2.02": "results published",
         "2.03": "new financial obligation", "2.05": "restructuring costs", "2.06": "impairment", "3.01": "listing notice", "3.02": "unregistered sale of shares",
         "4.01": "change of auditor", "4.02": "past accounts no longer reliable", "5.02": "change of directors or officers", "5.03": "change of by-laws",
         "5.07": "shareholder vote", "7.01": "information released", "8.01": "other events", "9.01": "exhibits"}
# What the accounts call it → what it is, in plain words
HELD = {"EquitySecuritiesWithoutReadilyDeterminableFairValueAmount": "shares of companies that are not listed",
        "EquitySecuritiesFvNi": "shares of listed companies, at market value",
        "EquityMethodInvestments": "companies it influences without controlling them"}


def _read(path: Path) -> dict:
    try: return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError): return {}


def _write(path: Path, d: dict) -> None:
    path.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def link(cik: int, accn: str, doc: str = "") -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}/{doc or accn + '-index.htm'}"


def filings_of(ticker: str, cik: int, subs: dict, today: dt.date, days: int = 90) -> list[dict]:
    r = subs["filings"]["recent"]; out = []
    for i, form in enumerate(r["form"]):
        base = form.removesuffix("/A")
        if base not in FORMS or (today - dt.date.fromisoformat(r["filingDate"][i])).days > days:
            continue
        codes = [c for c in (r.get("items") or [""] * len(r["form"]))[i].split(",") if c in ITEMS and c != "9.01"]
        what = FORMS[base] + (", corrected" if form != base else "") + (": " + ", ".join(ITEMS[c] for c in codes) if codes else "")
        out.append({"ticker": ticker, "form": form, "date": r["filingDate"][i], "what": what, "url": link(cik, r["accessionNumber"][i], r["primaryDocument"][i])})
    return out


def stakes_of(ticker: str, cik: int, facts: dict, today: dt.date) -> list[dict]:
    """The latest amount of each kind, as filed. More than 200 days old: the company stopped publishing it, left out."""
    out = []
    for tag, what in HELD.items():
        rows = [x for x in ((facts.get("facts", {}).get("us-gaap", {}).get(tag) or {}).get("units", {}).get("USD") or []) if x["form"].split("/")[0] in FORMS]
        if not rows: continue
        x = max(rows, key=lambda x: (x["end"], x["filed"]))
        if (today - dt.date.fromisoformat(x["end"])).days <= 200 and x["val"]:
            out.append({"ticker": ticker, "kind": what, "amount_usd": x["val"], "as_of": x["end"], "form": x["form"], "filed": x["filed"], "tag": tag, "url": link(cik, x["accn"])})
    return out


def newer_report(subs: dict, facts: dict) -> bool:
    """A quarterly or annual report filed after the accounts in the cache were read (Deere's 10-K of 17 Dec 2026 was missed: 120 days
    of cache). The accounts are then read again, and pipeline.py, which runs next on the same cache, sees them the same day."""
    r = subs["filings"]["recent"]
    last = max((d for f, d in zip(r["form"], r["filingDate"]) if f in ("10-K", "10-Q", "20-F")), default="")
    known = max((x["filed"] for ns in facts.get("facts", {}).values() for t in ns.values() for u in t["units"].values() for x in u), default="")
    return last > known


MONTHS = {m: i for i, m in enumerate("January February March April May June July August September October November December".split(), 1)}


def fed_dates(page: str) -> list[str]:
    """Second day of each meeting, the day of the decision."""
    out = []
    for m in re.finditer(r"(\d{4}) FOMC Meetings(.*?)(?=\d{4} FOMC Meetings|$)", page, re.S):
        year, block = int(m.group(1)), re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(2))).split("* The ")[0].split("Note:")[0]
        for a, b, d1, d2 in re.findall(r"\b([A-Z][a-z]{2,8})(?:/([A-Z][a-z]{2,8}))? (\d{1,2})-(\d{1,2})\*?", block):
            name = b or a; month = next((i for n, i in MONTHS.items() if n.startswith(name[:3])), None)
            if month and int(d2) != int(d1): out.append(f"{year}-{month:02d}-{int(d2):02d}")
    return sorted(set(out))


def calendar(get, fred_key: str, today: dt.date) -> tuple[list[dict], list[str]]:
    """(events to come, sources that gave nothing). get(url, params) → text."""
    ev, silent = [], []
    def add(name, by, url, read):
        try: days = [d for d in read() if d >= today.isoformat()]
        except Exception as e: log.warning("%s: %s", by, type(e).__name__); days = None
        if days is None: silent.append(name)
        for d in days or []: ev.append({"date": d, "what": name, "by": by, "url": url})
    add("Interest rate decision", "Federal Reserve", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", lambda: fed_dates(get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", None)))
    try: bea = json.loads(get("https://apps.bea.gov/API/signup/release_dates.json", None))
    except Exception as e: log.warning("BEA: %s", type(e).__name__); bea = None
    for key, name in (("Gross Domestic Product", "US gross domestic product"), ("Personal Income and Outlays", "US consumer spending and PCE prices")):
        add(name, "Bureau of Economic Analysis", "https://www.bea.gov/news/schedule", lambda k=key: [d[:10] for d in bea[k]["release_dates"]])
    for rid, name in ((10, "US consumer prices (CPI)"), (50, "US jobs report")):
        def read(rid=rid):
            if not fred_key: raise RuntimeError("no key")
            d = json.loads(get("https://api.stlouisfed.org/fred/release/dates", {"release_id": rid, "api_key": fred_key, "file_type": "json", "sort_order": "desc", "limit": 40, "include_release_dates_with_no_data": "true"}))
            return [x["date"] for x in d["release_dates"]]
        add(name, "Bureau of Labor Statistics, dates given by FRED", f"https://fred.stlouisfed.org/releases/calendar?rid={rid}", read)
    return sorted(ev, key=lambda e: (e["date"], e["what"])), silent


def main() -> int:
    import requests
    from edgar.edgar_client import EdgarClient
    today, client = dt.date.today(), EdgarClient()
    filings, stakes, unread = [], [], []
    for t in config.EDGAR_TICKERS + config.ADR_TICKERS:
        try:
            cik = config.CIK_FALLBACK.get(t) or client.ticker_to_cik(t)
            subs = client._get_json(config.EDGAR_BASE_SUBMISSIONS.format(cik=cik), f"submissions:{cik}", max_age_days=0.02)
            facts = client.companyfacts(cik)
            if newer_report(subs, facts):
                log.info("%s: new report, accounts read again", t)
                facts = client._get_json(config.EDGAR_BASE_COMPANYFACTS.format(cik=cik), f"companyfacts:{cik}", max_age_days=0.02)
            filings += filings_of(t, cik, subs, today)
            stakes += stakes_of(t, cik, facts, today)
        except Exception as e:
            log.warning("%s not read: %s", t, type(e).__name__); unread.append(t)
    old = _read(DATA / "stock/filings.json"); kept = [f for f in old.get("filings", []) if f["ticker"] in unread]
    _write(DATA / "stock/filings.json", {"read_on": today.isoformat(), "source": "SEC EDGAR, submissions of each company", "not_read_today": unread,
                                         "filings": sorted(filings + kept, key=lambda f: (f["date"], f["ticker"]), reverse=True)})
    old = _read(DATA / "stock/stakes.json"); kept = [s for s in old.get("amounts", []) if s["ticker"] in unread]
    _write(DATA / "stock/stakes.json", {"read_on": today.isoformat(), "source": "Accounts filed at the SEC; named stakes: the filing linked on each line", "not_read_today": unread,
                                        "note": "A fact is one filing: who says it, the percentage or the amount, the date. No percentage is deduced from another figure.",
                                        "named": config.NAMED_STAKES, "amounts": sorted(stakes + kept, key=lambda s: -s["amount_usd"])})
    s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (compatible; SAINHE; +https://sainhe.com)"
    def get(url, params):
        r = s.get(url, params=params, timeout=30); r.raise_for_status(); return r.text
    ev, silent = calendar(get, os.environ.get("FRED_API_KEY", ""), today)
    old = _read(DATA / "calendar.json"); ev += [e for e in old.get("events", []) if e["what"] in silent and e["date"] >= today.isoformat()]
    _write(DATA / "calendar.json", {"read_on": today.isoformat(), "not_read_today": silent, "events": sorted(ev, key=lambda e: (e["date"], e["what"]))})
    log.info("%d filings, %d amounts, %d dates; not read: %s", len(filings), len(stakes), len(ev), ", ".join(unread + silent) or "none")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s"); sys.exit(main())

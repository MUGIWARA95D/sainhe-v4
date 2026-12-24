"""Four files of official facts for the site, each with its date and its link. Nothing is computed, estimated or deduced here.

    python official.py --dates    only the two calendars below, with the news
    python official.py            writes data/stock/filings.json, data/stock/stakes.json, data/stock/results.json and data/calendar.json

filings.json   what the companies of SAINHE filed at the SEC in the last 90 days, the day it lands
stakes.json    what they hold in other companies: amounts of their own accounts, and named stakes read in a filing (config.NAMED_STAKES)
results.json   the next results of the companies: read on their own calendar where it can be, else written by hand from their page or a
               filing (config.RESULTS_DATES). A company that published no date is listed with the reason, never with a guess.
calendar.json  the next official dates: rate decisions (Federal Reserve), GDP and consumer spending (BEA), prices and jobs (Bureau of
               Labor Statistics). A date not announced yet is left out.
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


def company(ticker: str, client, today: dt.date, days: int = 90) -> tuple[list[dict], list[dict], str]:
    """(filings, amounts, day of the last report of accounts), read under every number the company has at the SEC. ExxonMobil files under
    a new one since 1 July 2026: with the old one alone, its 10-Q of 2 November was missed without a word (24 Dec 2026)."""
    filings, stakes, last, seen = [], {}, "", set()
    for cik in dict.fromkeys(c for c in (client.ticker_to_cik(ticker), config.CIK_FALLBACK.get(ticker)) if c):
        subs = client._get_json(config.EDGAR_BASE_SUBMISSIONS.format(cik=cik), f"submissions:{cik}", max_age_days=0.02)
        facts = client.companyfacts(cik)
        if newer_report(subs, facts):
            log.info("%s: new report, accounts read again", ticker)
            facts = client._get_json(config.EDGAR_BASE_COMPANYFACTS.format(cik=cik), f"companyfacts:{cik}", max_age_days=0.02)
        r = subs["filings"]["recent"]
        last = max([last, *(d for f, d in zip(r["form"], r["filingDate"]) if f in ("10-K", "10-Q", "20-F"))])
        for f in filings_of(ticker, cik, subs, today, days):
            key = f["url"].split("/")[-2]                      # the filing itself: both numbers list the same one
            if key not in seen: seen.add(key); filings.append(f)
        for x in stakes_of(ticker, cik, facts, today):
            if x["as_of"] > stakes.get(x["kind"], {"as_of": ""})["as_of"]: stakes[x["kind"]] = x
    return filings, list(stakes.values()), last


def lost_sight(last: str, today: dt.date) -> bool:
    """No annual or quarterly report for 400 days: the company is named, never silently absent."""
    return not last or (today - dt.date.fromisoformat(last)).days > 400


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


def bls_dates(page: str) -> list[str]:
    """The release dates of the table: « Jan. 13, 2027 » followed by its hour. The month a figure is about has no day."""
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page))
    return [f"{y}-{next(i for n, i in MONTHS.items() if n.startswith(m)):02d}-{int(d):02d}" for m, d, y in re.findall(r"\b([A-Z][a-z]{2})[a-z]*\.? (\d{1,2}), (\d{4}) \d{1,2}:\d\d [AP]M", text)]


def calendar(get, today: dt.date) -> tuple[list[dict], list[str]]:
    """(events to come, sources that gave nothing). get(url, params) → text."""
    ev, silent = [], []
    def add(name, by, url, read):
        try: days = [d for d in read() if d >= today.isoformat()]
        except Exception as e: log.warning("%s: %s", by, type(e).__name__); days = []
        if not days: silent.append(name)      # an empty list is a source that gave nothing, not a year without news
        for d in days: ev.append({"date": d, "what": name, "by": by, "url": url})
    add("Interest rate decision", "Federal Reserve", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", lambda: fed_dates(get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", None)))
    try: bea = json.loads(get("https://apps.bea.gov/API/signup/release_dates.json", None))
    except Exception as e: log.warning("BEA: %s", type(e).__name__); bea = None
    for key, name in (("Gross Domestic Product", "US gross domestic product"), ("Personal Income and Outlays", "US consumer spending and PCE prices")):
        add(name, "Bureau of Economic Analysis", "https://www.bea.gov/news/schedule", lambda k=key: [d[:10] for d in bea[k]["release_dates"]])
    for page, name in (("cpi", "US consumer prices (CPI)"), ("empsit", "US jobs report")):
        url = f"https://www.bls.gov/schedule/news_release/{page}.htm"
        add(name, "Bureau of Labor Statistics", url, lambda u=url: bls_dates(get(u, None)))
    return sorted(ev, key=lambda e: (e["date"], e["what"])), silent


NO_DATE = "no date on its calendar yet"


def IS_RESULT(title: str) -> bool:
    return bool(re.search(r"\b(quarter(ly)?|q[1-4]|[1-4]q|full[- ]year|annual)\b", title, re.I) and re.search(r"\b(results?|earnings|performance)\b", title, re.I))


def feed_results(text: str, host: str, today: dt.date) -> list[dict]:
    """The results to come on the events list of a company's own site (the same list its page shows)."""
    out = []
    for e in json.loads(text)["GetEventListResult"]:
        day = dt.datetime.strptime(e["StartDate"][:10], "%m/%d/%Y").date()
        if day >= today and IS_RESULT(e["Title"]):
            out.append({"date": day.isoformat(), "what": re.sub(r"\s+", " ", e["Title"]).strip(), "url": f"https://{host}{e['LinkToDetailPage']}"})
    return out


def results(get, hosts: dict, by_hand: list[dict], not_yet: dict, tickers: list[str], old: dict, today: dt.date) -> dict:
    day, found, silent = today.isoformat(), [], []
    for t, host in hosts.items():
        try: found += [{"ticker": t, **e, "by": host, "read_on": day, "auto": True} for e in feed_results(get(f"https://{host}/feed/Event.svc/GetEventList", {"LanguageId": 1, "eventSelection": 1, "eventDateFilter": 3, "pageSize": -1, "pageNumber": 0, "year": -1, "excludeSelection": 1}), host, today)]
        except Exception as e:
            log.warning("%s: calendar not read: %s", t, type(e).__name__); silent.append(t)
            found += [x for x in old.get("results", []) if x["ticker"] == t and x.get("auto") and x["date"] >= day]
    read = {e["ticker"] for e in found}
    found += [e for e in by_hand if e["ticker"] not in read and e["date"] >= day]
    have = {e["ticker"] for e in found}
    none = [{"ticker": t, "why": w, "url": u} for t in tickers if t not in have for w, u in [not_yet.get(t) or (NO_DATE, f"https://{hosts[t]}" if t in hosts else "")]]
    return {"read_on": day, "not_read_today": silent, "results": sorted(found, key=lambda e: (e["date"], e["ticker"])), "none": none}


def dates(today: dt.date) -> tuple[list, dict, list]:
    """The dates to come, read at the institutions and the companies → data/calendar.json, data/stock/results.json."""
    import requests
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (compatible; SAINHE; +https://sainhe.com)"
    def get(url, params):
        r = s.get(url, params=params, timeout=30); r.raise_for_status(); return r.text
    ev, silent = calendar(get, today)
    old = _read(DATA / "calendar.json"); ev += [e for e in old.get("events", []) if e["what"] in silent and e["date"] >= today.isoformat()]
    _write(DATA / "calendar.json", {"read_on": today.isoformat(), "read_at": now, "not_read_today": silent, "events": sorted(ev, key=lambda e: (e["date"], e["what"]))})
    res = results(get, config.RESULTS_FEEDS, config.RESULTS_DATES, config.RESULTS_NOT_YET, config.COVERAGE_TICKERS + ["ANT", "SPCX", "GAZP"], _read(DATA / "stock/results.json"), today)
    _write(DATA / "stock/results.json", {"read_at": now, **res})
    return ev, res, silent


def main() -> int:
    from edgar.edgar_client import EdgarClient
    today, client = dt.date.today(), EdgarClient()
    filings, stakes, unread, lost = [], [], [], []
    for t in config.EDGAR_TICKERS + config.ADR_TICKERS + config.FILINGS_ONLY:
        try:
            f, s, last = company(t, client, today)
            filings += f; stakes += s
            if lost_sight(last, today):
                log.warning("%s: last report of accounts %s, has its number at the SEC changed?", t, last or "none"); lost.append(t)
        except Exception as e:
            log.warning("%s not read: %s", t, type(e).__name__); unread.append(t)
    old = _read(DATA / "stock/filings.json"); kept = [f for f in old.get("filings", []) if f["ticker"] in unread]
    _write(DATA / "stock/filings.json", {"read_on": today.isoformat(), "source": "SEC EDGAR, submissions of each company", "not_read_today": unread + lost,
                                         "filings": sorted(filings + kept, key=lambda f: (f["date"], f["ticker"]), reverse=True)})
    old = _read(DATA / "stock/stakes.json"); kept = [s for s in old.get("amounts", []) if s["ticker"] in unread]
    _write(DATA / "stock/stakes.json", {"read_on": today.isoformat(), "source": "Accounts filed at the SEC; named stakes: the filing linked on each line", "not_read_today": unread,
                                        "note": "A fact is one filing: who says it, the percentage or the amount, the date. No percentage is deduced from another figure.",
                                        "named": config.NAMED_STAKES, "amounts": sorted(stakes + kept, key=lambda s: -s["amount_usd"])})
    ev, res, silent = dates(today); unread += res["not_read_today"]
    log.info("%d filings, %d amounts, %d dates, %d results to come; not read: %s", len(filings), len(stakes), len(ev), len(res["results"]), ", ".join(unread + lost + silent) or "none")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if sys.argv[1:] == ["--dates"]:      # with the news, every few hours (scripts/fetch_news.py)
        ev, res, silent = dates(dt.date.today()); log.info("%d dates, %d results to come; not read: %s", len(ev), len(res["results"]), ", ".join(silent + res["not_read_today"]) or "none"); sys.exit(0)
    sys.exit(main())

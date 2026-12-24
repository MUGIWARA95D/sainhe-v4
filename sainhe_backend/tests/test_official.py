"""Filings, stakes and official dates: facts only, each with its date and link (23 Dec 2026).   python tests/test_official.py"""
import datetime as dt, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import official as o
bad = 0
def check(what, got, want=True):
    global bad; ok = got == want; bad += not ok; print("✓" if ok else "✗", what, "" if ok else f"got {got}, want {want}")
T = dt.date(2026, 12, 23)
S = {"filings": {"recent": {"form": ["8-K", "4", "10-K/A", "10-Q"], "filingDate": ["2026-12-21", "2026-12-20", "2026-12-17", "2026-05-01"], "items": ["2.02,9.01", "", "", ""],
     "accessionNumber": ["0001-26-1", "0001-26-2", "0001-26-3", "0001-26-4"], "primaryDocument": ["a.htm", "b.htm", "c.htm", "d.htm"]}}}
f = o.filings_of("KO", 21344, S, T)
check("reports of the last 90 days only, insiders' forms left out", [x["form"] for x in f], ["8-K", "10-K/A"])
check("the 8-K says what it is about, a corrected report says so", [x["what"] for x in f], ["Current report: results published", "Annual report, corrected"])
check("the link opens the document", f[0]["url"], "https://www.sec.gov/Archives/edgar/data/21344/0001261/a.htm")
row = lambda end, val, form="10-Q": {"end": end, "val": val, "form": form, "filed": end, "accn": "0001-26-9"}
F = lambda *r: {"facts": {"us-gaap": {"EquityMethodInvestments": {"units": {"USD": list(r)}}}}}
check("the latest amount, as filed", [(x["amount_usd"], x["as_of"]) for x in o.stakes_of("KO", 1, F(row("2026-06-30", 5), row("2026-10-02", 7)), T)], [(7, "2026-10-02")])
check("an amount no longer published is left out, never carried", o.stakes_of("KO", 1, F(row("2024-06-30", 5)), T), [])
check("a 10-Q of May with accounts of April: they are read again", o.newer_report(S, F(row("2026-04-30", 1))), True)
check("... and not when the accounts are as recent", o.newer_report(S, F(row("2026-12-17", 1))), False)
P = "<h4>2027 FOMC Meetings</h4> January 26-27 March 16-17* October 26-27 <p>* The March ... Note: A two-day meeting is scheduled for January 25-26, 2028.</p> <h4>2026 FOMC Meetings</h4> April/May 30-1 December 8-9*"
check("the day of the decision, the note about 2028 left out", o.fed_dates(P), ["2026-05-01", "2026-12-09", "2027-01-27", "2027-03-17", "2027-10-27"])
def get(url, params):
    if "bea" in url: return json.dumps({"Gross Domestic Product": {"release_dates": ["2026-01-22T13:30:00+00:00", "2027-01-28T13:30:00+00:00"]}, "Personal Income and Outlays": {"release_dates": []}})
    if "federalreserve" in url: raise OSError
    if "empsit" in url: return "<td>no table to-day</td>"
    return "<tr><td>November 2026</td><td>Dec. 10, 2026</td><td>08:30 AM</td></tr> <tr><td>December 2026</td><td>Jan. 13, 2027</td> <td>08:30 AM</td></tr><tr><td>April 2027</td><td>May 12, 2027</td><td>08:30 AM</td></tr> Last modified January 3, 2027"
ev, silent = o.calendar(get, T)
check("past dates are gone; the Bureau of Labor Statistics is read on its own page", [(e["date"], e["what"]) for e in ev], [("2027-01-13", "US consumer prices (CPI)"), ("2027-01-28", "US gross domestic product"), ("2027-05-12", "US consumer prices (CPI)")])
check("a source that fails, or answers with no date to come, is named: until 24 Dec 2026 prices and jobs were missing without a word", silent, ["Interest rate decision", "US consumer spending and PCE prices", "US jobs report"])
L = {"filings": {"recent": {"form": ["10-Q", "NT 10-Q", "10-Q"], "filingDate": ["2026-12-09", "2026-12-04", "2026-08-28"], "accessionNumber": ["0001-26-7", "0001-26-6", "0001-26-5"], "primaryDocument": ["q.htm", "n.htm", "p.htm"]}}}
check("a notice of a late report is listed with the reports", [(x["form"], x["what"]) for x in o.filings_of("NVDA", 1, L, T)][:2], [("10-Q", "Quarterly report"), ("NT 10-Q", "Notice of a late quarterly report")])
from edgar.metadata_flags import metadata_flags
check("the late report, once filed, is named with its date", metadata_flags(L)["nt_filing"], {"triggered": True, "details": [{"form": "NT 10-Q", "date": "2026-12-04", "report_filed": "2026-12-09"}]})
L["filings"]["recent"]["form"][0] = "8-K"
check("... and nothing is said while it has not come", metadata_flags(L)["nt_filing"]["details"], [{"form": "NT 10-Q", "date": "2026-12-04"}])
# next results: read on the company's own calendar, or written by hand with their source (config.RESULTS_DATES)
FEED = lambda *r: json.dumps({"GetEventListResult": [{"StartDate": d, "Title": t, "LinkToDetailPage": "/x"} for d, t in r]})
page = FEED(("01/29/2027 08:30:00", "4Q 2026 Caterpillar Inc. Earnings Conference Call"), ("01/06/2027 08:30:00", "Investor and Financial Analyst Q&A"), ("10/29/2026 08:30:00", "3Q 2026 Earnings Conference Call"), ("03/02/2027 09:00:00", "Morgan Stanley Conference"))
check("only the results to come are kept, never a conference", o.feed_results(page, "investors.caterpillar.com", T), [{"date": "2027-01-29", "what": "4Q 2026 Caterpillar Inc. Earnings Conference Call", "url": "https://investors.caterpillar.com/x"}])
check("the five ways companies name their results", [bool(o.IS_RESULT(x)) for x in ("NVIDIA 3rd Quarter FY27 Financial Results", "Ecolab Q3 2026 Earnings Release Call", "Zoetis Quarterly Corporate Performance - Third Quarter 2026", "FY 26 First Quarter Results", "2026 Q3 Earnings Call", "Capital Markets Day 2026", "Annual General Meeting")], [True] * 5 + [False] * 2)
HAND = [{"ticker": "ASML", "date": "2027-01-27", "what": "Q4", "by": "ASML", "url": "u", "read_on": "2026-12-24"}, {"ticker": "ASML", "date": "2026-10-14", "what": "Q3", "by": "ASML", "url": "u", "read_on": "2026-12-24"}, {"ticker": "CAT", "date": "2027-02-02", "what": "old", "by": "CAT", "url": "u", "read_on": "2026-12-24"}]
def feeds(url, params):
    if "caterpillar" in url: return page
    raise OSError
old = {"results": [{"ticker": "KO", "date": "2027-02-09", "what": "kept", "by": "KO", "url": "u", "read_on": "2026-12-23", "auto": True}]}
r = o.results(feeds, {"CAT": "investors.caterpillar.com", "KO": "investors.ko.example"}, HAND, {"TSLA": ("no date", "u")}, ["ASML", "CAT", "KO", "TSLA"], old, T)
check("the company's calendar wins over the date written by hand; a past date is gone; a silent calendar keeps its last date", [(x["ticker"], x["date"]) for x in r["results"]], [("ASML", "2027-01-27"), ("CAT", "2027-01-29"), ("KO", "2027-02-09")])
check("a kept date says the day it was really read, and the silent calendar is named", (r["results"][2]["read_on"], r["not_read_today"]), ("2026-12-23", ["KO"]))
check("a company without a date is listed with the reason, never guessed", r["none"], [{"ticker": "TSLA", "why": "no date", "url": "u"}])
r = o.results(feeds, {"CAT": "x"}, [], {}, ["CAT"], {}, T)
check("no date and no known reason: said, not hidden", r["none"], [{"ticker": "CAT", "why": o.NO_DATE, "url": "https://x"}])
import config as c
# a company that changed its number at the SEC (ExxonMobil, 1 July 2026): both numbers are read (24 Dec 2026)
def subs(*r): return {"filings": {"recent": {"form": [x[0] for x in r], "filingDate": [x[1] for x in r], "accessionNumber": [x[2] for x in r], "primaryDocument": ["d.htm"] * len(r)}}}
class Sec:
    numbers = {2115436: subs(("10-Q", "2026-11-02", "0002-26-20"), ("10-Q", "2026-08-03", "0000-26-93")), 34088: subs(("10-Q", "2026-08-03", "0000-26-93"), ("10-K", "2026-02-18", "0000-26-45"))}
    def ticker_to_cik(self, t): return 2115436
    def _get_json(self, url, key, max_age_days): return self.numbers[int(key.split(":")[1])] if key.startswith("sub") else self.companyfacts(int(key.split(":")[1]))
    def companyfacts(self, cik): return F(row("2026-09-30", 9)) if cik == 2115436 else F(row("2026-06-30", 8))
fl, st, last = o.company("XOM", Sec(), T, 200)
check("the reports of both numbers, each once", [(x["date"], x["form"]) for x in fl], [("2026-11-02", "10-Q"), ("2026-08-03", "10-Q")])
check("... the newest under the number that filed it", fl[0]["url"], "https://www.sec.gov/Archives/edgar/data/2115436/00022620/d.htm")
check("... one amount of each kind, the latest", [(x["amount_usd"], x["as_of"]) for x in st], [(9, "2026-09-30")])
check("the day of its last report of accounts, to name a company whose reports stop coming", last, "2026-11-02")
check("a company whose last report is over 400 days old is named, one that reports is not", [o.lost_sight("2025-11-01", T), o.lost_sight("", T), o.lost_sight("2026-02-18", T)], [True, True, False])
real = {x["ticker"] for x in c.RESULTS_DATES}
check("each date written by hand has its link and the day it was read", [x for x in c.RESULTS_DATES if not (x["url"].startswith("https://") and x["read_on"] <= x["date"] and dt.date.fromisoformat(x["date"]))], [])
check("every company of the site has a date, a calendar or a reason", [t for t in c.COVERAGE_TICKERS + ["ANT", "SPCX", "GAZP"] if t not in real | set(c.RESULTS_FEEDS) | set(c.RESULTS_NOT_YET)], [])
print("official:", "all passed" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)

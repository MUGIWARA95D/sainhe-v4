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
    return json.dumps({"release_dates": [{"date": "2027-01-13"}, {"date": "2026-12-10"}]})
ev, silent = o.calendar(get, "key", T)
check("past dates are gone, a silent source is named", ([e["date"] for e in ev], silent), (["2027-01-13", "2027-01-13", "2027-01-28"], ["Interest rate decision"]))
ev, silent = o.calendar(get, "", T); check("no key: the two lists are named as not read, no date invented", silent, ["Interest rate decision", "US consumer prices (CPI)", "US jobs report"])
L = {"filings": {"recent": {"form": ["10-Q", "NT 10-Q", "10-Q"], "filingDate": ["2026-12-09", "2026-12-04", "2026-08-28"], "accessionNumber": ["0001-26-7", "0001-26-6", "0001-26-5"], "primaryDocument": ["q.htm", "n.htm", "p.htm"]}}}
check("a notice of a late report is listed with the reports", [(x["form"], x["what"]) for x in o.filings_of("NVDA", 1, L, T)][:2], [("10-Q", "Quarterly report"), ("NT 10-Q", "Notice of a late quarterly report")])
from edgar.metadata_flags import metadata_flags
check("the late report, once filed, is named with its date", metadata_flags(L)["nt_filing"], {"triggered": True, "details": [{"form": "NT 10-Q", "date": "2026-12-04", "report_filed": "2026-12-09"}]})
L["filings"]["recent"]["form"][0] = "8-K"
check("... and nothing is said while it has not come", metadata_flags(L)["nt_filing"]["details"], [{"form": "NT 10-Q", "date": "2026-12-04"}])
print("official:", "all passed" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)

"""The calendar a person adds to a phone: valid for Apple and Google, official dates only.   python tests/test_calendar_feed.py"""
import datetime as dt
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import calendar_feed as cf

bad = 0


def check(what, got, want=True):
    global bad
    ok = got == want
    bad += not ok
    print("✓" if ok else "✗", what, "" if ok else f"got {got!r}, want {want!r}")


R = {"results": [{"ticker": "ASML", "date": "2027-01-27", "what": "Q4 and full-year 2026 results", "by": "ASML", "url": "https://www.sec.gov/a", "read_on": "2026-12-24"},
                 {"ticker": "RMS.PA", "date": "2027-02-12", "what": "2026 annual results; a, b", "by": "Hermès", "url": "https://finance.hermes.com/" + "é" * 60, "read_on": "2026-12-24"}]}
O = {"read_on": "2026-12-24", "events": [{"date": "2027-01-27", "what": "Interest rate decision", "by": "Federal Reserve", "url": "https://www.federalreserve.gov/x"},
                                        {"date": "2027-03-17", "what": "Interest rate decision", "by": "Federal Reserve", "url": "https://www.federalreserve.gov/x"}]}
names = {"ASML": "ASML Holding", "RMS.PA": "Hermès"}
co, inst = cf.company_events(R, names), cf.official_events(O)
text = cf.ics("SAINHE", co + inst)
lines = text.split("\r\n")
flat = text.replace("\r\n ", "")
check("every line ends with CR LF", text.count("\n"), text.count("\r\n"))
check("no line over 75 bytes", max(len(x.encode()) for x in lines) <= 75)
check("one entry per date, opened and closed", (flat.count("BEGIN:VEVENT"), flat.count("END:VEVENT")), (4, 4))
check("a whole day, that never marks the person as busy", ("DTSTART;VALUE=DATE:20270127" in flat, "DTEND;VALUE=DATE:20270128" in flat, flat.count("TRANSP:TRANSPARENT")), (True, True, 4))
check("the entry names the company, what comes out, and its source", all(x in flat for x in ("SUMMARY:ASML Holding: Q4 and full-year 2026 results", "URL:https://www.sec.gov/a", "read on 2026-12-24")))
check("commas and semicolons are escaped", "SUMMARY:Hermès: 2026 annual results\\; a\\, b" in flat)
uid = lambda ev: re.findall(r"UID:(\S+)", cf.ics("x", ev).replace("\r\n ", ""))
moved = [{**co[0], "date": "2027-01-28"}]
check("a date that moves updates the entry instead of adding a second one", uid(co[:1]), uid(moved))
check("two meetings of the same body are two entries", len(set(uid(inst))), 2)
check("it says that it is not advice", flat.count("Informational only\\, not investment advice"), 4)
with tempfile.TemporaryDirectory() as d:
    got = cf.write(Path(d), R, O, names)
    check("three calendars are written: all, companies, institutions", (sorted(p.name for p in (Path(d) / "calendar").iterdir()), got), (["all.ics", "companies.ics", "institutions.ics"], 4))
    check("the companies' calendar holds no institution", "Federal" in (Path(d) / "calendar/companies.ics").read_text(encoding="utf-8"), False)
import sqlite3
con = sqlite3.connect(":memory:"); con.execute("CREATE TABLE app_state (key TEXT PRIMARY KEY, value TEXT, ts TEXT)")
check("no reading in the database: the file of the repository", cf.newest(con, "calendar.json", {"read_on": "2026-12-24", "events": [1]})["events"], [1])
cf.keep(con, "calendar.json", {"read_on": "2026-12-24", "read_at": "2026-12-24T17:25:00Z", "events": [2]})
check("the reading made with the news wins over the file of the same day", cf.newest(con, "calendar.json", {"read_on": "2026-12-24", "events": [1]})["events"], [2])
check("... a later file wins over an older reading", cf.newest(con, "calendar.json", {"read_on": "2026-12-25", "events": [3]})["events"], [3])
check("an empty reading never replaces dates", cf.newest(con, "calendar.json", {"read_on": "2026-12-20", "events": [1]} if not cf.keep(con, "calendar.json", {"read_on": "2026-12-26", "events": []}) else {})["events"], [2])
a = cf.agenda(O, R | {"none": [{"ticker": "TSLA", "why": "w", "url": "u"}]}, names | {"TSLA": "Tesla"}, dt.date(2027, 1, 27))
check("one list for the page, by day: the economy and the companies together", [(e["date"], e["kind"], e["name"]) for e in a["events"]],
      [("2027-01-27", "economy", "Interest rate decision"), ("2027-01-27", "company", "ASML Holding"), ("2027-02-12", "company", "Hermès"), ("2027-03-17", "economy", "Interest rate decision")])
check("each line says who gives the date, where, and when it was read", all(e["by"] and e["url"] and e["read_on"] for e in a["events"]))
v = cf.view(R | {"none": [{"ticker": "TSLA", "why": "w", "url": "u"}]}, names | {"TSLA": "Tesla"}, dt.date(2027, 1, 28))
check("the page keeps the dates to come only", [x["ticker"] for x in v["results"]], ["RMS.PA"])
check("... and names the companies without a date", v["none"][0]["name"], "Tesla")
print("calendar feed:", "all passed" if not bad else f"{bad} failed")
sys.exit(1 if bad else 0)

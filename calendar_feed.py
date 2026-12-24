"""The calendar a visitor adds to Apple or Google: official dates only, each with its source.

    output/calendar/all.ics            companies and institutions
    output/calendar/companies.ics      results of the companies (data/stock/results.json)
    output/calendar/institutions.ics   rate decisions, inflation, jobs, GDP (data/calendar.json)

Written at each build from the two files of sainhe_backend/official.py, or from the reading made with the news when it is newer. Nothing is computed or guessed: no date published, no entry.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(name: str) -> dict:
    try:
        return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def keep(con, name: str, d: dict) -> bool:
    """The reading made with the news, kept in the database: the next builds use it. An empty one is not kept."""
    if not (d.get("events") or d.get("results")):
        return False
    con.execute("INSERT OR REPLACE INTO app_state (key, value, ts) VALUES (?, ?, ?)", (f"dates:{name}", json.dumps(d, ensure_ascii=False), d.get("read_at") or d.get("read_on")))
    con.commit()
    return True


def newest(con, name: str, filed: dict | None = None) -> dict:
    """The file of the repository, or the reading made with the news when it is newer."""
    filed = read(name) if filed is None else filed
    try:
        row = con.execute("SELECT value FROM app_state WHERE key = ?", (f"dates:{name}",)).fetchone()
        kept = json.loads(row[0]) if row else {}
    except (ValueError, sqlite3.OperationalError):       # unreadable, or a base without that table yet
        kept = {}
    when = lambda d: d.get("read_at") or d.get("read_on") or ""
    return kept if when(kept) > when(filed) else filed


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def company_events(results: dict, names: dict) -> list[dict]:
    # the identifier leaves the date out: when a company moves its date, the entry moves too
    return [{"uid": _slug(f"{e['ticker']} {e['what']}"), "title": f"{names.get(e['ticker'], e['ticker'])}: {e['what']}", **e} for e in results.get("results", [])]


def official_events(cal: dict) -> list[dict]:
    return [{"uid": _slug(f"{e['what']} {e['date']}"), "title": f"{e['what']} ({e['by']})", "read_on": cal.get("read_on"), **e} for e in cal.get("events", [])]


def _fold(line: str) -> str:
    """75 bytes a line at most (RFC 5545), never cut inside a character."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode()) > (75 if not out else 74):
            out.append(cur)
            cur = ""
        cur += ch
    return "\r\n ".join(out + [cur])


def ics(name: str, events: list[dict]) -> str:
    esc = lambda s: str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    day = lambda d: d.strftime("%Y%m%d")
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SAINHE//Official dates//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{esc(name)}",
         "REFRESH-INTERVAL;VALUE=DURATION:P1D", "X-PUBLISHED-TTL:P1D"]
    for e in events:
        d, seen = dt.date.fromisoformat(e["date"]), e.get("read_on") or e["date"]
        L += ["BEGIN:VEVENT", f"UID:{e['uid']}@sainhe.com", f"DTSTAMP:{seen.replace('-', '')}T000000Z", f"DTSTART;VALUE=DATE:{day(d)}", f"DTEND;VALUE=DATE:{day(d + dt.timedelta(days=1))}",
              f"SUMMARY:{esc(e['title'])}", f"DESCRIPTION:{esc('Date given by ' + e['by'] + ', read on ' + seen + '. Source: ' + e['url'] + chr(10) + 'Informational only, not investment advice.')}",
              f"URL:{e['url']}", "TRANSP:TRANSPARENT", "END:VEVENT"]
    return "\r\n".join(_fold(x) for x in L + ["END:VCALENDAR"]) + "\r\n"


def write(out: Path, results: dict, cal: dict, names: dict) -> int:
    d = Path(out) / "calendar"
    d.mkdir(parents=True, exist_ok=True)
    co, inst = company_events(results, names), official_events(cal)
    for f, title, ev in (("all", "SAINHE: results and official dates", co + inst), ("companies", "SAINHE: company results", co), ("institutions", "SAINHE: official economic dates", inst)):
        (d / f"{f}.ics").write_bytes(ics(title, sorted(ev, key=lambda e: (e["date"], e["title"]))).encode())
    return len(co) + len(inst)


def view(results: dict, names: dict, today: dt.date | None = None) -> dict:
    """What the page shows: the dates to come, and the companies without one."""
    t = (today or dt.date.today()).isoformat()
    name = lambda e: {**e, "name": names.get(e["ticker"], e["ticker"])}
    return {"read_on": results.get("read_on"), "results": [name(e) for e in results.get("results", []) if e["date"] >= t], "none": [name(e) for e in results.get("none", [])]}


def agenda(cal: dict, results: dict, names: dict, today: dt.date | None = None) -> dict:
    """What the News section shows: every date to come, the economy and the companies in one list, and the companies without a date."""
    v, t = view(results, names, today), (today or dt.date.today()).isoformat()
    ev = [{"date": e["date"], "kind": "economy", "name": e["what"], "what": e["by"], "by": e["by"], "url": e["url"], "read_on": cal.get("read_on")} for e in cal.get("events", []) if e["date"] >= t]
    ev += [{"date": e["date"], "kind": "company", "name": e["name"], "what": e["what"], "by": e["by"], "url": e["url"], "read_on": e["read_on"]} for e in v["results"]]
    return {"events": sorted(ev, key=lambda e: (e["date"], e["kind"] != "economy", e["name"])), "none": v["none"]}

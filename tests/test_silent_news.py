"""« Silent source » means a feed that gave no headline in the last fetch, not one absent from the five shown per region
(CNBC gave 30 on 22 Dec 2026, all older than MarketWatch's five). python tests/test_silent_news.py"""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "boxes")]
import requests

import box_03_news
import fetch_news
import measure_checks
import schema
from config import RSS_SOURCES

bad = 0


def case(name, got, want):
    global bad
    ok = got == want; bad += not ok
    print("✓" if ok else "✗", name, "" if ok else f"→ {got}")


NAMES = [s.get("name") for s in RSS_SOURCES.values()]
case("every feed has the name the site publishes", NAMES, schema.SOURCES["news"].removeprefix("RSS: ").split(", "))


class Answer:
    def __init__(self, status, body): self.status_code, self.content = status, body.encode()
    def raise_for_status(self):
        if self.status_code >= 400: raise requests.exceptions.HTTPError(f"{self.status_code} Client Error: Forbidden for C:\\private", response=self)      # as requests does


def rss(*titles):
    return "<rss version='2.0'><channel>" + "".join(f"<item><title>{t}</title><link>https://x.test/{i}</link></item>" for i, t in enumerate(titles)) + "</channel></rss>"


ANSWERS = {1: Answer(200, rss("Rates rise", "Oil falls")), 2: Answer(403, ""), 3: Answer(200, rss("The markets podcast")),
           4: Answer(200, "<html><body>This page has moved</body></html>"), 6: Answer(200, rss()), 7: Answer(200, rss("Gilts fall"))}
BY_URL = {RSS_SOURCES[i]["url"]: a for i, a in ANSWERS.items()}
fetch_news.requests.get = lambda url, **k: BY_URL.get(url) or Answer(200, rss(f"News of {url}"))
fetch_news.time.sleep = lambda s: None
con = sqlite3.connect(":memory:")
con.execute("CREATE TABLE news (hash TEXT UNIQUE, source_id INT, region TEXT, lang TEXT, titre TEXT, lien TEXT, resume TEXT, ts_pub TEXT, ts_fetch TEXT)")
case("a base without the record yet: the box still builds, and says nothing", box_03_news.render(con)["data"].get("fetch"), [])


class Kept:                                        # main() closes its base; the test reads it afterwards
    def __getattr__(self, n): return getattr(con, n)
    def close(self): pass


said, dates, real = [], [], fetch_news.refresh_dates
fetch_news.refresh_dates = dates.append            # no network here: the dates are tried below
fetch_news.db.connect = lambda: Kept()
fetch_news.log.warning = fetch_news.log.error = lambda m, *a: said.append(m % a)
fetch_news.main()
rows = {r["source"]: r for r in box_03_news.render(con)["data"].get("fetch", [])}
case("headlines counted for a feed that answers", (rows.get("Bloomberg") or {}).get("given"), 2)
for name, words in (("CNBC", "403"), ("MarketWatch", "news_filter"), ("SCMP", "not a feed"), ("FT", "no entry")):
    r = rows.get(name) or {}
    case(f"{name}: nothing given, reason recorded", (r.get("given"), words in str(r.get("reason"))), (0, True))
    case(f"{name}: no raw message is published", "private" in str(r.get("reason")), False)
    case(f"{name}: named with its reason in the log", any(name in s and words in s for s in said), True)

case("the next dates are read again with the news", len(dates), 1)
con.execute("CREATE TABLE app_state (key TEXT PRIMARY KEY, value TEXT, ts TEXT)")
def refused(*a, **k): raise fetch_news.subprocess.TimeoutExpired("official.py", 180)
case("dates that cannot be read never stop the news, and nothing is kept", (real(con, refused), con.execute("SELECT COUNT(*) FROM app_state").fetchone()[0]), (False, 0))
case("dates read: both lists are kept for the next builds", (real(con, lambda *a, **k: None), con.execute("SELECT COUNT(*) FROM app_state").fetchone()[0]), (True, 2))

silent = getattr(measure_checks, "silent_sources", lambda news: "missing")
shown = lambda fetch: {"source": "RSS: Bloomberg, CNBC", "data": {"par_region": {"USA": [{"lien": "https://www.marketwatch.com/a"}]}, "fetch": fetch}}
ok = [{"source": "Bloomberg", "given": 17, "reason": None}, {"source": "CNBC", "given": 30, "reason": None}]
case("CNBC read but outranked on the page: not silent", silent(shown(ok)), [])
case("CNBC refused: silent, with the reason", silent(shown([ok[0], {"source": "CNBC", "given": 0, "reason": "HTTP 403"}])), ["CNBC: HTTP 403"])
case("a published source the fetch never read is silent", silent(shown(ok[:1])), ["CNBC: not read by the last fetch"])
case("no record published: not measured, never counted as good", silent(shown([])), None)
print(f"silent news: {'all good' if not bad else str(bad) + ' to fix'}"); sys.exit(1 if bad else 0)

"""A headline of a paper leads to a plain https address, or to nothing: a feed taken over cannot place another kind of link.   python tests/test_news_links.py"""
import sqlite3, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "boxes"), str(ROOT / "scripts")]
import box_03_news as box
import fetch_news
from config import RSS_SOURCES
from news_filter import safe_link

bad = 0


def case(name, got, want):
    global bad
    ok = got == want; bad += not ok
    print("✓" if ok else "✗", name, "" if ok else f"→ {got!r}, want {want!r}")


GOOD = ["https://www.scmp.com/economy/article/3300000/a-title?utm_source=rss_feed", "https://asia.nikkei.com/a#b", "https://news.example.co.uk/a,b;c=1&d=%C3%A9", "https://xn--caf-dma.example/a"]
WRONG = ["javascript:alert(1)", "JavaScript:alert(1)", "data:text/html,<p>x", "http://www.scmp.com/a", "//evil.example/a", "/a", "", None, "https://", "https://localhost/a", "https://10.0.0.1/a",
         "https://www.scmp.com@evil.example/a", "https://evil.example/a b", "https://evil.example/\"onclick=x", "java\nscript:alert(1)", "https:\\\\evil.example", "https://[bad/a", "ftp://a.example/b"]
for u in GOOD: case(f"kept as given: {u}", safe_link(u), u)
for u in WRONG: case(f"refused: {u!r}", safe_link(u), "")

NOW = datetime(2026, 12, 25, 22, tzinfo=timezone.utc)
feed = "<rss version='2.0'><channel>" + "".join(f"<item><title>{t}</title><link>{u}</link><pubDate>Fri, 25 Dec 2026 12:00:00 GMT</pubDate></item>" for t, u in (("Rates rise", "https://x.test/1"), ("Oil falls", "javascript:alert(1)"))) + "</channel></rss>"
fetch_news.requests.get = lambda url, **k: type("A", (), {"content": feed.encode(), "raise_for_status": lambda self: None})()
sid = next(iter(RSS_SOURCES)); rows, _ = fetch_news.fetch_feed(sid)
case("the fetch keeps the headline and drops its wrong link", [(a["titre"], a["lien"]) for a in rows], [("Rates rise", "https://x.test/1"), ("Oil falls", "")])
con = sqlite3.connect(":memory:")
con.execute("CREATE TABLE news (hash TEXT, source_id INT, region TEXT, lang TEXT, titre TEXT, lien TEXT, resume TEXT, ts_pub TEXT, ts_fetch TEXT)")
con.execute("INSERT INTO news VALUES ('1', ?, '', 'EN', 'Oil falls', 'javascript:alert(1)', '', '2026-12-25T12:00:00Z', '')", (sid,))
case("one already in the base is shown without its link", [a["lien"] for a in box.render(con, now=NOW)["data"]["map"]["headlines"]], [""])
sys.exit(1 if bad else 0)

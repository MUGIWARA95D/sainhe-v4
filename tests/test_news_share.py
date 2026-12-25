"""No paper fills a region: at most one headline in three, five papers at least per region, and nothing of the day before.   python tests/test_news_share.py"""
import sqlite3, sys, tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "boxes"), str(ROOT / "scripts")]
import box_03_news as box
import fetch_news
from config import RSS_SOURCES
from news_filter import today_from
from news_region import read

bad = 0


def case(name, got, want):
    global bad
    ok = got == want; bad += not ok
    print("✓" if ok else "✗", name, "" if ok else f"→ {got}, want {want}")


NOW = datetime(2026, 12, 25, 22, tzinfo=timezone.utc)      # 23:00 in Paris: 23 hours of the day are behind
ID = {s["name"]: i for i, s in RSS_SOURCES.items()}
ago = lambda h: (NOW - timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")


def day(rows):
    """rows: (paper, hours ago, title)"""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE news (hash TEXT, source_id INT, region TEXT, lang TEXT, titre TEXT, lien TEXT, resume TEXT, ts_pub TEXT, ts_fetch TEXT)")
    con.executemany("INSERT INTO news VALUES (?,?,'','EN',?,?,'',?,'')", [(str(n), ID[p], t, f"https://x.test/{n}", ago(h)) for n, (p, h, t) in enumerate(rows)])
    return box.render(con, now=NOW)["data"]


tab = lambda data, r: sorted((a for a in data["map"]["headlines"] if r in a["tabs"]), key=lambda a: a["tabs"][r])     # as the page does

# the papers
for region in ("GLOBAL", "USA", "EU", "ASIE"):
    papers = [s for s in RSS_SOURCES.values() if s["region"] == region]
    case(f"{region}: five papers at least, from five cities at least", (len({s["name"] for s in papers}) >= 5, len({s["city"] for s in papers}) >= 5), (True, True))
case("every paper has its own name and address", (len(ID), len({s["url"] for s in RSS_SOURCES.values()})), (len(RSS_SOURCES),) * 2)
case("a paper written for one country keeps its region when it names no place", read("House prices rise again", "", "RTÉ")["regions"], ["EU"])
case("the SCMP writes for the world: no place named, World", read("The year in pictures", "", "SCMP")["regions"], ["GLOBAL"])

# 25 Dec 2026: the SCMP gave 34 of the 43 headlines of Asia
busy = [("SCMP", h / 10, f"Hong Kong story {h}") for h in range(30)] + [(p, 5 + n, f"Tokyo story {p} {n}") for p in ("Japan Today", "CNA", "FT", "Bloomberg") for n in range(4)]
data = day(busy); asia = Counter(a["source"] for a in tab(data, "ASIE"))
case("one headline in three at most, and as many as that allows", (asia["SCMP"], sum(asia.values())), (8, 24))
case("the newest ones of the paper are kept, newest first", [a["titre"] for a in tab(data, "ASIE") if a["source"] == "SCMP"], [f"Hong Kong story {h}" for h in range(8)])
case("what was left aside is counted, never hidden", data["papers"]["ASIE"]["SCMP"], {"shown": 8, "read": 30})
names = [a["source"] for a in tab(data, "ASIE")]
case("the rule holds from the top of the list: two other papers between two headlines of the same one", [n for i, n in enumerate(names) if n in names[max(0, i - 2):i]], [])
case("the five of the data file are the first five of the page", [a["titre"] for a in data["par_region"]["ASIE"]], [a["titre"] for a in tab(data, "ASIE")][:5])
case("the newest of all comes first", tab(data, "ASIE")[0]["ts_pub"], max(a["ts_pub"] for a in tab(data, "ASIE")))
case("papers that do not crowd: newest first, unchanged", [a["source"] for a in tab(day([("FT", 1, "Tokyo a"), ("CNA", 2, "Tokyo b"), ("SCMP", 3, "Tokyo c"), ("FT", 4, "Tokyo d"), ("CNA", 5, "Tokyo e"), ("SCMP", 6, "Tokyo f")]), "ASIE")], ["FT", "CNA", "SCMP"] * 2)

case("nothing is left aside when no paper weighs too much", sum(Counter(a["source"] for a in tab(day(busy[-16:]), "ASIE")).values()), 16)
two = day([("SCMP", h, f"Hong Kong story {h}") for h in range(1, 9)] + [("SCMP", 9.5, "US and China extend trade truce"), ("CNBC", 2, "Jobs report")] + [(p, 3, f"US {p}") for p in ("NYT", "FT")])
truce = next(a for a in two["map"]["headlines"] if a["titre"].startswith("US and China"))
case("a headline about two regions keeps both names even where a tab leaves it aside", (truce["regions"], "USA" in truce["tabs"], "ASIE" in truce["tabs"]), (["GLOBAL", "USA", "ASIE"], True, False))
# the day (the owner, 25 Dec 2026: « chaque jour tu effaces les liens de la veille »)
case("midnight in Paris, winter then summer", (today_from(NOW), today_from(datetime(2026, 7, 1, 22, 30, tzinfo=timezone.utc))), ("2026-12-24T23:00:00Z", "2026-07-01T22:00:00Z"))
late = day([("Japan Today", 22.9, "Tokyo today"), ("CNA", 23.1, "Tokyo yesterday"), ("SCMP", 100, "Hong Kong old")])
case("one minute of yesterday is too old, even on a quiet day", [a["titre"] for a in late["map"]["headlines"]], ["Tokyo today"])
case("nor in the data file", [a["titre"] for v in late["par_region"].values() for a in v], ["Tokyo today"])

with tempfile.TemporaryDirectory() as d:
    f = Path(d) / "x.db"; con = sqlite3.connect(f)
    con.execute("CREATE TABLE news (hash TEXT UNIQUE, source_id INT, region TEXT, lang TEXT, titre TEXT, lien TEXT, resume TEXT, ts_pub TEXT, ts_fetch TEXT)")
    row = lambda n, at: dict(hash=n, source_id=1, region="", lang="EN", titre=n, lien=f"https://x.test/{n}", resume="", ts_pub=at, ts_fetch=ago(0))
    con.execute("INSERT INTO news VALUES ('left','1','','EN','left','https://x.test/left-from-yesterday','',?,?)", (ago(30), ago(1))); con.commit()
    case("a feed still carries yesterday: only today enters the base", fetch_news.insert_articles(con, [row("today", ago(2)), row("yesterday", ago(24)), row("undated", None)], NOW), 1)
    fetch_news.purge_old_news(con, NOW)
    case("the base holds today only", [r[0] for r in con.execute("SELECT hash FROM news")], ["today"])
    con.close(); case("erased from the file itself, not only from the table", b"left-from-yesterday" in f.read_bytes(), False)
sys.exit(1 if bad else 0)

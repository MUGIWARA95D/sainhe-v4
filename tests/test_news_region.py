"""A headline goes to the regions it is about, not to the country of its newspaper.   python tests/test_news_region.py"""
import sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "boxes")]
import box_03_news
from news_region import regions_of

bad = 0


def case(name, got, want):
    global bad
    ok = got == want; bad += not ok
    print("✓" if ok else "✗", name, "" if ok else f"→ {got}, want {want}")


# Real titles of 24 Dec 2026, with the region a reader gives them.
for title, summary, source, want in [
    ("KPMG global bosses approve bailout of scandal-hit Australia business", "", "FT", ["GLOBAL"]),
    ("Democrats acquire the ‘Jesus-speak secret sauce’", "", "FT", ["USA"]),
    ("Tokyo’s dying nightlife", "", "FT", ["ASIE"]),
    ("Dutch court orders Meta to halt smart glasses sales over privacy fears", "", "SCMP", ["GLOBAL", "USA", "EU"]),
    ("Wretched weather in US prompts holiday travel chaos", "", "SCMP", ["USA"]),
    ("Soy Steady as Market Weighs Extension of US-China Trade Truce", "", "Bloomberg", ["GLOBAL", "USA", "ASIE"]),
    ("Uruguay Hikes Key Rate to 6.25% Amid Above Target Inflation", "", "Bloomberg", ["GLOBAL"]),
    ("Chinese woman mocked for building US$16,000 courtyard that looks like graveyard", "", "SCMP", ["ASIE"]),
    ("Ueda Sees AI as Key Factor for Timing, Pace of Rate Hikes", "Bank of Japan Governor Kazuo Ueda identified the AI boom", "Bloomberg", ["ASIE"]),
    ("A £4.5 Billion Surge in Gilt Futures Trading Puzzles Market", "", "Bloomberg", ["EU"]),
    ("My brother is broke. My parents are selling him their $850,000 house at a discount.", "", "MarketWatch", ["USA"]),
    ("Giant airship company goes into administration", "", "BBC", ["EU"]),
    ("Embattled asset managers notch up record dealmaking streak", "", "FT", ["GLOBAL"]),
    ("Let us talk about it: they target growth", "", "FT", ["GLOBAL"]),
]:
    case(title[:70], regions_of(title, summary, source)[0], want)
case("the words that decided are given", regions_of("Dutch court orders Meta to halt sales")[1], ["Meta", "Dutch"])
case("the title decides before the summary", regions_of("Tokyo’s dying nightlife", "Fewer Americans and Germans")[0], ["ASIE"])

con = sqlite3.connect(":memory:")
con.execute("CREATE TABLE news (hash TEXT, source_id INT, region TEXT, lang TEXT, titre TEXT, lien TEXT, resume TEXT, ts_pub TEXT, ts_fetch TEXT)")
rows = [("a", 6, "EU", "Tokyo’s dying nightlife", "10:00"), ("b", 4, "ASIE", "US and China extend trade truce", "11:00"), ("c", 1, "GLOBAL", "ECB holds rates", "09:00")]
con.executemany("INSERT INTO news VALUES (?,?,?,'EN',?,'https://x.test/'||?,'','2026-12-24T'||?||':00Z','')", [(h, s, r, t, h, d) for h, s, r, t, d in rows])
box = box_03_news.render(con)["data"]
tabs = {k: [a["titre"] for a in v] for k, v in box["par_region"].items()}
case("headlines stored before the change are sorted too", tabs, {"GLOBAL": [rows[1][3]], "USA": [rows[1][3]], "EU": [rows[2][3]], "ASIE": [rows[1][3], rows[0][3]]})
a = box["par_region"]["ASIE"][0]
case("each one names its paper, its regions and the words that decided", (a["source"], a["regions"], a["sorted_by"]), ("SCMP", ["GLOBAL", "USA", "ASIE"], ["US", "China"]))
case("a headline in several tabs counts once", box["total"], 3)
sys.exit(1 if bad else 0)

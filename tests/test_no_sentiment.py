"""The « Sentiment » box was replaced by Rotation: nothing may carry its name again (22 Dec 2026).   python tests/test_no_sentiment.py

The name was still on the module, its template and /data/sentiment.json, calc.py still computed and stored a « sentiment score »
nobody read, and Learn still explained the box. The ordinary word stays allowed in the few sentences listed here."""
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
ALLOWED = ("negative for EM sentiment broadly", "sentiment gauge and a tactical signal", "sentiment risk: are markets hedging",
           "treat as sentiment, not truth", "treat them as sentiment, not truth")
SKIP = ("tests/test_no_sentiment.py", "tests_front/content_baseline.json", "tests_front/content_exceptions.json", "data/")
fails = 0


def check(name, bad):
    global fails
    fails += bool(bad)
    print("✓" if not bad else "✗", name, "" if not bad else f"→ {bad[:12]}")


files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.split("\n")
files = [f for f in files if f and (ROOT / f).exists() and not f.startswith(SKIP)]
check("no file carries the name", [f for f in files if "sentiment" in f.lower()])
bad = []
for f in files:
    if Path(f).suffix not in (".py", ".html", ".js", ".mjs", ".json", ".yml", ".md", ".txt", ".css"):
        continue
    for i, line in enumerate((ROOT / f).read_text(encoding="utf-8", errors="replace").split("\n"), 1):
        for a in ALLOWED:
            line = line.replace(a, "")
        if "sentiment" in line.lower() and "DROP TABLE IF EXISTS sentiment_history" not in line:
            bad.append(f"{f}:{i}")
check("no code, page or data file names it", bad)

# the database: a new one never has it, an old one loses its table and keeps everything else
from scripts import db_init                                             # noqa: E402

with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "old.db"
    con = sqlite3.connect(p)
    con.executescript("CREATE TABLE sentiment_history (ticker TEXT, date TEXT); INSERT INTO sentiment_history VALUES ('A','2026-12-21');"
                      "CREATE TABLE app_state (key TEXT PRIMARY KEY, value TEXT, ts TEXT); INSERT INTO app_state VALUES ('k','v','t');")
    con.close()
    db_init.DB_PATH = p
    db_init.db.connect = lambda *a, **k: sqlite3.connect(p)
    db_init.init_db()
    con = sqlite3.connect(p)
    sql = [r[0] for r in con.execute("SELECT sql FROM sqlite_master WHERE sql LIKE '%sentiment%'")]
    check("the old table is gone, no new one asks for it", sql)
    check("the rest of the database is untouched", [] if con.execute("SELECT value FROM app_state WHERE key='k'").fetchone() == ("v",) else ["app_state lost"])
    con.close()
print("sentiment:", f"{fails} to fix" if fails else "all good"); sys.exit(1 if fails else 0)

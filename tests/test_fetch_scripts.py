"""Exchange rates, headlines, code backup and price audit: what these scripts do with an answer (23 Dec 2026).   python tests/test_fetch_scripts.py"""
import sqlite3, sys, tempfile, zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import fetch_fx as fx, fetch_news as news, gdrive_backup_code as backup, verify_data as audit
bad = 0
def check(what, got, want=True):
    global bad; ok = got == want; bad += not ok; print("✓" if ok else "✗", what, "" if ok else f"got {got}, want {want}")
class R:
    def __init__(self, d): self.d = d
    def raise_for_status(self): pass
    def json(self): return self.d
# exchange rates
real = fx.requests.get, fx._fetch_yfinance
fx.requests.get = lambda *a, **k: R({"date": "2026-12-22", "rates": {"EUR": 0.85}}); fx._fetch_yfinance = lambda: {"USD_EUR": 9.9, "USD_HKD": 7.8}
got = fx.fetch_rates()
check("the ECB rate is kept, Yahoo only fills the missing pairs", (got["USD_EUR"], got["USD_HKD"]), (0.85, 7.8))
check("the source of each rate is recorded with its date", "2026-12-22" in fx.SOURCES["USD_EUR"] and "Yahoo" in fx.SOURCES["USD_HKD"])
def down(*a, **k): raise OSError("down")
fx.requests.get = down; fx._fetch_yfinance = lambda: {}
check("both sources down: no rate, never an invented one", fx.fetch_rates(), {})
con = sqlite3.connect(":memory:"); con.executescript("CREATE TABLE fx_rates(pair TEXT, ts TEXT, rate REAL, UNIQUE(pair,ts)); CREATE TABLE fx_daily(pair TEXT, date TEXT, rate REAL, UNIQUE(pair,date));")
now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
fx.insert_rates(con, {"USD_EUR": 0.85}, now); fx.insert_rates(con, {"USD_EUR": 0.86}, now)
check("a second fetch of the day corrects the daily rate", con.execute("SELECT rate FROM fx_daily").fetchall(), [(0.86,)])
fx.requests.get, fx._fetch_yfinance = real
# headlines
check("a date is written in universal time", news._parse_date({"published": "Tue, 22 Dec 2026 10:00:00 +0100"}), "2026-12-22T09:00:00Z")
check("no date in the feed: none is invented", news._parse_date({"title": "x"}), None)
con = sqlite3.connect(":memory:"); con.execute("CREATE TABLE news(hash TEXT UNIQUE, source_id, region, lang, titre, lien, resume, ts_pub, ts_fetch)")
a = dict(hash="h", source_id=1, region="USA", lang="en", titre="T", lien="", resume="", ts_pub=None, ts_fetch=now)
news.insert_articles(con, [a]); news.insert_articles(con, [a]); check("the same headline is stored once", con.execute("SELECT COUNT(*) FROM news").fetchone()[0], 1)
news.insert_articles(con, [{**a, "hash": "old", "ts_fetch": (datetime.now(timezone.utc) - timedelta(days=news.NEWS_RETENTION_DAYS + 1)).strftime("%Y-%m-%dT%H:%M:%SZ")}])
news.purge_old_news(con); check("old headlines go, today's stay", con.execute("SELECT hash FROM news").fetchall(), [("h",)])
# code backup: the secrets and the base never leave
with tempfile.TemporaryDirectory() as d:
    r = Path(d) / "repo"; (r / "db").mkdir(parents=True); (r / ".git").mkdir()
    for f in (".env", "sainhe.db", "db/x.db", ".git/config", "config.py"): (r / f).write_text("x")
    backup.REPO_ROOT = r; backup.create_zip(Path(d) / "b.zip")
    check("the archive holds the code and neither .env nor the base", zipfile.ZipFile(Path(d) / "b.zip").namelist(), ["config.py"])
# price audit
con = sqlite3.connect(":memory:"); con.executescript("CREATE TABLE prices(ticker,date,open,high,low,close,volume); CREATE TABLE snapshot(ticker, close, ts_update);")
con.executemany("INSERT INTO prices VALUES ('X',?,1,1.1,1,1,?)", [(f"2026-11-{i:02d}", 1000 if i < 29 else 100) for i in range(1, 30)])
check("a session with a tenth of its usual volume is reported", [f[0] for f in audit.audit_ticker(con, "X")], ["VOL_LOW"])
con.execute("INSERT INTO snapshot VALUES ('X', 2, '')"); check("a displayed price that is not the last close is reported", [f[0] for f in audit.audit_snapshot(con)], ["SNAPSHOT_STALE"])
print("fetch scripts:", "all passed" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)

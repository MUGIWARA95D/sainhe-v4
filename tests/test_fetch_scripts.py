"""Exchange rates, headlines and price audit: what these scripts do with an answer (23 Dec 2026).   python tests/test_fetch_scripts.py"""
import sqlite3, sys
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import fetch_fx as fx, fetch_news as news, verify_data as audit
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
# 29 Dec 2026: the Korea Herald writes its offset with a colon; Python drops it, and 09:32 in Seoul was published as 09:32 universal time
check("offset_with_colon: 09:32 in Seoul is 00:32 in universal time", news._parse_date({"published": "Tue, 29 Dec 2026 09:32:49 +09:00"}), "2026-12-29T00:32:49Z")
check("offset_with_colon: west of Greenwich too", news._parse_date({"published": "Tue, 29 Dec 2026 09:32:49 -05:30"}), "2026-12-29T15:02:49Z")
check("offset_with_colon: a time without any offset is not guessed", news._parse_date({"published": "Tue, 29 Dec 2026 09:32:49"}), None)
check("offset_with_colon: GMT and -0000 stay universal time", [news._parse_date({"published": f"Tue, 29 Dec 2026 09:32:49 {z}"}) for z in ("GMT", "-0000")], ["2026-12-29T09:32:49Z"] * 2)
check("an ISO date is read too (DW: 20 headlines read, none ever shown)", [news._parse_date({"updated": x}) for x in ("2026-12-29T11:42:00Z", "2026-12-29T11:42:00+01:00", "2026-12-29")], ["2026-12-29T11:42:00Z", "2026-12-29T10:42:00Z", None])
check("no date in the feed: none is invented", news._parse_date({"title": "x"}), None)
con = sqlite3.connect(":memory:"); con.execute("CREATE TABLE news(hash TEXT UNIQUE, source_id, region, lang, titre, lien, resume, ts_pub, ts_fetch)")
a = dict(hash="h", source_id=1, region="USA", lang="en", titre="T", lien="", resume="", ts_pub=now, ts_fetch=now)
news.insert_articles(con, [a]); news.insert_articles(con, [a]); check("the same headline is stored once", con.execute("SELECT COUNT(*) FROM news").fetchone()[0], 1)
noon = datetime(2026, 12, 29, 12, tzinfo=timezone.utc)
news.insert_articles(con, [dict(a, hash=h, ts_pub=f"2026-12-29T{h}:00Z") for h in ("11:59", "12:01")], noon)
check("offset_with_colon: a headline dated later than now is not published", con.execute("SELECT hash FROM news WHERE hash != 'h'").fetchall(), [("11:59",)])
# price audit
con = sqlite3.connect(":memory:"); con.executescript("CREATE TABLE prices(ticker,date,open,high,low,close,volume); CREATE TABLE snapshot(ticker, close, ts_update);")
con.executemany("INSERT INTO prices VALUES ('X',?,1,1.1,1,1,?)", [(f"2026-11-{i:02d}", 1000 if i < 29 else 100) for i in range(1, 30)])
check("a session with a tenth of its usual volume is reported", [f[0] for f in audit.audit_ticker(con, "X")], ["VOL_LOW"])
con.execute("INSERT INTO snapshot VALUES ('X', 2, '')"); check("a displayed price that is not the last close is reported", [f[0] for f in audit.audit_snapshot(con)], ["SNAPSHOT_STALE"])
print("fetch scripts:", "all passed" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)

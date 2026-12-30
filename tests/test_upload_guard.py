"""An upload never replaces the base on Drive by a poorer one (23 Dec 2026).   python tests/test_upload_guard.py"""
import sqlite3, sys, tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_prices, gdrive_sync as g
bad = 0
def check(what, ok): global bad; bad += not ok; print("✓" if ok else "✗", what)
def base(p, prices=1000, news=5, last="2026-12-22", table=True):
    p.unlink(missing_ok=True)
    with closing(sqlite3.connect(p)) as c:
        c.execute("CREATE TABLE prices (ticker TEXT, date TEXT)"); c.executemany("INSERT INTO prices VALUES ('X', ?)", [(last,)] * prices)
        if table: c.execute("CREATE TABLE news (id INTEGER)"); c.executemany("INSERT INTO news VALUES (?)", [(i,) for i in range(news)])
        c.commit()
    return p
def fill(p, small=300, young=41, macro=100, asked="2026-12-22"):
    """One large company, a small one, one listed 41 sessions ago, the macro history, and the closes asked again."""
    p.unlink(missing_ok=True)
    with closing(sqlite3.connect(p)) as c:
        c.execute("CREATE TABLE prices (ticker TEXT, date TEXT)")
        for ticker, n in (("BIG", 20000), ("SMALL", small), ("YOUNG", young)):
            c.executemany("INSERT INTO prices VALUES (?, '2026-12-22')", [(ticker,)] * n)
        c.execute("CREATE TABLE macro_liquidity (id INTEGER)"); c.executemany("INSERT INTO macro_liquidity VALUES (?)", [(i,) for i in range(macro)])
        c.execute("CREATE TABLE missing_asks (ticker TEXT, date TEXT, asks INTEGER, last TEXT, listed INTEGER, PRIMARY KEY(ticker, date))")
        c.execute("INSERT INTO missing_asks VALUES ('^AXJO', ?, 1, '2026-12-24T03:17:00+00:00', 1)", (asked,)); c.commit()
    return p
class Files:
    sent = 0
    def files(self): return self
    def update(self, **k): Files.sent += 1; return self
    def execute(self): return {}
with tempfile.TemporaryDirectory() as d:
    d = Path(d); old = base(d / "old.db"); new = d / "new.db"
    check("a richer base goes through", g.loss_problem(base(new, 1010, last="2026-12-23"), old) is None)
    check("the few lines removed by a repair go through", g.loss_problem(base(new, 990), old) is None)
    check("an empty base is refused", "prices" in (g.loss_problem(base(new, 0), old) or ""))
    check("one tenth of the prices lost is refused", "prices" in (g.loss_problem(base(new, 900), old) or ""))
    check("headlines emptied by age do not block the prices", g.loss_problem(base(new, news=0), old) is None)
    check("a missing table is refused", "news" in (g.loss_problem(base(new, table=False), old) or ""))
    check("an older base is refused", "older" in (g.loss_problem(base(new, last="2026-12-19"), old) or ""))
    (d / "broken.db").write_bytes(b"not a base"); check("a damaged copy on Drive may be replaced", g.loss_problem(base(new), d / "broken.db") is None)
    # Each history taken alone: a small company weighs nothing in the total (24 Dec 2026).
    fill(old)
    check("a small company that loses half of its sessions is refused, and named", "SMALL" in (g.loss_problem(fill(new, small=150), old) or ""))
    check("a small company wholly lost is refused", "SMALL" in (g.loss_problem(fill(new, small=0), old) or ""))
    check("a company listed lately and wholly lost is refused", "YOUNG" in (g.loss_problem(fill(new, young=0), fill(d / "young.db", young=23)) or ""))
    check("the largest clean-up of fetch_prices (8 sessions) goes through", g.loss_problem(fill(new, young=33), old) is None)
    check("a macro history cut to one line is refused", "macro_liquidity" in (g.loss_problem(fill(new, macro=1), old) or ""))
    # 25 Dec 2026: two tables that nothing read are gone, and past regional results are kept 30 days.
    with closing(sqlite3.connect(fill(old))) as c:
        for t in ("metrics", "intraday_volume", "rperf"): c.execute(f"CREATE TABLE {t} (id INTEGER)"); c.executemany(f"INSERT INTO {t} VALUES (?)", [(i,) for i in range(500)])
        c.commit()
    with closing(sqlite3.connect(fill(new))) as c: c.execute("CREATE TABLE rperf (id INTEGER)"); c.execute("INSERT INTO rperf VALUES (1)"); c.commit()
    check("the tables taken out on purpose do not block the upload", g.loss_problem(new, old) is None)
    fill(old)
    # The list of closes asked again empties itself after 30 days: the news job must still be able to save (real clean-up).
    fill(new)
    with closing(sqlite3.connect(new)) as c:
        fetch_prices.catch_up(c, [], datetime(2027, 1, 23, 9, tzinfo=timezone.utc))
        left = c.execute("SELECT COUNT(*) FROM missing_asks").fetchone()[0]
    check("the list of closes asked again, emptied by age, does not block the upload", left == 0 and g.loss_problem(new, old) is None)
    base(old); g._service = lambda: (Files(), "id"); g._fetch = lambda s, i, to: to.write_bytes(old.read_bytes()); g.DB_PATH = base(new, 0)
    try: g.upload(); stopped = False
    except SystemExit: stopped = True
    check("upload() stops before sending anything", stopped and Files.sent == 0)
    g.DB_PATH = base(new, 1001); g.upload(); check("upload() sends a good base once", Files.sent == 1)
print("upload guard:", "all passed" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)

"""An upload never replaces the base on Drive by a poorer one (23 Dec 2026).   python tests/test_upload_guard.py"""
import sqlite3, sys, tempfile
from contextlib import closing
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import gdrive_sync as g
bad = 0
def check(what, ok): global bad; bad += not ok; print("✓" if ok else "✗", what)
def base(p, prices=1000, news=5, last="2026-12-22", table=True, other=40, macro=100, asks=23):
    p.unlink(missing_ok=True)
    with closing(sqlite3.connect(p)) as c:
        c.execute("CREATE TABLE prices (ticker TEXT, date TEXT)"); c.executemany("INSERT INTO prices VALUES ('X', ?)", [(last,)] * prices)
        c.executemany("INSERT INTO prices VALUES ('Y', ?)", [(last,)] * (other if prices else 0))
        for t, n in (("macro_liquidity", macro), ("missing_asks", asks)): c.execute(f"CREATE TABLE {t} (id INTEGER)"); c.executemany(f"INSERT INTO {t} VALUES (?)", [(i,) for i in range(n)])
        if table: c.execute("CREATE TABLE news (id INTEGER)"); c.executemany("INSERT INTO news VALUES (?)", [(i,) for i in range(news)])
        c.commit()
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
    check("one company wholly lost is refused, however small", "Y" in (g.loss_problem(base(new, other=0), old) or ""))
    check("a repair that removes a tenth of one company goes through", g.loss_problem(base(new, other=36), old) is None)
    check("the macro history cut to one line is refused", "macro_liquidity" in (g.loss_problem(base(new, macro=1), old) or ""))
    check("the list of closes asked again, emptied by age, does not block the prices", g.loss_problem(base(new, asks=0), old) is None)
    check("a missing table is refused", "news" in (g.loss_problem(base(new, table=False), old) or ""))
    check("an older base is refused", "older" in (g.loss_problem(base(new, last="2026-12-19"), old) or ""))
    (d / "broken.db").write_bytes(b"not a base"); check("a damaged copy on Drive may be replaced", g.loss_problem(base(new), d / "broken.db") is None)
    g._service = lambda: (Files(), "id"); g._fetch = lambda s, i, to: to.write_bytes(old.read_bytes()); g.DB_PATH = base(new, 0)
    try: g.upload(); stopped = False
    except SystemExit: stopped = True
    check("upload() stops before sending anything", stopped and Files.sent == 0)
    g.DB_PATH = base(new, 1001); g.upload(); check("upload() sends a good base once", Files.sent == 1)
print("upload guard:", "all passed" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)

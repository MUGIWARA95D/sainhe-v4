"""A kept copy of the base can be taken back from Drive, checked, and the site built from it.   python tests/test_restore.py

No network, no secret: a fake Drive in memory stands for the real one, filled with several versions of a small base of
invented prices. The download, the integrity check and the choice of the versions to keep are the site's own functions.
NOT tested here: the real Google Drive, its credentials and the versions it really holds."""
import contextlib
import io
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httplib2

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
for k in ("GDRIVE_SA_KEY", "GDRIVE_FILE_ID"):          # nothing here may ever reach the real Drive
    os.environ.pop(k, None)
import gdrive_sync
import restore_db
from measure_checks import whole      # a page and the script files it calls

fails = n = 0


def check(name, ok, detail=""):
    global fails, n
    fails += not ok; n += 1
    print("✓" if ok else "✗", name, "" if ok else detail)


# ── the fake Drive ───────────────────────────────────────────────────────────
class Call:
    def __init__(self, result): self.result = result
    def execute(self): return self.result


class Media:
    """What MediaIoBaseDownload reads from a get_media request: the address, and an http that answers it."""
    def __init__(self, data): self.data, self.uri, self.headers, self.http = data, "memory://base", {}, self
    def request(self, uri, method="GET", body=None, headers=None, **kw):
        return httplib2.Response({"status": "200", "content-length": str(len(self.data))}), self.data


class Drive:
    """One file and its versions, oldest first. It can only be read: there is no way to write to it."""
    def __init__(self): self.versions = []
    def files(self):
        return type("Files", (), {"get_media": lambda _, fileId: Media(self.versions[-1]["data"])})()
    def revisions(self):
        drive = self

        class Revisions:
            def list(self, fileId, pageSize, fields, pageToken=None):
                i = int(pageToken or 0)                 # two versions a page, so that every page has to be read
                asked = set(re.findall(r"\w+", fields))  # like the real one: only the fields asked for come back
                page = {"revisions": [{k: v for k, v in r.items() if k != "data" and k in asked} for r in drive.versions[i:i + 2]]}
                if i + 2 < len(drive.versions) and "nextPageToken" in asked: page["nextPageToken"] = str(i + 2)
                return Call(page)

            def get_media(self, fileId, revisionId):
                r = next(r for r in drive.versions if r["id"] == revisionId)
                assert r["keepForever"], "Drive only gives back the content of a kept version"
                return Media(r["data"])
        return Revisions()


# ── a small base of invented prices, with the site's own tables ──────────────
INDEXES = {"^GSPC": 4111.11, "^GDAXI": 3222.22, "^HSI": 17333.33}


def make_base(path, shift):
    """One state of the base. `shift` moves every price: a page built from it shows which state was restored."""
    env = os.environ | {"DB_PATH": path.as_posix(), "PYTHONPATH": str(ROOT), "PYTHONUTF8": "1"}
    subprocess.run([sys.executable, str(ROOT / "scripts/db_init.py")], cwd=ROOT, env=env, check=True, capture_output=True)
    con = sqlite3.connect(path)
    day = datetime(2026, 12, 18)
    for ticker, close in INDEXES.items():
        c = round(close + shift, 2)
        con.executemany("INSERT INTO prices (ticker, date, close, adj_close, volume) VALUES (?,?,?,?,1000)",
                        [(ticker, f"{day - timedelta(days=i):%Y-%m-%d}", c - i / 10, c - i / 10) for i in range(600)])
        con.execute("INSERT INTO snapshot (ticker, ts_update, close, close_prev, chg_pct, dma_200, above_dma200, ret_1m, ret_1y) "
                    "VALUES (?, '2026-12-18T21:00:00Z', ?, ?, 0.5, ?, 1, 2.5, 8.5)", (ticker, c, c - 1, c - 50))
    con.execute("INSERT INTO macro_bandeau (ts, vix, us10y, us3m, dxy, erp, yield_curve, sp500_pe, sp500_earnings_yield) "
                "VALUES ('2026-12-18T21:00:00Z', 17, 4.5, 4.0, 101, 0.001, 0.5, 22, 0.045)")
    con.execute("INSERT INTO fx_rates (pair, ts, rate) VALUES ('USD_EUR', '2026-12-18T21:00:00Z', 0.9)")
    con.commit(); con.close()
    return path.read_bytes()


def corrupt_page(data):
    size = int.from_bytes(data[16:18], "big")
    at = size * (len(data) // size // 2)
    return data[:at] + b"\xab" * size + data[at + size:]


def history(tmp):
    """Weekly versions, kept by the rule of the nightly snapshot (gdrive_sync.revision_to_pin), and one daily version
    that is not kept. The two newest kept ones are damaged: a truncated file, then a corrupted page."""
    drive = Drive()
    good = [make_base(tmp / f"state{i}.db", shift) for i, shift in enumerate((0, 100, 200))]
    start = datetime(2026, 11, 20, tzinfo=timezone.utc)
    for rid, days, data in (("week1", 0, good[0]), ("week2", 7, good[1]), ("day9", 9, good[2]),
                            ("truncated", 14, good[2][:len(good[2]) // 2]), ("bad-page", 21, corrupt_page(good[2]))):
        when = start + timedelta(days=days)
        drive.versions.append({"id": rid, "modifiedTime": f"{when:%Y-%m-%dT%H:%M:%SZ}", "keepForever": False, "data": data})
        pin = gdrive_sync.revision_to_pin(drive.versions, when)
        for r in drive.versions:
            r["keepForever"] = r["keepForever"] or r["id"] == pin
    return drive


BUILD = """
import sys, pathlib, config
config.OUTPUT_DIR = pathlib.Path(sys.argv[1])      # the built site goes to a temporary folder, output/ is not touched
import render_html
render_html.render()
"""


def build_site(base, out):
    env = os.environ | {"DB_PATH": base.as_posix(), "PYTHONPATH": str(ROOT), "PYTHONUTF8": "1", "STOCK_ANALYSIS_LIVE": "true"}
    for k in ("FACTS_GATE", "BOX_ERRORS"):              # as strict as production: a box in error stops the build
        env.pop(k, None)
    return subprocess.run([sys.executable, "-c", BUILD, str(out)], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")


def quiet(f, *a):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        try:
            f(*a); return 0, out.getvalue()
        except SystemExit as e:
            return e.code, out.getvalue()


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        drive = history(tmp)
        gdrive_sync._service = lambda: (drive, "file-id")
        kept = [r["id"] for r in drive.versions if r["keepForever"]]
        check("the weekly rule keeps one version a week, not the daily one", kept == ["week1", "week2", "truncated", "bad-page"], kept)

        gdrive_sync.DB_PATH = tmp / "current.db"
        gdrive_sync.download()
        check("the plain download gives the newest version, and it is found damaged", bool(gdrive_sync.integrity_problem(gdrive_sync.DB_PATH)))

        code, text = quiet(restore_db.main, ["list"])
        check("list: every kept version of every page, newest first", code == 0 and re.findall(r"^(\S+)  ", text, re.M) == kept[::-1], text)

        for rid in ("truncated", "bad-page"):
            code, _ = quiet(restore_db.main, ["restore", str(tmp / f"{rid}.db"), "--id", rid])
            check(f"the {rid} version is refused and leaves no file", bool(code) and not (tmp / f"{rid}.db").exists(), code)

        base = tmp / "restored" / "sainhe.db"
        code, text = quiet(restore_db.main, ["restore", str(base)])
        check("restore takes the last good kept version", code == 0 and "version week2" in text, f"{code} {text}")
        if not base.exists():
            return
        check("the restored file passes the integrity check", gdrive_sync.integrity_problem(base) is None)
        check("it is that version, byte for byte", base.read_bytes() == drive.versions[1]["data"])
        check("rows are counted table by table", re.search(r"^\s*prices\s+1800$", text, re.M) and re.search(r"^\s*snapshot\s+3$", text, re.M), text)
        before = base.read_bytes()
        code, _ = quiet(restore_db.main, ["restore", str(base), "--id", "week1"])
        check("an existing file is never overwritten", bool(code) and base.read_bytes() == before)

        con = sqlite3.connect(tmp / "state0.db"); con.execute("DELETE FROM prices"); con.commit(); con.close()
        drive.versions.append({"id": "no-prices", "modifiedTime": "2026-12-18T00:00:00Z", "keepForever": True, "data": (tmp / "state0.db").read_bytes()})
        code, _ = quiet(restore_db.main, ["restore", str(tmp / "empty.db"), "--id", "no-prices"])
        check("a sound file without a single price is refused", bool(code) and not (tmp / "empty.db").exists(), code)
        drive.versions.pop()

        good = drive.versions[:2]
        drive.versions = drive.versions[3:]
        code, _ = quiet(restore_db.main, ["restore", str(tmp / "none.db")])
        check("no good kept version: it says so and writes nothing", bool(code) and not (tmp / "none.db").exists(), code)
        drive.versions = good + drive.versions

        out = tmp / "site"
        r = build_site(base, out)
        check("the site builds from the restored base", r.returncode == 0, (r.stdout + r.stderr)[-1500:])
        if r.returncode:
            return
        index, stock = (whole((out / f).read_text(encoding="utf-8"), lambda u: (out / u.lstrip("/")).read_text(encoding="utf-8")) if (out / f).exists() else "" for f in ("index.html", "stock-analysis.html"))
        for ticker, close in INDEXES.items():
            check(f"index page: the restored close of {ticker}", str(round(close + 100, 2)) in index)
            check(f"index page: no close of an older or a newer version of {ticker}",
                  str(close) not in index and str(round(close + 200, 2)) not in index)
        # the company figures come from data/stock/*.json, kept in git, not from the base
        check("Stock Analysis page: companies with figures", "AAPL" in stock and len(re.findall(r"\d+\.\d+", stock)) > 100, len(stock))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
    print(f"{n - fails}/{n} checks passed")
    sys.exit(1 if fails else 0)

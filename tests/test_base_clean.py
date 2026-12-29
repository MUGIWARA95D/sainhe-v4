"""Nothing dead comes back: settings, tables, indexes and tickers that no code reads (25 Dec 2026).   python tests/test_base_clean.py"""
import ast, os, re, sqlite3, subprocess, sys, tempfile
from datetime import date, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
tmp = tempfile.TemporaryDirectory(); os.environ["DB_PATH"] = str(Path(tmp.name) / "t.db")
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import pandas as pd
import calc, config, db_init
bad = 0
def check(what, got, want=True):
    global bad; ok = got == want; bad += not ok; print("✓" if ok else "✗", what, "" if ok else f"got {got}, want {want}")

files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "*.py", "*.html", "*.yml"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
code = {f: (ROOT / f).read_text(encoding="utf-8") for f in files if (ROOT / f).exists() and not f.startswith(("tests/", "sainhe_backend/tests/"))}

# 1. A setting that nobody reads promises something the site does not do (a retention of 365 days was written here, and never applied).
names = [t.id for n in ast.parse(code["config.py"]).body if isinstance(n, (ast.Assign, ast.AnnAssign))
         for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) if isinstance(t, ast.Name)]
everything = "\n".join(code.values())
check("every setting of config.py is read somewhere", [n for n in names if len(re.findall(rf"\b{n}\b", everything)) < 2], [])

# 2. The base, as an old copy would be: dead tables, repeated indexes, a ticker that came back but stayed switched off.
back, gone = next(iter(config.WATCHLIST)), sorted(config.RETIRED_TICKERS)[0]
con = sqlite3.connect(os.environ["DB_PATH"])
con.executescript(f"""CREATE TABLE metrics (id INTEGER, ticker, date); CREATE TABLE intraday_volume (id INTEGER);
CREATE TABLE prices (id INTEGER PRIMARY KEY, ticker TEXT, date TEXT, open, high, low, close, adj_close, volume, UNIQUE(ticker, date)); CREATE INDEX idx_prices_ticker_date ON prices (ticker, date DESC);
CREATE TABLE ticker_info (ticker TEXT PRIMARY KEY, nom, type, region, secteur, devise, volume_flag, actif);
INSERT INTO ticker_info VALUES ('{back}', 'x', 'watchlist', NULL, NULL, 'USD', 1, 0), ('{gone}', 'x', 'watchlist', NULL, NULL, 'USD', 1, 1), ('LEFT', 'x', 'etf_sector', 'USA', 'Energy', 'USD', 1, 1);
CREATE TABLE fx_daily (pair TEXT, date TEXT, rate REAL, PRIMARY KEY (pair, date)); INSERT INTO fx_daily VALUES ('USD_ILS', '2026-05-27', 3.6), ('USD_EUR', '2026-05-27', 0.9);""")
con.commit(); con.close()
db_init.init_db(); db_init.init_db()   # twice: the workflows run it before every job
con = sqlite3.connect(os.environ["DB_PATH"])
tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
check("the tables that nothing reads are gone", {"metrics", "intraday_volume"} & set(tables), set())
readers = "\n".join(v for f, v in code.items() if f.endswith(".py") and not f.startswith(("scripts/db_init", "scripts/gdrive_sync", ".github/")))
check("every table of the base is read by a script or a box", [t for t in tables if not re.search(rf"\b(FROM|JOIN)\s+{t}\b", readers, re.I)], [])
repeated = []
for t in tables:
    idx = [(r[1], r[3], tuple(c[2] for c in con.execute(f"PRAGMA index_info({r[1]})"))) for r in con.execute(f"PRAGMA index_list({t})")]
    repeated += [n for n, origin, cols in idx if origin == "c" and any(o != "c" and c[:len(cols)] == cols for _, o, c in idx)]
check("no index repeats a UNIQUE or a PRIMARY KEY", repeated, [])
check("the exchange rate of a currency that left is gone, the others stay", con.execute("SELECT pair FROM fx_daily").fetchall(), [("USD_EUR",)])
live = {r[0] for r in con.execute("SELECT ticker FROM ticker_info WHERE actif = 1")}
rows = {r[0]: r[1:5] + (r[6],) for r in db_init._build_seed_rows() if r[0] not in config.RETIRED_TICKERS}
wrong = [t for t, *r in con.execute("SELECT ticker, nom, type, region, secteur, volume_flag FROM ticker_info WHERE actif = 1") if tuple(r) != rows.get(t)]
check("each live ticker has the name and the place of config.py (KAP.IL was « Elbit Systems » in the base)", wrong, [])
wanted = {r[0] for r in db_init._build_seed_rows()} - set(config.RETIRED_TICKERS)
check("the live tickers are exactly those of config.py (one that came back is live, a retired one is not)", (sorted(live ^ wanted), back in live, gone in live), ([], True, False))

# 3. Past regional results: the page reads the last line only.
old, new = (date.today() - timedelta(days=config.RPERF_RETENTION_DAYS + 1)).isoformat(), date.today().isoformat()
con.executemany("INSERT INTO rperf (secteur, region, date) VALUES (?, 'USA', ?)", [("T", old), ("T", new), ("ALONE", old)]); con.commit(); con.close()
calc.main()
con = sqlite3.connect(os.environ["DB_PATH"]); check("past regional results leave after their delay, the last one of each pair never", con.execute("SELECT secteur, date FROM rperf WHERE secteur IN ('T', 'ALONE') ORDER BY 1").fetchall(), [("ALONE", old), ("T", new)]); con.close()

# 4. « 50d ago » is 50 days ago, worked out from the prices.
days = pd.bdate_range(end="2026-12-24", periods=200); wave = [100 + (i * 7) % 11 + i * .1 for i in range(200)]
df = pd.DataFrame({"open": wave, "high": [w + 1 for w in wave], "low": [w - 1 for w in wave], "close": wave, "volume": [1000 + (i * 37) % 500 for i in range(200)]}, index=days)
target = pd.Timestamp("2026-12-24") - pd.Timedelta(days=config.MFI_COMPARE_DAYS)
check("the past money flow is the one that was shown that day", calc.calc_mfi_before(df), calc.calc_mfi(df[df.index <= target]))
hole = df[(df.index <= target - pd.Timedelta(days=60)) | (df.index > target)]
check("no session near that day: no figure, never an older one", calc.calc_mfi_before(hole), None)
check("a history too short gives no figure", calc.calc_mfi_before(df.iloc[-20:]), None)
tmp.cleanup()
print("clean base:", "all passed" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)

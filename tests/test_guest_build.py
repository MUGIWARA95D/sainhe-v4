"""guest/build.py: the exchange rates put on the days of the Lab, the data of the guests' page, and the folder that never leaves with sainhe.com. No network."""
import re
import csv, io, json, os, sqlite3, sys, tempfile, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import ecb_rates
import guest.build as G
bad = 0
def ok(c, n, why=""):
    global bad; bad += not c; print("✓" if c else "✗", n, "" if c else f"→ {why}")
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp); t = io.StringIO(); w = csv.writer(t); w.writerow(["Date", "USD", "GBP", "BRL", ""])
    for r in (["2026-12-23", "1.10", "0.88", "6.05", ""], ["2026-12-22", "1.00", "0.80", "N/A", ""], ["2026-12-21", "1.25", "0.75", "N/A", ""]): w.writerow(r)
    with zipfile.ZipFile(tmp / "ecb.zip", "w") as z: z.writestr("eurofxref-hist.csv", t.getvalue())
    os.environ["SAINHE_ECB_FILE"] = str(tmp / "ecb.zip"); R = ecb_rates.read()
    ok(list(R) == ["2026-12-21", "2026-12-22", "2026-12-23"] and abs(R["2026-12-23"]["GBP"] - .8) < 1e-12 and R["2026-12-21"]["EUR"] == .8 and "BRL" not in R["2026-12-22"], "units for one dollar, oldest day first, N/A left out", R)
    own = {"2026-12-01": 2.0, "2026-12-03": 4.0}
    ok(G.series(own, ["2026-12-01", "2026-12-02", "2026-12-03"]) == [.5, .5, .25], "a closed day keeps the last rate; dollars for one unit")
    ok(G.series(own, ["2026-11-30", "2026-12-01"]) is None, "a later rate is never put on an earlier day: a period not covered is left out")
    long = [f"2026-12-{d:02}" for d in range(3, 32)]; ok(G.series(own, long) is None, "a rate is held five days, not for ever")
    lab = tmp / "lab.json"; lab.write_text(json.dumps({"main": {"dates": ["2026-12-21", "2026-12-22", "2026-12-23"], "fx_usd": {"EUR": []}}, "crises": {"old": {"dates": ["2008-01-02"]}}}))
    con = sqlite3.connect(":memory:"); con.executescript("CREATE TABLE ticker_info (ticker, secteur, region, devise, type, actif); CREATE TABLE prices (ticker, date, close, adj_close, volume);"
        "CREATE TABLE snapshot (ticker, close, chg_pct, ret_1m, ret_3m, ret_1y, above_dma200, rvol, mfi, obv_dir, sparkline_json);"
        "INSERT INTO ticker_info VALUES ('XLK','Tech & Semis','USA','USD','etf_sector',1),('CLOSED','Tech & Semis','USA','USD','etf_sector',1); INSERT INTO snapshot VALUES ('XLK',10,0.01,0.02,0.1,0.2,1,1.1,60,1,'[9,10]'),('CLOSED',1,0,0,0,0,0,0,0,0,'[]');")
    boxes = {"box_06_portfolio": {"tickers": [{"ticker": "NVDA", "nom": "NVIDIA"}]}, "box_02_indices": {"par_region": {"USA": [{"ticker": "^GSPC", "nom": "S&P 500"}, {"ticker": "^NDX", "nom": "Nasdaq 100"}]}}}
    mark = G.build(tmp / "out", con, boxes, lab); raw = (tmp / "out/guest/data.js").read_text(encoding="utf-8"); D = json.loads(raw[raw.index("{"):raw.rindex(";")])
    ok(D["picks"] == {"NVDA": "NVIDIA"} and D["indices"]["^GSPC"] == "S&P 500" and "^NDX" not in D["suggested"] and "^IXIC" in D["suggested"], "SAINHE's two lists; an index already on the page is not suggested", D)
    ok([f["ticker"] for f in D["funds"]] == ["XLK"] and D["funds"][0]["signal"] == "UPTREND" and D["funds"][0]["name"] == "Tech & Semis, USA", "the funds SAINHE follows today, with their trend; a fund taken out of config.py is not offered", D["funds"])
    fx = json.loads((tmp / "out/guest/fx/GBP.json").read_text()); ok(fx["main"] == [float(f"{1 / (.75 / 1.25):.7g}"), 1.25, 1.25] and fx["old"] is None and not (tmp / "out/guest/fx/EUR.json").exists(), "the pound on the days of the Lab, the old crisis left out, the euro already in the Lab", fx)
    ok(D["fx"]["GBP"]["date"] == "2026-12-23" and set(D["fx"]) == {"USD", "EUR", "GBP", "BRL"} and D["fx"]["GBP"]["n"] == "British pound", "each rate has its day and its name", D["fx"])
    ok(len(mark) == 12 and (tmp / "out/guest/layer.js").exists(), "the files are named by their content")
    os.environ["SAINHE_ECB_FILE"] = str(tmp / "none"); G.build(tmp / "out", con, boxes, lab); ok('"fx":{}' in (tmp / "out/guest/data.js").read_text(encoding="utf-8") and not (tmp / "out/guest/fx").exists(), "the ECB silent: the page is still built, no old rate is kept as today's")
    G.remove(tmp / "out"); ok(not (tmp / "out/guest").exists(), "removed before the live site is built in the same folder")
src = (ROOT / "render_html.py").read_text(encoding="utf-8"); ok("if ACCOUNTS else guest_lists.remove(OUTPUT_DIR)" in src, "without accounts, the folder is removed")
css = re.sub(r"\{[^{}]*\}", "{}", re.sub(r"@media[^{]*\{((?:[^{}]*\{[^{}]*\})*)\}", r"\1", (ROOT / "guest/layer.css").read_text(encoding="utf-8")))
out_of = [x.strip() for rule in css.split("{}") for x in rule.split(",") if x.strip() and not re.match(r"(\.sg-|#sg\b|#dd-cur\b)", x.strip())]
ok(not out_of, "the guests' style sheet dresses only its own parts, never a class of the site (30 Dec 2026: « .sg » blew up the arrows of Rotation)", out_of)
print("guest build:", "all good" if not bad else f"{bad} to fix"); sys.exit(1 if bad else 0)

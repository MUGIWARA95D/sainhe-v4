"""scripts/user_tickers.py on a local database and a false Yahoo: states, reasons, dates, nothing said that names a ticker. No network."""
import io, json, logging, sqlite3, subprocess, sys, tempfile
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import user_tickers as U
bad = 0
def ok(c, n, why=""):
    global bad; bad += not c; print("✓" if c else "✗", n, "" if c else f"→ {why}")
NOW = datetime(2026, 12, 23, 3, 0, tzinfo=timezone.utc)
def closes(n, last="2026-12-22", p=lambda i: 100 + i % 7):
    d, out = datetime.fromisoformat(last), []
    while len(out) < n:
        if d.weekday() < 5: out.append(d.strftime("%Y-%m-%d"))
        d -= timedelta(days=1)
    return [(x, p(i), p(i)) for i, x in enumerate(reversed(out))]
FALSE = {"GOOD": (None, closes(1300), "USD"), "YOUNG": (None, closes(120), "CHF"), "NOPE": ("unknown", [], None), "MUTE": ("silent", [], None), "KEPT": ("silent", [], None), "DEAD": (None, closes(900, "2026-03-02"), "EUR"),
         "EMPTY": (None, [], "USD"), "NAN": (None, [(d, float("nan"), float("nan")) for d, _, _ in closes(500)], "USD"), "BTC-USD": (None, closes(1300, p=lambda i: .000012 * (1 + i % 3)), "USD")}
def boom(t):
    if t == "CRASH": raise RuntimeError("failed on CRASH for https://x/CRASH")
    return FALSE[t]
with tempfile.TemporaryDirectory() as tmp:
    f = Path(tmp) / "a.db"; db = U.Local(f); db.c.executescript((ROOT / "edge/accounts.sql").read_text(encoding="utf-8"))
    db.q("INSERT INTO users VALUES ('u1', '', '')")
    for t in [*FALSE, "CRASH", "a b'; DROP TABLE users"]: db.q("INSERT INTO tickers (ticker, asked_at) VALUES (?, '2026-12-22')", t); db.q("INSERT INTO follows VALUES ('u1', ?, '')", t)
    db.q("UPDATE tickers SET state = 'ready', result = '{\"as_of\": \"2026-12-20\"}', updated_at = '2026-12-21' WHERE ticker = 'KEPT'")
    for t, o in (("OLD", "2026-11-20T00:00:00Z"), ("LEFT", "2026-12-20T00:00:00Z")): db.q("INSERT INTO tickers (ticker, asked_at, orphan_since) VALUES (?, '', ?)", t, o)
    said = []; count = U.run(db, boom, {"us_3m": 4.0}, NOW, said.append); R = {r["ticker"]: r for r in db.q("SELECT * FROM tickers")}; res = lambda t: json.loads(R[t]["result"])
    ok(R["GOOD"]["state"] == "ready" and res("GOOD")["as_of"] == "2026-12-22" and res("GOOD")["lab"]["sharpe"] is not None and R["GOOD"]["reason"] is None, "a ticker with a long history is ready, with its Lab figures")
    ok(res("YOUNG")["lab"] is None and "119 daily returns, 400 needed" in res("YOUNG")["lab_reason"] and "1 year" not in res("YOUNG")["returns"], "a young one: price and month, no year, no Lab, and the reason", res("YOUNG"))
    ok(R["NOPE"]["state"] == "na" and R["NOPE"]["reason"] == "unknown to Yahoo Finance" and R["NOPE"]["result"] is None, "an unknown ticker says so")
    ok(R["DEAD"]["state"] == "na" and "no price since 2026-03-02" in R["DEAD"]["reason"], "a ticker that stopped trading shows no old price as today's")
    ok(R["EMPTY"]["state"] == "na", "known, without history: no figure")
    ok(R["MUTE"]["state"] == "pending" and "tomorrow" in R["MUTE"]["reason"], "a source that does not answer is not « no such ticker »: asked again")
    ok(R["KEPT"]["state"] == "ready" and res("KEPT")["as_of"] == "2026-12-20", "the figures of yesterday stay, with their own date, when the source is silent")
    ok(R["NAN"]["state"] != "ready" and R["NAN"]["result"] is None, "a number that is not one is never written", R["NAN"])
    ok(R["a b'; DROP TABLE users"]["state"] == "na" and db.q("SELECT COUNT(*) n FROM users")[0]["n"] == 1, "a trapped line of the database is refused, not fetched")
    ok(count["error"] == 2 and R["CRASH"]["state"] == "pending", "one that crashes does not stop the others", count)
    ok("1.2e-05" in json.dumps(res("BTC-USD")["lines"]) or "3.6e-05" in json.dumps(res("BTC-USD")["lines"]) or "2.4e-05" in json.dumps(res("BTC-USD")["lines"]), "a tiny price is not written 0.00", res("BTC-USD")["lines"][0])
    ok("OLD" not in R and "LEFT" in R and R["LEFT"]["updated_at"] is None, "nobody follows it: gone after 30 days, not fetched before")
    names = [*FALSE, "CRASH", "OLD", "LEFT", "u1"]; ok(not [n for n in names if any(n in s for s in said)], "what is said names no ticker and no person", said)
    ok(said[-1].startswith("user tickers: 3 ready"), "the last line counts", said[-1])
    bad_words = [w for w in ("buy", "sell", "attractive", "cheap", "expensive", "good", "bad") if w in json.dumps([res(t)["lines"] for t in ("GOOD", "YOUNG")]).lower()]; ok(not bad_words, "facts only", bad_words)
    db.c.close()
    # the real program: closed without its secrets; silent about names even when the price reader complains
    p = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts/user_tickers.py")], capture_output=True, text=True, encoding="utf-8", env={k: v for k, v in __import__("os").environ.items() if k not in ("ACCOUNTS_D1", "CLOUDFLARE_D1_TOKEN")})
    ok(p.returncode == 0 and "not open" in p.stdout, "without its secrets it does nothing", p.stdout + p.stderr)
# the line of the site's own table (26 Dec 2026): same functions, returns in US dollars
import calc, ecb_rates, pandas as pd
def bars(n, p=lambda i: 100 + i * .1): return [(d, c - .5, c + 1, c - 1, c, c, 1000 + i % 9) for i, (d, c, _) in enumerate(closes(n, p=p))]
B = bars(400); FX = {d: {"CHF": 0.8 + i * .0005} for i, (d, *_) in enumerate(B)}; src3 = lambda cur: lambda t: (None, [(b[0], b[4], b[5]) for b in B], cur, {"name": "Good Company", "bars": B})
usd, chf, twd = (U.one("X", src3(c), {}, NOW.date(), FX)[2]["row"] for c in ("USD", "CHF", "TWD"))
df = pd.DataFrame([b[1:4] + (b[5], b[6]) for b in B], columns=["open", "high", "low", "close", "volume"], index=pd.to_datetime([b[0] for b in B]))
ok(usd["name"] == "Good Company" and usd["ret_3m"] == calc.calc_momentum(df)["3M"] and usd["mfi"] == calc.calc_mfi(df) and usd["rvol"] == calc.calc_rvol(df)[0] and usd["signal"] in ("UPTREND", "MIXED", "DOWNTREND"), "a line has the site's own figures, computed by the site's own functions", usd)
d0 = [d for d, *_ in B if d <= "2025-12-22"][-1]; p = {b[0]: b[5] for b in B}; want = (p[B[-1][0]] / FX[B[-1][0]]["CHF"]) / (p[d0] / FX[d0]["CHF"]) - 1
ok(abs(chf["ret_1y"] - want) < 1e-12 and chf["chg_pct"] == usd["chg_pct"], "in francs: the year is in US dollars, recomputed by hand; the day stays in francs, as on the site", (chf["ret_1y"], want))
ok(twd["ret_1y"] is None and twd["ret_3m"] is None and twd["signal"] == "N/A" and twd["close"] and twd["mfi"] is not None, "without a published rate: no return, no trend, never a return in the wrong currency", twd)
ok(U.one("X", lambda t: src3("USD")(t)[:3], {}, NOW.date())[2]["row"] is None, "a source without its daily bars: no line, the rest is written")
ok(ecb_rates.one({"2026-12-22": {"GBP": .75}}, "GBp") == {"2026-12-22": .75} and ecb_rates.one({"2026-12-22": {"GBP": .75}}, "SAR") == {}, "pence follow the pound; a currency the ECB does not publish is empty")
src = (ROOT / "scripts/user_tickers.py").read_text(encoding="utf-8"); ok("user_id" not in src and "FROM users" not in src and "identities" not in src, "the job never asks who follows what")
ok("logging.disable(logging.CRITICAL)" in src, "the price reader's own log, which names tickers, is off")
print("user tickers:", f"{bad} to fix" if bad else "all good"); sys.exit(bool(bad))

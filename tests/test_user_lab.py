"""The Lab figures of a user's ticker against an independent calculation (numpy, other order of operations), and against the
formulas the page itself runs (templates/partials/stock/_sa_calc.html). 40 random histories, no network."""
import re, sys
from datetime import date, timedelta
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT / "scripts")]
from user_tickers import measure
bad = 0; rng = np.random.default_rng(23122026); gap = 0.0
for k in range(40):
    n = int(rng.integers(420, 1600)); last = date(2026, 12, 22); days = [d for d in (last - timedelta(days=i) for i in range(2400)) if d.weekday() < 5][:n][::-1]
    adj = 50 * np.exp(np.cumsum(rng.normal(.0003, rng.uniform(.005, .04), n))); close = adj * rng.uniform(1, 1.3); rf = float(rng.uniform(0, 5))
    f = measure([(d.isoformat(), float(c), float(a)) for d, c, a in zip(days, close, adj)], "USD", {"us_3m": rf})
    w = adj[np.array([(last - d).days <= 1826 for d in days])]; r = np.diff(w) / w[:-1]; curve = np.concatenate([[1], np.cumprod(1 + r)])
    want = {"volatility": np.std(r) * np.sqrt(252), "worst_fall": float(np.min(curve / np.maximum.accumulate(curve)) - 1), "sharpe": (np.mean(r) * 252 - rf / 100) / (np.std(r) * np.sqrt(252))}
    for name, x in want.items(): gap = max(gap, abs(f["lab"][name] - x))
    back = max(i for i, d in enumerate(days) if d <= last - timedelta(days=365)); gap = max(gap, abs(f["returns"]["1 year"]["value"] - (adj[-1] / adj[back] - 1)), abs(f["returns"]["1 day"]["value"] - r[-1]))
def ok(c, n, why=""):
    global bad; bad += not c; print("✓" if c else "✗", n, "" if c else f"→ {why}")
ok(gap < 1e-9, f"40 random histories: same volatility, worst fall, Sharpe and returns (largest gap {gap:.1e})", gap)
page = (ROOT / "templates/partials/stock/_sa_calc.html").read_text(encoding="utf-8")
ok("Math.sqrt(avg(arr.map(v => (v - m) * (v - m))))" in page and "sharpe = (m * TRADING_DAYS - rf) / (sd * Math.sqrt(TRADING_DAYS))" in page, "the page still uses these same formulas")
rows = [((date(2026, 12, 22) - timedelta(days=i)).isoformat(), 10.0, 10.0) for i in range(900)][::-1]
f = measure(rows, "USD", {"us_3m": 4}); ok(f["lab"]["volatility"] == 0 and f["lab"]["sharpe"] is None and "never moved" in f["lab"]["sharpe_reason"], "a price that never moves: no Sharpe, and why", f["lab"])
f = measure(rows, "JPY", {"us_3m": 4}); ok(f["lab"]["sharpe"] is None and f["lab"]["sharpe_reason"], "yen: no short rate followed, no Sharpe borrowed from the dollar", f["lab"])
every = [(d, 10 + i % 3, 10 + i % 3) for i, (d, _, _) in enumerate(rows)]; week = [r for r in every if date.fromisoformat(r[0]).weekday() < 5]
ok(measure(every, "USD", {})["lab"]["sessions_a_year"] == 365 and measure(week, "USD", {})["lab"]["sessions_a_year"] == 252, "a market open every day counts 365 sessions a year, the others 252")
sun = [r for r in every if date.fromisoformat(r[0]).weekday() in (6, 0, 1, 2, 3)]; s = measure(sun, "SAR", {})["lab"]; v = np.array([r[2] for r in sun if r[0] >= s["from"]]); v = np.diff(v) / v[:-1]
ok(s["sessions_a_year"] == 252 and abs(s["volatility"] - np.std(v) * np.sqrt(252)) < 1e-9, "a market open Sunday to Thursday (Riyadh, Doha, Cairo) counts 252 sessions, not 365", s)
four = [r for r in every if date.fromisoformat(r[0]).weekday() < 4]; s = measure(four, "ILS", {})["lab"]; v = np.array([r[2] for r in four if r[0] >= s["from"]]); v = np.diff(v) / v[:-1]
ok(205 <= s["sessions_a_year"] <= 212 and abs(s["volatility"] - np.std(v) * np.sqrt(s["sessions_a_year"])) < 1e-9, "a source that leaves one day a week empty (Tel Aviv on Yahoo): the sessions really there are counted", s)
odd = sorted(sun + [r for r in every[-28:] if date.fromisoformat(r[0]).weekday() == 5][-2:]); ok(measure(odd, "SAR", {})["lab"]["sessions_a_year"] == 252, "two exceptional Saturdays do not make a market open every day")
from user_tickers import lines
told = " | ".join(f"{l['label']}: {l['text']}" for l in lines(measure(four, "ILS", {}))); ok("sessions a year in its history" in told and "sessions a year" not in " | ".join(l["text"] for l in lines(measure(week, "USD", {}))), "and the line says how many when it is not 252", told)
said = " | ".join(f"{l['label']}: {l['text']}" for l in lines(measure([(r[0], 10 + i % 3, 10 + i % 3) for i, r in enumerate(week)], "USD", {"us_3m": (4.02, "2026-12-22")})))
ok("Yahoo Finance" in said and "3-month US Treasury at 4.02% on 2026-12-22" in said and "computed by SAINHE" in said, "the lines name their source, and the rate the Sharpe is measured against, with its day", said)
gone = [r for r in rows if not "2025-11-20" < r[0] < "2026-02-01"]; ok("1 year" not in measure(gone, "USD", {})["returns"], "a start more than ten days off the date wanted gives no figure for that period")
print("user lab:", f"{bad} to fix" if bad else "all good"); sys.exit(bool(bad))

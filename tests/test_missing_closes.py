"""Closes that Yahoo gave late are asked for again, only for the tickers that miss one.   python tests/test_missing_closes.py
No network: Yahoo's answer is replaced. Asked by the owner on 23 Dec 2026 (18 Dec was missing for 19 funds, and Bitcoin,
Aramco and the dollar index waited from Friday to Monday night)."""
import os
import sqlite3
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_prices as fp

fails = n = 0


def check(name, got, want):
    global fails, n
    ok = got == want; fails += not ok; n += 1
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


def base(series):
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE prices (ticker TEXT, date TEXT, open REAL, high REAL, low REAL, close REAL, adj_close REAL, volume REAL, PRIMARY KEY(ticker, date))")
    for t, (days, last, missing) in series.items():
        d = date(2026, 9, 1)
        while d <= date.fromisoformat(last):
            if d.weekday() in days and d.isoformat() not in missing: con.execute("INSERT INTO prices VALUES (?,?,1,1,1,1,1,1)", (t, d.isoformat()))
            d += timedelta(days=1)
    return con


WEEK, ALL, SAUDI = range(5), range(7), (6, 0, 1, 2, 3)
at = lambda s: datetime.fromisoformat(s + ":00+00:00")
con = base({"FULL": (WEEK, "2026-12-21", ()), "HOLE": (WEEK, "2026-12-21", ("2026-12-18",)), "LATE": (WEEK, "2026-12-17", ()), "COIN": (ALL, "2026-12-18", ()),
            "ARAMCO": (SAUDI, "2026-12-17", ()), "FROZEN": (WEEK, "2026-11-20", ()), "NEW": (WEEK, "2026-09-03", ())})
T = ["FULL", "HOLE", "LATE", "COIN", "ARAMCO", "FROZEN", "NEW", "NEVER"]
m = fp.missing_closes(con, T, at("2026-12-22T08:23"))
check("nothing missing: not asked", "FULL" in m, False)
check("a hole in the middle is seen", m.get("HOLE"), ["2026-12-18"])
check("late closes are seen", m.get("LATE"), ["2026-12-18", "2026-12-21"])
check("an asset that trades every day misses its weekend too", m.get("COIN"), ["2026-12-19", "2026-12-20", "2026-12-21"])
check("a place open on Sunday, closed on Friday", m.get("ARAMCO"), ["2026-12-20", "2026-12-21"])
check("a price frozen for a month is left alone", "FROZEN" in m, False)
check("an unknown ticker is the full fetch's business", "NEW" in m or "NEVER" in m, False)
check("before 06:00 UTC, last night's closes still belong to the full fetch", fp.missing_closes(con, ["FULL"], at("2026-12-23T00:23")), {})
check("after 06:00 UTC they are late", fp.missing_closes(con, ["FULL"], at("2026-12-23T06:23")), {"FULL": ["2026-12-22"]})
check("today is never asked for", any("2026-12-22" in v for v in m.values()), False)

# ── one pass, with Yahoo replaced
asked = []
def yahoo(ticker, p1, p2):
    asked.append(ticker)
    if ticker == "LATE": return None, None, set()                    # refused: the others go on
    rows = [(ticker, d, 2, 2, 2, 2.0, 2.0, 5) for d in ("2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22")]
    return rows, "EUR", {r[1] for r in rows}
fp.fetch_one, fp.time.sleep = yahoo, lambda s: None
found = fp.catch_up(con, T, at("2026-12-22T08:23"))
row = lambda t, d: con.execute("SELECT close FROM prices WHERE ticker=? AND date=?", (t, d)).fetchone()
check("only the tickers that miss a close are asked", sorted(asked), ["ARAMCO", "COIN", "HOLE", "LATE"])
check("the hole is filled with Yahoo's close", row("HOLE", "2026-12-18"), (2.0,))
check("today's row, still moving, is not stored", row("HOLE", "2026-12-22"), None)
check("the count is of closes really found", found, 1 + 1 + 1)          # HOLE 18 · COIN 21 · ARAMCO 21
check("no stored close disappears", con.execute("SELECT COUNT(*) FROM prices WHERE ticker='FULL'").fetchone()[0] > 70, True)
check("an existing row keeps its volume and its close, only its adjusted price follows Yahoo",
      con.execute("SELECT close, adj_close, volume FROM prices WHERE ticker='HOLE' AND date='2026-12-17'").fetchone(), (1.0, 2.0, 1.0))
asked.clear(); names = [f"T{i}" for i in range(60)] + [f"F{i}" for i in range(70)]
many = base({**{f"T{i}": (WEEK, "2026-12-21", ("2026-12-18",)) for i in range(60)}, **{f"F{i}": (WEEK, "2026-12-21", ()) for i in range(70)}})
fp.catch_up(many, names, at("2026-12-22T08:23"))
check("never more than CATCH_UP_MAX tickers in one pass", len(asked), fp.CATCH_UP_MAX)
check("a day that most tickers miss (holiday, failed full fetch) is left alone",
      fp.missing_closes(base({f"T{i}": (WEEK, "2026-12-24", ()) for i in range(20)}), names, at("2026-12-26T08:23")), {})

# ── Yahoo has nothing yet: asked again later and later; not listed (closed that day): every other day
def nothing(listed):
    def f(t, p1, p2):
        asked.append(t); return [(t, "2026-12-17", 2, 2, 2, 2.0, 2.0, 5)], "EUR", {"2026-12-17"} | listed
    return f
def passes(listed, hours):
    c = base({"HOLE": (WEEK, "2026-12-25", ("2026-12-18",))}); asked.clear(); fp.fetch_one = nothing(listed)
    for h in range(0, hours, 2): fp.catch_up(c, ["HOLE"], at("2026-12-22T08:23") + timedelta(hours=h))
    return len(asked)
check("an empty bar: 5 asks in two days, not 24", passes({"2026-12-18"}, 48), 5)
check("a day the place was closed: once in two days", passes(set(), 48), 1)
asked.clear(); fp.fetch_one = lambda t, *_: (asked.append(t), (None, None, set()))[1]
fp.catch_up(base({**{f"T{i}": (WEEK, "2026-12-21", ("2026-12-18",)) for i in range(9)}, **{f"F{i}": (WEEK, "2026-12-21", ()) for i in range(12)}}), names, at("2026-12-22T08:23"))
check("Yahoo refuses twice in a row: the pass stops", len(asked), 2)

# ── the command itself, as the job runs it (an empty base: nothing to ask, no network)
root = Path(__file__).resolve().parent.parent
with tempfile.TemporaryDirectory() as d:
    env = os.environ | {"DB_PATH": str(Path(d) / "t.db"), "PYTHONPATH": str(root), "PYTHONUTF8": "1"}
    subprocess.run([sys.executable, "scripts/db_init.py"], cwd=root, env=env, check=True, capture_output=True)
    r = subprocess.run([sys.executable, "scripts/fetch_prices.py", "--missing"], cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    check("the command ends without error", (r.returncode, "Traceback" in r.stderr), (0, False))

# ── the job that runs it every two hours
yml = (Path(__file__).resolve().parent.parent / ".github/workflows/sainhe.yml").read_text(encoding="utf-8")
news = yml.split("\n  news:\n")[1].split("\n  fx:\n")[0]; step = news.split("fetch_prices.py --missing")
check("the news job, every two hours and at weekends, asks again before computing", len(step) == 2 and "calc.py" in step[1] and "calc.py" not in step[0], True)
block = news[news.rfind("- name:", 0, news.find("fetch_prices.py --missing")):].split("\n\n")[0] if len(step) == 2 else ""
check("it can neither stop the news nor hold the database for long", "continue-on-error: true" in block and "timeout-minutes: 8" in block, True)
print(f"missing closes: {n - fails}/{n}"); sys.exit(1 if fails else 0)

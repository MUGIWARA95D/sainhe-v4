"""The S&P 500 trailing P/E is read at Yahoo as trailing, or not at all (23 Dec 2026). No network.   python tests/test_fetch_fundamentals.py

A forward P/E (next year's expected earnings) was stored in its place when the trailing one was missing: another figure under the same name."""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import fetch_fundamentals as F

bad = 0


def check(name, got, want):
    global bad
    ok = got == want; bad += not ok
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


class Answer:
    def __init__(self, body, status=200): self.body, self.status_code, self.text = body, status, "crumb"
    def json(self): return self.body


class Yahoo:
    """v10 then v7, by ticker; a value None = the line is absent."""
    def __init__(self, v10, v7=None, status=200): self.v10, self.v7, self.status, self.asked = v10, v7 or {}, status, []
    def get(self, url, params=None, timeout=None):
        if "quoteSummary" in url:
            t = url.rsplit("/", 1)[1]; self.asked.append(t); v = self.v10.get(t, {})
            return Answer({"quoteSummary": {"result": [{"summaryDetail": {k: {"raw": x} for k, x in v.items()}, "defaultKeyStatistics": {}}]}}, self.status)
        if "/v7/" in url: v = self.v7.get(params["symbols"]); return Answer({"quoteResponse": {"result": [v] if v else []}})
        return Answer({})


def stored(yahoo):
    """What main() leaves in the base."""
    con = sqlite3.connect(":memory:"); con.execute("CREATE TABLE app_state (key TEXT PRIMARY KEY, value TEXT, ts TEXT)")
    class Base:                                             # main() closes its connection: the test still reads it
        execute, commit, close = con.execute, con.commit, lambda self: None
    F._get_session_with_crumb = lambda: (yahoo, "crumb"); F.db.connect = lambda: Base(); F.main()
    r = con.execute("SELECT value FROM app_state WHERE key='sp500_pe'").fetchone(); return float(r[0]) if r else None


check("the trailing P/E of SPY", stored(Yahoo({"SPY": {"trailingPE": 22.19, "forwardPE": 19.5}})), 22.19)
check("SPY without a trailing P/E: the next fund on the same index, never the forward one", stored(Yahoo({"SPY": {"forwardPE": 19.5}, "IVV": {"trailingPE": 22.2}})), 22.2)
check("no fund gives it: nothing stored", stored(Yahoo({t: {"forwardPE": 19.5} for t in ("SPY", "IVV", "VOO")})), None)
check("first address refused: the second one, trailing", stored(Yahoo({}, {"SPY": {"trailingPE": 22.3, "forwardPE": 19.5}}, 401)), 22.3)
check("second address with a forward P/E only: nothing stored", stored(Yahoo({}, {t: {"forwardPE": 19.5} for t in ("SPY", "IVV", "VOO")}, 401)), None)
check("a P/E of zero is not a P/E", stored(Yahoo({t: {"trailingPE": 0} for t in ("SPY", "IVV", "VOO")})), None)
print(f"fetch fundamentals: {'all good' if not bad else str(bad) + ' to fix'}"); sys.exit(1 if bad else 0)

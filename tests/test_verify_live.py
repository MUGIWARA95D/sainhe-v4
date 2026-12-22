"""The live check must tell a refused source from a wrong figure (22 Dec 2026).   python tests/test_verify_live.py

On 21 Dec 2026 FRED refused a burst of requests from GitHub: the check read its HTML refusal page as a CSV and
reported « not enough values to unpack » six times, without asking again. A refusal is now asked again after a
pause, and when it persists it is named as such. A silent source still counts as a failure (the workflow's rule)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.argv = ["verify_live.py"]
import verify_live as V

V.PAUSES = (0, 0, 0)
fails = runs = 0


def check(name, cond, why=""):
    global fails, runs
    fails += not cond; runs += 1
    print("✓" if cond else "✗", name, "" if cond else why)


class R:
    def __init__(self, code, text): self.status_code, self.text = code, text


class Fake:
    def __init__(self, answers): self.answers, self.calls = list(answers), 0
    def get(self, url, timeout=None):
        self.calls += 1
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


CSV = "observation_date,DGS10\n2026-12-17,4.12\n2026-12-18,.\n2026-12-19,4.15\n"
HTML = "<!DOCTYPE html><html><body>Forbidden</body></html>"

V.S = Fake([R(403, HTML), R(200, CSV)])
check("FRED refuses once, then answers: the values are read", V.fred_obs("DGS10") == [("2026-12-17", 4.12), ("2026-12-19", 4.15)], str(V.S.calls))
V.S = Fake([R(403, HTML)])
try:
    V.fred_obs("DGS10"); check("FRED keeps refusing: an error", False, "no error")
except Exception as e:
    check("FRED keeps refusing: the error says it was refused, after three tries", "refused" in str(e) and "403" in str(e) and V.S.calls == 3, f"{e} · {V.S.calls} calls")
V.S = Fake([R(200, HTML)])
try:
    V.fred_obs("DGS10"); check("FRED answers 200 with a web page: an error", False, "no error")
except Exception as e:
    check("FRED answers 200 with a web page: named as not its CSV", "not its CSV" in str(e), str(e))
V.S = Fake([R(404, "Not Found")])
try:
    V.fred_obs("NOPE"); check("404: an error", False)
except Exception as e:
    check("404 is not asked again (it will not change)", V.S.calls == 1 and "404" in str(e), f"{e} · {V.S.calls} calls")
class Slow(Fake):
    def get(self, url, timeout=None):
        self.calls += 1; raise TimeoutError("Operation timed out after 40000 milliseconds")
V.S = Slow([None]); V.PAUSE_BUDGET[0] = 120
try:
    V.ecb_obs("EXR.D.CHF.EUR.SP00.A"); check("timeout: an error", False)
except Exception as e:
    check("no answer: asked again within the budget (3 calls, 80 s counted), then named", V.S.calls == 3 and "no answer" in str(e) and V.PAUSE_BUDGET[0] == 40, f"{e} · {V.S.calls} calls · budget {V.PAUSE_BUDGET[0]}")
V.S = Slow([None]); V.PAUSE_BUDGET[0] = 30
try:
    V.ecb_obs("EXR.D.CHF.EUR.SP00.A")
except Exception as e:
    check("no answer, budget spent: not asked again", V.S.calls == 1, f"{V.S.calls} calls")
class Hang(Fake):
    def get(self, url, timeout=None):
        self.calls += 1
        if self.calls == 1: raise TimeoutError("Operation timed out")
        return R(200, "KEY,TIME_PERIOD,OBS_VALUE\nX,2026-12-18,1.0412\n")
V.S = Hang([None]); V.PAUSE_BUDGET[0] = 120
check("ECB first call hangs, the second answers: read", V.ecb_obs("EXR.D.USD.EUR.SP00.A") == [("2026-12-18", 1.0412)])
V.PAUSE_BUDGET[0] = 120
V.S = Fake([R(200, HTML)])
try:
    V.ecb_obs("EXR.D.USD.EUR.SP00.A"); check("ECB web page: an error", False)
except Exception as e:
    check("ECB answers 200 with a web page: named as not its CSV", "not its CSV" in str(e), str(e))
V.PAUSES, V.PAUSE_BUDGET[0] = (0, 10, 30), 10
V.S = Fake([R(403, HTML)]); import time as _t; t0 = _t.time(); _t_sleep = V.time.sleep; slept = []; V.time.sleep = slept.append
try:
    V.fred_obs("DGS10")
except Exception:
    pass
V.time.sleep = _t_sleep
check("pauses stop when the check's budget is spent", sum(slept) <= 10 and V.S.calls == 2, f"slept {slept}, {V.S.calls} calls")
V.PAUSES, V.PAUSE_BUDGET[0] = (0, 0, 0), 120
V.S = Fake([R(200, "KEY,TIME_PERIOD,OBS_VALUE\nX,2026-12-18,1.0412\n")])
check("ECB answers: the values are read", V.ecb_obs("EXR.D.USD.EUR.SP00.A") == [("2026-12-18", 1.0412)])
V.RESULTS.clear()
V.check("dash", "US 10Y", 4.15, lambda: (_ for _ in ()).throw(RuntimeError("FRED DGS10 refused (HTTP 403) three times")), "FRED DGS10", 0.01)
check("a refused source is still a failure, with its reason", V.RESULTS[-1][0] == "FAIL" and "refused" in V.RESULTS[-1][6], str(V.RESULTS[-1]))
print(f"verify_live: {runs - fails}/{runs}"); sys.exit(1 if fails else 0)

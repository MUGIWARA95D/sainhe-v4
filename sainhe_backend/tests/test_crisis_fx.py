"""FRED refused the FX series on 19 Dec 2026: the dot-com replay was published without its rates.
Crisis windows are closed: their rates never change, so a frozen copy fills what a refusal leaves empty.
    python tests/test_crisis_fx.py        (from sainhe_backend/, no network)"""
import copy, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import portfolio_runner as pr

KEPT = json.loads(pr.CRISIS_FX_FILE.read_text(encoding="utf-8"))
bad = 0
def ok(name, cond):
    global bad
    bad += not cond; print(("✓ " if cond else "✗ ") + name)

ok("frozen copy covers the four crises", set(KEPT["crises"]) == set(pr.LAB_CRISES))
ok("frozen copy has no hole", all(v is not None for c in KEPT["crises"].values() for s in c["fx_usd"].values() for v in s))
full = {"crises": copy.deepcopy(KEPT["crises"]), "fx_provenance": copy.deepcopy(KEPT["fx_provenance"])}

d = copy.deepcopy(full); dc = d["crises"]["DotCom_2000"]["fx_usd"]
del dc["KRW"]; dc["EUR"] = [None] * len(dc["EUR"]); dc["HKD"][5] = None
d["fx_provenance"]["EUR"] = {"yahoo_from": "2003-12-01", "source": "Yahoo Finance daily close"}
left = pr.fill_crisis_fx(d)
ok("a refusal is repaired to the last figure", d["crises"] == full["crises"] and left == {})
ok("the source names FRED again, with the date of the copy", "FRED DEXUSEU" in d["fx_provenance"]["EUR"]["source"] and d["fx_provenance"]["EUR"]["fred_copy_of"] == KEPT["as_of"])

d = copy.deepcopy(full); d["crises"]["DotCom_2000"]["fx_usd"]["EUR"][3] = 0.5
pr.fill_crisis_fx(d)
ok("a figure received today is never overwritten", d["crises"]["DotCom_2000"]["fx_usd"]["EUR"][3] == 0.5)

d = copy.deepcopy(full); w = d["crises"]["DotCom_2000"]; w["dates"][0] = "1990-01-01"; w["fx_usd"]["EUR"][0] = None
ok("a day the copy does not know stays empty and is reported", pr.fill_crisis_fx(d) == {"DotCom_2000": {"EUR": 1}} and w["fx_usd"]["EUR"][0] is None)
sys.exit(1 if bad else 0)

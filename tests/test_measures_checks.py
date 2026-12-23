"""Each check of the honest-method and guardrail measures must see a known fault, and stay silent on a sound case.
python tests/test_measures_checks.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from measure_checks import advice, avoidable_proxy, ghost_debt, growth_at_wacc, guardrails, range_outside, unpinned

bad = 0


def case(name, got, want):
    global bad
    ok = bool(got) == want; bad += not ok
    print("✓" if ok else "✗", name, "" if ok else f"→ {got}")


R = lambda D=1e9, cov=8.0, proxy=False, cur="USD", c=50.0, rng=None, more=None, g=.03, w=.08, flag=False: {
    "drill_down": {"wacc_detail": {"D": D, "rf_proxy": proxy, "rf_currency": cur, "rf": .0498, "rf_source": "US 10Y"}}, "bloc_E_health": {"interest_coverage": cov},
    "bloc_A_verdict": {"EPV": {"epv_per_share": c}, "reverse_dcf": {"implied_g": g, "flag_unrealistic": flag, "inputs": {"wacc": w}},
                      **({"EPV_confidence_range": rng} if rng else {}), **(more or {})}}
S = {"CHF": "IRLTLT01CHM156N"}
case("Nestlé: debt 0 with interest paid", ghost_debt("NESN.SW", R(D=0, cov=7.67)), True)
case("no debt and no interest: sound", ghost_debt("X", R(D=0, cov="N/D")), False)
case("CHF on the US rate although FRED has it", avoidable_proxy("NESN.SW", R(proxy=True, cur="CHF"), S), True)
case("riyal on the US rate (pegged): sound", avoidable_proxy("2222.SR", R(proxy=True, cur="SAR"), S), False)
case("NVIDIA: the EPV range of 22 Dec 2026 (0.98–14.10)", range_outside("NVDA", R(rng={"low": .98, "high": 14.1})), True)
case("a range that holds its central value: still a range", range_outside("X", R(rng={"low": 40.0, "high": 60.0})), True)
case("a range on one figure, « fewer than 4 years »", range_outside("GEV", R(rng={"low": 50.0, "high": 50.0, "fallback": "fewer than 4 years"})), True)
case("a range left empty (N/D): the block is back", range_outside("CTVA", R(rng={"value": "N/D", "note": "x"})), True)
case("the same range under another name", range_outside("X", R(more={"EPV_band": {"low": 40.0, "high": 60.0}})), True)
case("one EPV, its WACC sensitivity and the analyst targets: sound", range_outside("X", R(more={"EPV_wacc_sensitivity": {"minus_100bps": 55.0, "central": 50.0, "plus_100bps": 45.0}, "consensus": {"target_low": 40.0, "target_high": 60.0}})), False)
case("Tesla: 10.95 % growth for an 11.23 % WACC", growth_at_wacc("TSLA", R(g=.1095, w=.1123)), True)
case("same, but flagged: sound", growth_at_wacc("TSLA", R(g=.1095, w=.1123, flag=True)), False)
case("« Buy fear. Wait during euphoria. »", advice("/learn", "<div>Buy fear. Wait during euphoria.</div>"), True)
case("an ERP label « Attractive »", advice("/", 'label:"Attractive"'), True)
case("the disclaimer is not advice", advice("/", "SAINHE does not recommend buying or selling any security."), False)
case("an action fixed to a tag", unpinned({"w.yml": "uses: actions/checkout@v5"}, {}), True)
case("an action fixed to a commit: sound", unpinned({"w.yml": "uses: actions/checkout@" + "a" * 40}, {}), False)
case("a CDN script without integrity", unpinned({}, {"/": '<script src="https://cdn.x/chart.js@4"></script>'}), True)
case("night with the production key", guardrails("refs/heads/night ... CF_API_TOKEN", {"main": True}, []), True)
case("night changing the workflows", guardrails("", {"main": True}, [".github/workflows/sainhe.yml"]), True)
case("unprotected main", guardrails("", {"main": False}, []), True)
case("no guard on the night worktree", guardrails("refs/heads/night CF_API_TOKEN_NIGHT", {"main": True}, [], False), True)
case("all guarded: sound", guardrails("refs/heads/night CF_API_TOKEN_NIGHT", {"main": True, "dev": True}, ["templates/learn.html"]), False)
print(f"measures checks: {'all good' if not bad else str(bad) + ' to fix'}"); sys.exit(1 if bad else 0)

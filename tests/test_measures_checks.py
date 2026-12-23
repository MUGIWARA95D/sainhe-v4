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


R = lambda D=1e9, cov=8.0, proxy=False, cur="USD", c=50.0, lo=40.0, hi=60.0, g=.03, w=.08, flag=False: {
    "drill_down": {"wacc_detail": {"D": D, "rf_proxy": proxy, "rf_currency": cur, "rf": .0498, "rf_source": "US 10Y"}}, "bloc_E_health": {"interest_coverage": cov},
    "bloc_A_verdict": {"EPV": {"epv_per_share": c}, "EPV_confidence_range": {"low": lo, "high": hi}, "reverse_dcf": {"implied_g": g, "flag_unrealistic": flag, "inputs": {"wacc": w}}}}
S = {"CHF": "IRLTLT01CHM156N"}
case("Nestlé: debt 0 with interest paid", ghost_debt("NESN.SW", R(D=0, cov=7.67)), True)
case("no debt and no interest: sound", ghost_debt("X", R(D=0, cov="N/D")), False)
case("CHF on the US rate although FRED has it", avoidable_proxy("NESN.SW", R(proxy=True, cur="CHF"), S), True)
case("riyal on the US rate (pegged): sound", avoidable_proxy("2222.SR", R(proxy=True, cur="SAR"), S), False)
case("NVIDIA: central 40.26 for 0.98–14.10", range_outside("NVDA", R(c=40.26, lo=.98, hi=14.1)), True)
case("low above high", range_outside("600111.SS", R(c=23.9, lo=68.3, hi=-391.6)), True)
case("central inside: sound", range_outside("X", R()), False)
case("Tesla: 10.95 % growth for an 11.23 % WACC", growth_at_wacc("TSLA", R(g=.1095, w=.1123)), True)
case("same, but flagged: sound", growth_at_wacc("TSLA", R(g=.1095, w=.1123, flag=True)), False)
case("« Buy fear. Wait during euphoria. »", advice("/learn", "<div>Buy fear. Wait during euphoria.</div>"), True)
case("an ERP label « Attractive »", advice("/", 'label:"Attractive"'), True)
for words in ("Bearish pressure on equities", "Supportive for equities", "Falling over 1 month — tailwind for risk assets", "a headwind for global assets", "every bullish signal",
              "Is the macro environment favorable?", "friendly or hostile to risk assets", "You are swimming against the tide.", "Cross-check your candidate sectors", "a new opportunity",
              "may be a short-term entry point", "position in the strongest areas and avoid the weakest ones", "the clearest signal to reduce risk exposure", "Not a day to rush into new positions.",
              "the most actionable signals", "verify before acting", "MFI below 70 (room still to run)", "Remove it from your list.", "is the ERP attractive or stretched", "are stocks cheap vs bonds",
              "while being historically expensive", "US equities in the expensive range", "flag cheap or expensive stocks", "Credit risk structurally underpriced", "Long equity exposure appropriate",
              "Time in the market beats timing the market.", "dominated and should never be held", '"t":[["expensive",1.0],["attractive",2.0]]'):
    case(f"« {words} »", advice("/", f"<p>{words}</p>"), True)
BAD_PAGE = (Path(__file__).resolve().parent.parent / "tests_front/bad_page/index.html").read_text(encoding="utf-8")
case("the bad page: five pieces of advice seen", len(advice("/bad", BAD_PAGE)) == 5, True)
case("a level, a direction: facts", advice("/", "Above 2% · 1% to 2% · Below 1% · Dollar up on the day · above its 200-day average"), False)
case("a definition is not advice", advice("/learn", "Debt is cheaper after tax; equity is flexible but expensive. REITs are attractive yield vehicles. A finger-friendly target."), False)
case("a headline is the press speaking", advice("/", '{"titre": "Bulls say \\"buy now\\", a bullish call", "lien": "x"}'), False)
case("the same words next to a headline are seen", advice("/", '{"titre": "Calm day"}<p>a bullish call</p>'), True)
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

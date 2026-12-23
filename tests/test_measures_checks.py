"""Each check of the honest-method and guardrail measures must see a known fault, and stay silent on a sound case.
python tests/test_measures_checks.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from measure_checks import advice, avoidable_proxy, ghost_debt, growth_at_wacc, guardrails, loaded, range_outside, unpinned, whole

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
case("same, with the notice of 23 Dec 2026: sound", growth_at_wacc("TSLA", {**R(g=.1095, w=.1123), "bloc_B_flags": [{"id": "growth_near_wacc"}]}), False)
case("same, with other notices only: still counted", growth_at_wacc("TSLA", {**R(g=.1095, w=.1123), "bloc_B_flags": [{"id": "sbc_15pct_fcf"}]}), True)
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
case("« deserves attention », « worth investigating », « treat as… »", all(advice("/", f"<p>{x}</p>") for x in ("Either way, it deserves attention.", "a signal worth investigating further", "crossovers that require attention", "treat it as noise")), True)
case("a level, a direction: facts", advice("/", "Above 2% · 1% to 2% · Below 1% · Dollar up on the day · above its 200-day average"), False)
case("a definition is not advice", advice("/learn", "Debt is cheaper after tax; equity is flexible but expensive. REITs are attractive yield vehicles. A finger-friendly target."), False)
case("a headline is the press speaking", advice("/", '{"titre": "Bulls say \\"buy now\\", a bullish call", "lien": "x"}'), False)
case("the same words next to a headline are seen", advice("/", '{"titre": "Calm day"}<p>a bullish call</p>'), True)
case("the disclaimer is not advice", advice("/", "SAINHE does not recommend buying or selling any security."), False)
FILES = {"/js/index.0123456789ab.js": 'x.textContent = "a bullish call"'}
case("advice written by a script in a file is seen", advice("/", whole('<p>ok</p><script src="/js/index.0123456789ab.js"></script>', FILES.__getitem__)), True)
case("the page itself is still read, libraries are not", whole('<p>ok</p><script src="/d3.v7.min.js"></script>', FILES.__getitem__) == '<p>ok</p><script src="/d3.v7.min.js"></script>', True)
case("an action fixed to a tag", unpinned({"w.yml": "uses: actions/checkout@v5"}, {}), True)
case("an action fixed to a commit: sound", unpinned({"w.yml": "uses: actions/checkout@" + "a" * 40}, {}), False)
case("a CDN script without integrity", unpinned({}, {"/": '<script src="https://cdn.x/chart.js@4"></script>'}), True)
case("night with the production key", guardrails("refs/heads/night ... CF_API_TOKEN", {"main": True}, []), True)
case("night changing the workflows", guardrails("", {"main": True}, [".github/workflows/sainhe.yml"]), True)
case("unprotected main", guardrails("", {"main": False}, []), True)
case("no guard on the night worktree", guardrails("refs/heads/night CF_API_TOKEN_NIGHT", {"main": True}, [], False), True)
case("all guarded: sound", guardrails("refs/heads/night CF_API_TOKEN_NIGHT", {"main": True, "dev": True}, ["templates/learn.html"]), False)
for how, text, want in (("named in a docstring", '"""fetch_x.py stores the P/E."""', False), ("named in a comment", "import db   # like fetch_x.py", False), ("read as text only", 't = Path("scripts/fetch_x.py").read_text()', False),
                        ("imported", "import fetch_x as F", True), ("imported from scripts", "from scripts.fetch_x import main", True), ("run", 'subprocess.run([sys.executable, "scripts/fetch_x.py"])', True),
                        ("run by its path kept in a name", 'P = ROOT / "scripts/fetch_x.py"\nrunpy.run_path(str(P))', True), ("loaded by importlib", 'importlib.import_module("scripts.fetch_x")', True),
                        ("run through a helper of the test", 'def go(s):\n    return subprocess.run([sys.executable, s])\ngo("scripts/fetch_x.py")', True),
                        ("run in a loop over a list", 'for f in ["scripts/fetch_x.py"]:\n    subprocess.run([sys.executable, f])', True), ("only compiled", 'subprocess.run([sys.executable, "-m", "py_compile", "scripts/fetch_x.py"])', False),
                        ("whose history is read", 'subprocess.run(["git", "log", "scripts/fetch_x.py"])', False), ("given to a helper merely named run", 'def run(x):\n    return len(x)\nrun("scripts/fetch_x.py")', False),
                        ("only opened, from a list", 'for f in ["scripts/fetch_x.py"]:\n    open(f)', False), ("in the label of a check", 'check("scripts/fetch_x.py writes a date", 1, 1)', False),
                        ("as a key", 'd = {"fetch_x": 1}', False), ("read on the next line", 'p = ROOT / "scripts/fetch_x.py"\nt = p.read_text()', False)):
    case(f"a script {how}", loaded("fetch_x", {"tests/test_a.py": text}), want)
case("a script run by a browser test", loaded("fetch_x", {"tests_front/a.mjs": "spawn('py', ['scripts/fetch_x.py'])"}), True)
case("a script in the label of a browser test", loaded("fetch_x", {"tests_front/a.mjs": "ok(true, 'scripts/fetch_x.py is dated')"}), False)
case("a script named in a comment of a browser test", loaded("fetch_x", {"tests_front/a.mjs": "// see 'scripts/fetch_x.py'"}), False)
print(f"measures checks: {'all good' if not bad else str(bad) + ' to fix'}"); sys.exit(1 if bad else 0)

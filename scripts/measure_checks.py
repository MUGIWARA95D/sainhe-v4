"""Pure checks behind the « honest method » and « guardrails » measures (added 21 Dec 2026 after an independent audit):
no network here, so tests/test_measures_checks.py can feed them known faults."""
import ast
import re

num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)


def whole(html, read):
    """A page and the script files it calls (/js/…, front_files.py), as one text: words, links and keys written by a script count as before."""
    return html + "".join("\n" + read(u) for u in re.findall(r'<script\b[^>]*\bsrc="(/js/[^"]+)"', html))


def ghost_debt(t, r):
    """No debt in the cost of capital, yet interest is paid: the debt is missing (Nestlé, Ferrari on 21 Dec 2026)."""
    w = r.get("drill_down", {}).get("wacc_detail", {}); cov = r.get("bloc_E_health", {}).get("interest_coverage")
    return [f"{t}: debt 0 in the WACC, interest coverage {cov:.1f}"] if w.get("D") == 0 and num(cov) and 0 < cov < 1000 else []


def avoidable_proxy(t, r, series):
    """A stand-in rate used for a currency whose own rate has a known public source."""
    w = r.get("drill_down", {}).get("wacc_detail", {})
    return [f"{t}: {w.get('rf_currency')} uses {w.get('rf'):.4f} ({str(w.get('rf_source'))[:60]}), its own series {series[w.get('rf_currency')]} exists"] if w.get("rf_proxy") is True and w.get("rf_currency") in series else []


def range_outside(t, r):
    """A value published as a low and a high (owner, 23 Dec 2026: one figure or none, never a range), under any name, filled or empty.
    The WACC sensitivity and the analysts' own targets carry other keys: they are not ranges of ours."""
    def look(o, path):
        if isinstance(o, list): return [x for v in o for x in look(v, path)]
        if not isinstance(o, dict): return []
        here = [f"{t}: {'.'.join(path)} {o['low']}–{o['high']}"] if "low" in o and "high" in o else []
        return here + [x for k, v in o.items() for x in ([f"{t}: {k} is back"] if re.search(r"confidence_?range", k, re.I) else look(v, path + [k]))]
    return look(r, [])


def growth_at_wacc(t, r):
    """Perpetual growth implied by the price within one point of the cost of capital, and not flagged."""
    d = r.get("bloc_A_verdict", {}).get("reverse_dcf", {}); g, w = d.get("implied_g"), (d.get("inputs") or {}).get("wacc")
    return [f"{t}: implied growth {g:.2%} for a WACC of {w:.2%}"] if num(g) and num(w) and w - g < 0.01 and not d.get("flag_unrealistic") and not any(f.get("id") == "growth_near_wacc" for f in r.get("bloc_B_flags") or []) else []


ADVICE = re.compile(r"\b(?:buy|sell) (?:fear|greed|low|high|the dip|now)\b|\bthese are your candidates\b|\b(?:strong )?(?:buy|sell) signal\b|\bthat'?s when value appears\b"
                    r"|\b(?:undervalued|overvalued|bargain|cheap stock|time to (?:buy|sell)|you should (?:buy|sell|own|avoid))\b|[\"'>](?:Attractive|Expensive)[\"'<]"
                    # words close to advice (owner, 23 Dec 2026: facts only, a level or a direction)
                    r"|\b(?:bullish|bearish|headwinds?|tailwinds?|supportive|hostile|(?:un)?favou?rable|actionable|structurally (?:under|over)priced|(?:under|over)priced credit risk|high-conviction|swimming against)\b|(?<!-)\bfriendly\b"
                    r"|\b(?:your candidates?|candidate sectors?|new opportunity|(?:buying|entry|investment) opportunit\w+|(?:short-term|good|better|perfect|attractive) entry|before acting"
                    r"|reduce (?:your )?risk exposure|strongest areas|rush into|room (?:still )?to run|remove it from your list|act accordingly|wait during|beats timing the market"
                    r"|should never be held|equity exposure appropriate|deserves? (?:special |your |close )?(?:attention|scrutiny)|requires? attention|worth (?:investigating|watching)|treat (?:it |them )?as)\b"
                    r"|\b(?:stocks?|shares|equities|ERP) (?:is |are |were )?(?:attractive|cheap|expensive)\b|\b(?:attractive|cheap|expensive) (?:stocks?|shares|equities|ERP|range|or (?:attractive|cheap|expensive|stretched))\b"
                    r"|\bhistorically (?:cheap|expensive|attractive)\b|\bcheaper or more expensive\b", re.I)
HEADLINE = re.compile(r'"(?:titre|resume)":\s*"(?:[^"\\]|\\.)*"')       # titles and summaries of the news: the words of the press, not of SAINHE
SAFE = re.compile(r"(?:not|never|nor|no|neither) (?:[\w-]+ ){0,5}(?:recommend|advice|advise|signal)|does not recommend buying or selling", re.I)


def advice(page, text):
    """Words that tell the reader what to buy or sell. A sentence that says the site does NOT advise is left out."""
    out, text = [], HEADLINE.sub('""', text)
    for m in ADVICE.finditer(text):
        s = text[max(0, m.start() - 120):m.end() + 40]
        if not SAFE.search(s): out.append(f"{page}: « {m.group(0).strip(chr(34) + chr(39) + '<>')} »")
    return sorted(set(out))


def unpinned(workflows, pages):
    """Outside code that can change under us: GitHub actions not fixed to a commit, scripts without an integrity check."""
    out = [f"{f}: {u}" for f, t in workflows.items() for u in re.findall(r"uses:\s*([\w./-]+@[\w.-]+)", t) if not re.search(r"@[0-9a-f]{40}$", u)]
    out += [f"{p}: {s}" for p, h in pages.items() for s, tag in ((re.search(r'src="([^"]+)"', x).group(1), x) for x in re.findall(r"<script\b[^>]*\bsrc=\"https?://[^\"]+\"[^>]*>", h)) if "integrity=" not in tag]
    return sorted(set(out))


def guardrails(workflow, protected, night_changes, hook_ok=True):
    """What stops the night loop from reaching production: separate deploy key, protected branches, guard files left alone."""
    out = []
    if "refs/heads/night" in workflow and "CF_API_TOKEN_NIGHT" not in workflow: out.append("the night build holds the key that also publishes sainhe.com")
    if not hook_ok: out.append("no pre-push guard in the night worktree (pushes elsewhere, or guard files, would go through)")
    out += [f"branch {b} not protected" for b, ok in protected.items() if not ok]
    out += [f"night changes {f}, a guard file" for f in night_changes if re.match(r"\.github/|scripts/gdrive_sync\.py$|edge/", f)]
    return out


def silent_sources(news):
    """Published sources whose feed gave no headline in the last fetch. Not the ones outranked among the five shown per region.
    None when news.json carries no record of the fetch: not measured."""
    fetch = {r["source"]: r for r in news["data"].get("fetch") or []}
    if not fetch: return None
    named = [x.strip() for x in news["source"].replace("RSS:", "").split(",")]
    return [f"{n}: {fetch[n]['reason'] if n in fetch else 'not read by the last fetch'}" for n in named if not fetch.get(n, {}).get("given")]


RUNS = re.compile(r"(subprocess\.(run|Popen|call|check_call|check_output)|runpy\.run_(path|module)|importlib\.(import_module|util\.spec_from_file_location|machinery\.SourceFileLoader)|os\.system|"
                  r"Popen|check_call|check_output|run_path|run_module|import_module|__import__|spec_from_file_location|SourceFileLoader)$")


def loaded(name, tests):
    """Does a test load or run scripts/<name>.py? tests: {path: text}. Counted: an import, or the script handed to something that runs
    it (subprocess, runpy, importlib, a helper of the test that does so), directly or through a name. Its name anywhere else is not a test."""
    path = re.compile(rf"(^|[/\\\s]){re.escape(name)}\.py\b|^(scripts\.)?{re.escape(name)}$")
    words = lambda c: {x.value for x in ast.walk(c) if isinstance(x, ast.Constant) and isinstance(x.value, str)}
    runs = lambda c, own: isinstance(c, ast.Call) and (RUNS.match(ast.unparse(c.func)) or getattr(c.func, "id", None) in own) and not words(c) & {"git", "py_compile"}
    says = lambda n: any(isinstance(x, ast.Constant) and isinstance(x.value, str) and path.search(x.value) for x in ast.walk(n))
    for f, text in tests.items():
        if not f.endswith(".py"):
            code = re.sub(r"/\*.*?\*/|(?<!:)//[^\n]*", "", text, flags=re.S)
            if any(path.search(s) for l in code.splitlines() if re.search(r"(?<![.\w])(spawn|exec|fork)\w*\(", l) for s in re.findall(r"['\"`]([^'\"`]*)['\"`]", l)): return True
            continue
        try: tree = ast.parse(text)
        except SyntaxError: continue
        nodes = list(ast.walk(tree))
        for n in nodes:
            if isinstance(n, ast.Import) and any(a.name.split(".")[-1] == name for a in n.names): return True
            if isinstance(n, ast.ImportFrom) and ((n.module or "").split(".")[-1] == name or n.module == "scripts" and any(a.name == name for a in n.names)): return True
        own = set()
        for _ in range(2): own |= {d.name for d in nodes if isinstance(d, ast.FunctionDef) and any(runs(c, own) for c in ast.walk(d))}          # a helper, and a helper of a helper
        given = [(g, a.value) for a in nodes if isinstance(a, ast.Assign) for g in a.targets] + [(a.target, a.value) for a in nodes if isinstance(a, ast.AnnAssign) and a.value] + [(a.target, a.iter) for a in nodes if isinstance(a, (ast.For, ast.comprehension))]
        names = {x.id for g, v in given if says(v) for x in ast.walk(g) if isinstance(x, ast.Name)}
        for c in nodes:
            if runs(c, own) and any(says(a) or any(isinstance(x, ast.Name) and x.id in names for x in ast.walk(a)) for a in [*c.args, *(k.value for k in c.keywords)]): return True
    return False

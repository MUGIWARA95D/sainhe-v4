"""Two sets of forty measures: each one a number, a limit, and where it hurts. A change without a measure is not progress.
A, here: is it right, does it work? B, measure_site_b.py: does it serve, hold, get found, stay simple?

  python scripts/measure_site.py [--set A|B] [--data https://sainhe.com] [--pages https://night.sainhe.workers.dev] [--out m.json]
  python scripts/measure_site.py --only contrast_dark --max 200      proof of a repair: exit 0 if the measure is at 200 or less

Figures are read on the live site (night is only rebuilt when something is pushed), pages on night (repairs land there).
Gravity: 5 a figure is wrong · 4 something cannot be used or is unsafe · 3 hard to read · 2 comfort, or a hole that is announced.
Rank: gravity first, then how far over the limit. Read-only, no key."""
import argparse, json, math, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urldefrag, urljoin

from curl_cffi import requests as cr

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--data", default="https://sainhe.com"); ap.add_argument("--pages", default="https://night.sainhe.workers.dev")
ap.add_argument("--set", choices=("A", "B"), default="A"); ap.add_argument("--out"); ap.add_argument("--only"); ap.add_argument("--max", type=float)
A = ap.parse_args()

#  id                  group     gravity limit  what is counted
M = {
 "wrong_values":      ("audit",    5, 0, "Published figures that differ from their source (all of them, not a sample)"),
 "late_values":       ("audit",    5, 0, "Figures more than 4 days behind their source"),
 "planted_missed":    ("plant",    5, 0, "Errors slipped in on purpose that the audit does not catch"),
 "unverifiable":      ("audit",    2, 0, "Figures no free source lets us check"),
 "empty_values":      ("facts",    2, 0, "Figures shown as N/D"),
 "empty_no_reason":   ("facts",    3, 0, "N/D without a written reason"),
 "late_prices":       ("facts",    5, 0, "Closing prices older than 4 days (Gazprom, frozen on purpose, left out)"),
 "late_series":       ("facts",    4, 0, "Economic series older than their rhythm allows"),
 "late_files":        ("facts",    4, 0, "Data files not refreshed in time"),
 "wrong_fx":          ("facts",    5, 0, "Exchange rates of the valuations more than 0.5 % from the ECB's of that day"),
 "price_jumps":       ("facts",    5, 0, "Moves of more than 25 % in one day (split or dividend misread?)"),
 "wild_valuations":   ("facts",    4, 0, "WACC, growth or gap to the price outside plausible bounds"),
 "two_answers":       ("facts",    5, 0, "The same figure published differently in two places"),
 "old_accounts":      ("facts",    3, 0, "Companies whose annual accounts are more than 16 months old"),
 "old_news":          ("facts",    3, 12, "Hours since the newest headline"),
 "double_news":       ("facts",    2, 0, "Headlines shown twice in the same region"),
 "lab_gaps":          ("lab",      5, 0, "Lab results that differ from an independent calculation"),
 "calc_failures":     ("calc",     5, 0, "Failed tests of the calculator in the page"),
 "engine_failures":   ("engine",   5, 0, "Failed test files of the data engine"),
 "lost_content":      ("contract", 5, 0, "Texts, links or buttons that disappeared (3,122 watched)"),
 "contrast_light":    ("pages",    4, 0, "Texts too pale to read, light mode"),
 "contrast_dark":     ("pages",    4, 0, "Texts too pale to read, dark mode"),
 "tiny_text":         ("pages",    3, 0, "Texts under 11 px on a phone"),
 "small_targets":     ("pages",    3, 0, "Buttons under 24 px on a phone"),
 "overflow":          ("pages",    4, 0, "Pages wider than the screen"),
 "cut_text":          ("pages",    3, 0, "Texts cut without a way to read the rest"),
 "no_name":           ("pages",    3, 0, "Buttons, links or images a screen reader cannot name"),
 "no_label":          ("pages",    3, 0, "Form fields without a label"),
 "headings":          ("pages",    2, 0, "Titles that skip a level"),
 "double_ids":        ("pages",    2, 0, "Identifiers used twice in a page"),
 "weight_kb":         ("pages",    3, 600, "Heaviest page, KB received"),
 "lcp_ms":            ("pages",    3, 2500, "Slowest main content, milliseconds"),
 "blocking_ms":       ("pages",    3, 200, "Longest time the page does not answer, milliseconds"),
 "ghost_debt":        ("method",   5, 0, "Companies with no debt in the cost of capital although they pay interest"),
 "avoidable_proxy":   ("method",   5, 0, "Stand-in rates used although the currency's own rate is published"),
 "range_outside":     ("method",   4, 0, "Values published as a low and a high instead of one figure or none"),
 "growth_at_wacc":    ("method",   3, 0, "Implied growth within one point of the cost of capital, not flagged"),
 "advice_tone":       ("method",   4, 0, "Words telling the reader what to buy or sell"),
 "dead_links":        ("http",     4, 0, "Links that lead nowhere"),
 "missing_headers":   ("http",     4, 0, "Protections missing from the answers (6 expected)"),
}
assert len(M) == 40
# Measured every time but left out of the eighty and their marks: they never found anything (replaced on 21 Dec 2026).
# One that goes beyond its limit still becomes a task at once.
SILENT = {
 "bad_words":         ("pages",    5, 0, "« undefined », « NaN », « null » on screen"),
 "empty_charts":      ("pages",    4, 0, "Charts drawn empty"),
 "js_errors":         ("pages",    4, 0, "Script errors"),
 "bad_requests":      ("pages",    4, 0, "Files the page asks for and does not get"),
 "cls":               ("pages",    3, 0.1, "Largest layout shift"),
}
res = {}


def put(k, where):
    where = list(where); res[k] = {"value": len(where), "where": [str(w)[:200] for w in where[:12]]}


def get(url):
    r = cr.get(url, impersonate="chrome", timeout=40); r.raise_for_status(); return r


def page(p):
    from measure_checks import whole
    return whole(get(A.pages + p).text, lambda u: get(A.pages + u).text)


def J(p):
    return get(f"{A.data}{p}?v={int(time.time())}").json()


def cmd(*c, cwd=ROOT, env=None):
    r = subprocess.run(c, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=400,
                       env={**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": ".", "SAINHE_RF_LIVE": "0", **(env or {})})
    return r.returncode, r.stdout + r.stderr


NODE = shutil.which("node") or "node"


def audit():
    f = Path(tempfile.mkdtemp()) / "a.json"
    _, o = cmd(sys.executable, "scripts/audit_values.py", "--site", A.data, "--n", "99999", "--out", str(f))
    if not f.exists(): raise RuntimeError(o[-300:])
    rows = json.loads(f.read_text(encoding="utf-8")); say = lambda v: [f"{r['id']} = {r['value']}: {r['check']}" for r in rows if r["verdict"] == v]
    put("wrong_values", say("DIFF")); put("late_values", say("STALE")); put("unverifiable", say("NOSRC"))


def plant():
    _, o = cmd(sys.executable, "scripts/audit_values.py", "--site", A.data, "--n", "99999", "--plant", "100")
    m = re.search(r"self-test: (\d+)/(\d+)", o)
    if not m: raise RuntimeError(o[-300:])
    res["planted_missed"] = {"value": int(m[2]) - int(m[1]), "where": [l[:200] for l in o.strip().splitlines() if l.startswith(("self-test", "set aside"))]}


def facts():
    mk, se, wa, co, vm, ne, ix = (J(p) for p in ("/data/facts/market.json", "/data/facts/sectors.json", "/data/facts/watchlist.json", "/data/facts/companies.json",
                                                 "/data/stock/valuation_map.json", "/data/news.json", "/data/index.json"))
    now = datetime.now(timezone.utc); today = date.today(); old = lambda d: (today - date.fromisoformat(d[:10])).days
    full = lambda d: d if len(d) >= 10 else d + "-28"[: 10 - len(d)]
    F = [f for g in ("indicators", "rates", "fx", "indices") for f in mk[g]]
    none = [f for f in F if f["value"] is None]
    put("empty_values", [f"{f['id']}: {f.get('source')}" for f in none] + [f"{r['ticker']} {k}" for r in vm["rows"] for k in ("implied_growth", "sgr", "epv_vs_price_pct", "wacc") if r.get(k) in (None, "N/D")])
    put("empty_no_reason", [f"{f['id']}: {f.get('source')}" for f in none if len(str(f.get("note") or "").split()) < 5])   # a sentence of its own, not a word found in the name of the source
    put("late_prices", [f"{r['ticker']} {r['close']['as_of'] or 'no close yet'}" for r in wa["rows"] if r["ticker"] != "GAZP" and (not r["close"]["as_of"] or old(r["close"]["as_of"]) > 4)])
    def rhythm(f):
        s = f.get("source", "").lower()
        return 100 if re.search(r"monthly|m2|m3|change on a year", s) else 16 if "week" in s or "WALCL" in f.get("source", "") else 6
    put("late_series", [f"{f['id']} {f['observation_date']}" for f in F if f.get("observation_date") and f["value"] is not None and old(full(f["observation_date"])) > rhythm(f)])
    LIMIT = {"news": 12, "stock/valuation_map": 24 * 5}
    def age(d):
        s = d.replace(" UTC", "").replace("Z", "").replace("T", " "); t = datetime.fromisoformat(s if len(s) > 10 else s + " 12:00").replace(tzinfo=timezone.utc); return (now - t).total_seconds() / 3600
    put("late_files", [f"{d['dataset']} {d['as_of']}" for d in ix["datasets"] if age(d["as_of"]) > LIMIT.get(d["dataset"], 30)])
    bad = []
    for c, r in vm["fx"].items():
        if r.get("date") and "ECB" in r["source"]:
            e = 1 / get(f"https://api.frankfurter.dev/v1/{r['date']}?from=USD&to={c}").json()["rates"][c]
            if abs(r["usd_per_unit"] / e - 1) > 0.005: bad.append(f"{c} {r['usd_per_unit']:.5f}, ECB {e:.5f}")
    put("wrong_fx", bad)
    put("price_jumps", [f"{r['ticker']} {r['returns']['chg_pct']:+.1%}" for r in wa["rows"] if abs((r.get("returns") or {}).get("chg_pct") or 0) > .25 and r["ticker"] != "GAZP"]
        + [f"{s['sector']} {z} {d['returns']['chg_pct']:+.1%}" for s in se["sectors"] for z, d in s["regions"].items() if d and abs((d.get("returns") or {}).get("chg_pct") or 0) > .25])
    B = {"wacc": (.025, .20), "implied_growth": (-.15, .30), "sgr": (-.5, .6), "epv_vs_price_pct": (-1, 3)}
    put("wild_valuations", [f"{r['ticker']} {k} = {r[k]:.3f}" for r in vm["rows"] for k, (a, b) in B.items() if isinstance(r.get(k), (int, float)) and not a <= r[k] <= b and not (k == "sgr" and r.get("sgr_status") == "n/m")])   # n/m: the site prints the reason, not the number
    cc = {c["ticker"]: c for c in co["companies"]}; pc = lambda s: float(s.replace("−", "-").replace("%", "").replace(",", "")) / 100
    two = [f"{r['ticker']} {k}: {r[k]:.4%} in the map, {cc[r['ticker']][n]} in the facts" for r in vm["rows"] if r["ticker"] in cc for k, n in (("implied_growth", "implied_growth"), ("wacc", "wacc"), ("epv_vs_price_pct", "epv_vs_price"))
           if isinstance(r.get(k), (int, float)) and re.search(r"\d", cc[r["ticker"]][n]) and abs(pc(cc[r["ticker"]][n]) - r[k]) > .000051]
    w = {r["ticker"]: r["close"] for r in wa["rows"]}
    for r in vm["rows"]:
        c = w.get(r["ticker"]); fact = cc.get(r["ticker"], {})
        if c and c["value"] and fact.get("price_listing") == r["ticker"] and fact.get("price", "").endswith(str(c.get("unit") or c.get("currency") or "?").upper()) and c["as_of"] <= vm["as_of"]:
            p = float(re.sub(r"[^\d.]", "", fact["price"].rsplit(" ", 1)[0]))
            if abs(p / c["value"] - 1) > .005: two.append(f"{r['ticker']} price {p} on Stock Analysis, {c['value']} on the Dashboard ({c['as_of']})")
    put("two_answers", two)
    put("old_accounts", [f"{r['ticker']} {r['fiscal_year_end']}" for r in vm["rows"] if old(r["fiscal_year_end"]) > 487])
    news = [(z, n) for z, l in ne["data"]["par_region"].items() for n in l]; ages = [age(n["ts_pub"]) for _, n in news if n.get("ts_pub")]
    res["old_news"] = {"value": round(min(ages), 1) if ages else 999, "where": []}
    seen, twice = set(), []
    for z, n in news:
        k = (z, re.sub(r"\W+", " ", n["titre"].lower()).strip())
        if k in seen: twice.append(f"{z}: {n['titre']}")
        seen.add(k)
    put("double_news", twice)


def lab():
    c, o = cmd(NODE, "tests_front/lab_audit.mjs", A.data); m = re.search(r"(\d+)/(\d+) values identical", o)
    if not m: raise RuntimeError(o[-300:])
    res["lab_gaps"] = {"value": int(m[2]) - int(m[1]), "where": [l.strip()[:200] for l in o.splitlines() if "GAP" in l][:12]}


def calc():
    c, o = cmd(NODE, "tests_front/test_calc.js"); m = re.search(r"/ (\d+) ✗", o); res["calc_failures"] = {"value": int(m[1]) if m else 1, "where": [l[:200] for l in o.splitlines() if l.strip().startswith("✗")][:12]}


def engine():
    T = [("sainhe_backend", "tests/test_pipeline.py"), ("sainhe_backend", "tests/test_crisis_fx.py"), (".", "tests/test_fetch_prices.py"), (".", "tests/test_workflow_queue.py"), (".", "tests/test_audit_values.py"), (".", "tests/test_measures_checks.py"), (".", "tests/test_missing_reasons.py"), (".", "tests/test_macro_official.py"), (".", "tests/test_restore.py"), (".", "tests/test_silent_news.py"), (".", "tests/test_sector_dates.py"), ("sainhe_backend", "tests/test_last_day.py"), (".", "tests_front/test_measures.mjs")]
    with ThreadPoolExecutor(3) as ex: put("engine_failures", [f for (d, f), (c, _) in zip(T, ex.map(lambda t: cmd(NODE if t[1].endswith(".mjs") else sys.executable, t[1], cwd=ROOT / t[0]), T)) if c])


def contract():
    for _ in range(2):                              # a page still computing looks like lost content: asked twice before saying so
        c, o = cmd(NODE, "tests_front/content_contract.mjs", "check", A.pages); m = re.search(r"content contract: (\d+)/(\d+)", o)
        if not m: raise RuntimeError(o[-300:])
        if m[1] == m[2]: break
    res["lost_content"] = {"value": int(m[2]) - int(m[1]), "where": [l.strip()[:200] for l in o.splitlines() if "LOST" in l][:12]}


def pages():
    c, o = cmd(NODE, "tests_front/measure_pages.mjs", A.pages); res.update(json.loads(o[o.index("{"):o.rindex("}") + 1]))


def http():
    P = ["/", "/stock-analysis", "/learn", "/contact"]; html = {p: page(p) for p in P}; bad, ext = [], {}
    for p, h in html.items():
        for u in set(re.findall(r'<a\b[^>]*?href="([^"#][^"]*|#[^"]+)"', h)):
            u = u.replace("&amp;", "&")
            if re.match(r"mailto:|javascript:|tel:", u) or "${" in u or "'" in u: continue
            full, frag = urldefrag(urljoin(A.pages + p, u))
            if full.startswith((A.pages, "https://sainhe.com")):
                q = full.replace("https://sainhe.com", "").replace(A.pages, "") or "/"
                frag = frag.removeprefix("open-")                 # #open-x opens the panel x
                if frag and "=" not in frag and q in html and not re.search(rf'["\'#]{re.escape(frag)}["\'\s(=]', html[q]): bad.append(f"{p}: {q}#{frag}")
                elif q not in html: ext[A.pages + q] = p
            else: ext[full] = p
    def alive(u):
        for _ in range(2):
            try: return cr.get(u, impersonate="chrome", timeout=20).status_code not in (404, 410)
            except Exception as e:
                if "resolve host" in str(e): return False
        return True                                 # slow or refusing robots: not proof of a dead link
    with ThreadPoolExecutor(8) as ex: bad += [f"{ext[u]}: {u}" for u, ok in zip(ext, ex.map(alive, ext)) if not ok]
    put("dead_links", bad)
    h = {k.lower(): v for k, v in get(A.pages + "/").headers.items()}; csp = h.get("content-security-policy", "")
    put("missing_headers", [n for n, ok in (("Strict-Transport-Security", "strict-transport-security" in h), ("Content-Security-Policy", bool(csp)), ("no framing by other sites", "frame-ancestors" in csp or "x-frame-options" in h),
                                          ("X-Content-Type-Options", "x-content-type-options" in h), ("Referrer-Policy", "referrer-policy" in h), ("Permissions-Policy", "permissions-policy" in h)) if not ok])


import measure_site_b as setb                       # noqa: E402  (needs the helpers above)
GROUPS = {f.__name__: f for f in (audit, plant, facts, lab, calc, engine, contract, pages, http)} | setb.bind(put, get, cmd, NODE, A, ROOT, res)
ALL = M | setb.M | SILENT | setb.SILENT
# what must never wait for its day: a wrong or late figure, a broken calculation, lost content
DAILY = [k for k, m in M.items() if m[1] == 5]


def method():
    from measure_checks import advice, avoidable_proxy, ghost_debt, growth_at_wacc, range_outside
    sys.path.insert(0, str(ROOT / "sainhe_backend")); from config import RF_FRED_SERIES_BY_CURRENCY as S    # noqa: E402
    vm = J("/data/stock/valuation_map.json"); R = {}
    with ThreadPoolExecutor(6) as ex:
        for t, r in zip([x["ticker"] for x in vm["rows"]], ex.map(lambda t: J(f"/data/stock/{t}_report.json"), [x["ticker"] for x in vm["rows"]])): R[t] = r
    put("ghost_debt", [x for t, r in R.items() for x in ghost_debt(t, r)]); put("avoidable_proxy", [x for t, r in R.items() for x in avoidable_proxy(t, r, S)])
    put("range_outside", [x for t, r in R.items() for x in range_outside(t, r)]); put("growth_at_wacc", [x for t, r in R.items() for x in growth_at_wacc(t, r)])
    put("advice_tone", [x for p in ("/", "/stock-analysis", "/learn", "/contact", "/data/decks.json") for x in advice(p, page(p))])


GROUPS["method"] = method


def rank(k):
    _, g, lim, _ = ALL[k]; r = res.get(k)
    if not r or r["value"] is None or r["value"] <= lim: return 0
    over = r["value"] - lim if lim == 0 else (r["value"] / lim - 1) * 10       # same scale as the marks in TACHES/tableau.py
    return round(g * 10 + min(9, 3 * math.log10(1 + over)), 1)


def go(g):
    try: GROUPS[g]()
    except Exception as e:                          # a measure that could not be taken is said, never counted as good
        for k, m in ALL.items():
            if m[0] == g and k not in res: res[k] = {"value": None, "where": [f"not measured: {type(e).__name__}: {str(e)[:160]}"]}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); t0 = time.time()
    if A.only:
        go(ALL[A.only][0]); r = res[A.only]; lim = A.max if A.max is not None else ALL[A.only][2]; ok = r["value"] is not None and r["value"] <= lim
        print("\n".join("  " + w for w in r["where"])); print(f"{A.only}: {r['value']} (limit {lim:g}) {'ok' if ok else 'NOT ok'}"); sys.exit(0 if ok else 1)
    keys = (list(M) if A.set == "A" else list(setb.M) + DAILY) + list(SILENT if A.set == "A" else setb.SILENT)
    groups = list(dict.fromkeys(ALL[k][0] for k in keys))
    if A.set == "A": go("pages")                    # alone: the speed figures would measure the neighbours
    else: go("reader"); go("api")
    with ThreadPoolExecutor(8) as ex: list(ex.map(go, [g for g in groups if g not in ("reader", "api", "plant") and (A.set == "B" or g != "pages")]))
    if "plant" in groups: go("plant")
    out = [{"id": k, "what": ALL[k][3], "gravity": ALL[k][1], "limit": ALL[k][2], **res[k], "rank": rank(k), "silent": k in SILENT or k in setb.SILENT} for k in keys]
    out.sort(key=lambda r: -r["rank"])
    for r in out: print(f"{'?' if r['value'] is None else '✗' if r['rank'] else '✓'} {r['rank']:5.1f}  {r['id']:16s} {str(r['value']):>6s}  (limit {r['limit']:g})  {r['what']}")
    good = sum(1 for r in out if r["value"] is not None and not r["rank"])
    print(f"measures, set {A.set}: {good}/{len(out)} within (silent guards included) their limit · {sum(r['value'] is None for r in out)} not taken · {time.time() - t0:.0f} s · worst: {', '.join(r['id'] for r in out[:5] if r['rank'])}")
    if A.out: Path(A.out).write_text(json.dumps({"date": datetime.now().isoformat(timespec="minutes"), "set": A.set, "commit": cmd("git", "rev-parse", "--short", "HEAD")[1].strip(), "data": A.data, "pages": A.pages, "measures": out}, ensure_ascii=False, indent=1), encoding="utf-8")

"""Set B: forty more measures, from another angle. Set A asks « is it right, does it work? »; set B asks « does it serve the
reader, does it hold when something goes wrong, can it be found, can it be maintained? ». Same rules: see measure_site.py."""
import json, re, subprocess, time
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin

M = {
 "long_sentences":      ("reader",  2, 0, "Sentences of more than 35 words"),
 "hard_reading":        ("reader",  2, 50, "Reading difficulty, 0 easy to 100 (100 minus the Flesch score)"),
 "unexplained_terms":   ("reader",  3, 0, "Acronyms used on the site and never spelled out in Learn"),
 "french_left":         ("reader",  2, 0, "French left on the English site"),
 "double_words":        ("reader",  2, 0, "Words typed twice"),
 "charts_no_source":    ("reader",  3, 0, "Charts with neither source nor date beside them"),
 "no_focus_ring":       ("reader",  3, 0, "Stops of the Tab key that show nothing"),
 "keyboard_traps":      ("reader",  4, 0, "Places the keyboard cannot leave"),
 "reflow_320":          ("reader",  3, 0, "Pages too wide at 320 px, or zoomed four times"),
 "tablet_overflow":     ("reader",  3, 0, "Pages too wide on a tablet"),
 "landscape_covered":   ("reader",  3, 30, "Share of a phone held sideways hidden by fixed bars, %"),
 "endless_motion":      ("reader",  3, 0, "Animations that never stop although the reader asked for less motion"),
 "words_without_script":("reader",  3, 0, "Pages nearly empty without JavaScript"),
 "long_pages":          ("reader",  2, 15, "Longest page, in phone screens"),
 "broken_without_data": ("reader",  4, 0, "Errors shown when the data files do not arrive"),
 "slow_network_ms":     ("reader",  3, 4000, "Main content on a slow phone network, milliseconds"),
 "third_parties":       ("reader",  3, 0, "Outside companies that see each visit"),
 "cookies":             ("reader",  4, 0, "Cookies"),
 "undeclared_storage":  ("reader",  3, 0, "Things kept in the browser and not told on the Legal page"),
 "inline_script_kb":    ("reader",  3, 20, "Script written inside the pages, KB (blocks a strict protection)"),
 "unused_code_pct":     ("reader",  2, 50, "Script never run when a page opens, worst page, %"),
 "missing_meta":        ("found",   3, 0, "Titles, descriptions, sharing pictures or canonical addresses missing or too long"),
 "sitemap_gaps":        ("found",   3, 0, "Pages missing from the site map, or dead in it"),
 "bad_structured_data": ("found",   2, 0, "Pages without valid structured data"),
 "hidden_pages":        ("found",   4, 0, "Pages search engines are told to ignore"),
 "soft_404":            ("found",   4, 0, "Wrong addresses answered as if they existed"),
 "double_addresses":    ("found",   3, 0, "The same page served at two addresses"),
 "guardrails_open":     ("guard",   5, 0, "What does not stop the night loop from reaching production"),
 "restore_untested":    ("guard",   4, 0, "Database restore never tried by a test"),
 "upload_unguarded":    ("guard",   4, 0, "Database upload that does not compare rows with the copy it replaces"),
 "mcp_batch_unlimited": ("guard",   3, 0, "MCP accepts a batch of 25 requests in one call"),
 "unpinned_code":       ("guard",   3, 0, "Outside code that can change without us: actions not fixed to a commit, scripts without integrity"),
 "silent_news":         ("runs",    3, 0, "News sources that gave nothing in the last build"),
 "failed_runs":         ("runs",    4, 0, "Automatic runs failed or cancelled in seven days"),
 "longest_gap_h":       ("runs",    4, 12, "Longest time without a successful data run in seven days, hours"),
 "private_in_repo":     ("code",    5, 0, "E-mail addresses, keys or home folders in the public repository"),
 "loose_dependencies":  ("code",    3, 0, "Dependencies without a fixed version"),
 "huge_files":          ("code",    2, 0, "Source files of more than 1,200 lines"),
 "untested_scripts":    ("code",    3, 0, "Data scripts no test ever loads"),
 "orphan_templates":    ("code",    2, 0, "Templates no page uses"),
}
assert len(M) == 40
SILENT = {                                         # still measured, out of the marks (21 Dec 2026)
 "api_failures":        ("api",     4, 0, "API addresses that do not answer"),
 "mcp_failures":        ("api",     4, 0, "MCP tools that fail"),
 "api_slow_ms":         ("api",     3, 1000, "Slowest API answer, milliseconds (median of three)"),
 "facts_no_source":     ("api",     4, 0, "Published figures without a source or a date"),
 "llms_dead_links":     ("api",     3, 0, "Dead links in llms.txt"),
}


def bind(put, get, cmd, NODE, A, ROOT, res):
    PAGES = ("/", "/stock-analysis", "/learn", "/contact")

    def reader():
        c, o = cmd(NODE, "tests_front/measure_reader.mjs", A.pages); res.update(json.loads(o[o.index('{"'):o.rindex("}") + 1]))

    def found():
        from curl_cffi import requests as cr
        ask = lambda u, **k: cr.get(u, impersonate="chrome", timeout=30, **k); html = {p: get(A.pages + p).text for p in PAGES}; miss, sd, hid = [], [], []
        for p, h in html.items():
            one = lambda rx: (re.search(rx, h, re.I | re.S) or [None, ""])[1].strip()
            title, desc = one(r"<title>(.*?)</title>"), one(r'<meta[^>]+name="description"[^>]+content="([^"]*)"')
            miss += [f"{p}: {n}" for n, ok in (("title", 10 <= len(title) <= 65), ("description", 50 <= len(desc) <= 165), ("canonical", bool(one(r'<link[^>]+rel="canonical"[^>]+href="([^"]+)"'))),
                     ("sharing picture", bool(one(r'property="og:image"[^>]+content="([^"]+)"'))), ("sharing title", bool(one(r'property="og:title"[^>]+content="([^"]+)"'))), ("language", bool(one(r'<html[^>]+lang="([^"]+)"')))) if not ok]
            ld = re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', h, re.S)
            try: ok = bool(ld) and all(json.loads(x) for x in ld)
            except ValueError: ok = False
            if not ok: sd.append(p)
            r = ask(A.data + p)                       # night is hidden on purpose: only the live site counts
            if "noindex" in (r.headers.get("x-robots-tag") or "") or re.search(r'<meta[^>]+robots[^>]+noindex', r.text): hid.append(p)
        put("missing_meta", miss); put("bad_structured_data", sd); put("hidden_pages", hid)
        urls = re.findall(r"<loc>([^<]+)</loc>", get(A.pages + "/sitemap.xml").text); path = lambda u: re.sub(r"^https?://[^/]+", "", u) or "/"
        with ThreadPoolExecutor(8) as ex: dead = [path(u) for u, s in zip(urls, ex.map(lambda u: ask(A.pages + path(u)).status_code, urls)) if s != 200]
        put("sitemap_gaps", [f"missing {p}" for p in PAGES if p not in map(path, urls)] + [f"dead {p}" for p in dead])
        put("soft_404", [f"{u} answers 200" for u in ("/no-such-page", "/learn/no-such-page", "/stock/NOPE.md", "/data/none.json") if ask(A.data + u).status_code == 200])
        two = [f"{u} answers without sending to the right address" for u in ("/learn.html", "/index.html", "/stock-analysis.html") if ask(A.data + u, allow_redirects=False).status_code == 200]
        host = A.data.split("//")[1]
        try: two += [f"www.{host}"] if ask(f"https://www.{host}/", allow_redirects=False).status_code == 200 else []
        except Exception: pass                        # no www at all: no double
        try: two += ["http:// without encryption"] if ask(f"http://{host}/", allow_redirects=False).status_code == 200 else []
        except Exception: pass
        put("double_addresses", two)

    def api():
        from curl_cffi import requests as cr
        R = ["/api", "/api/openapi.json", "/api/freshness", "/api/companies", "/api/companies?sector=Energy", "/api/companies/ASML", "/api/companies/2222.SR?sections=all", "/api/compare?tickers=KO,NESN.SW", "/api/indicators", "/api/indicators/macro.vix",
             "/api/indicators/fx.EUR", "/api/sectors", "/api/sectors?region=EU", "/api/watchlist", "/api/watchlist?ticker=KO", "/api/glossary", "/api/glossary/wacc"]
        bad, slow = [], []
        for u in R:
            T = []
            for _ in range(3):
                t = time.time(); r = cr.get(A.data + u, impersonate="chrome", timeout=30); T.append((time.time() - t) * 1000)
            try: ok = r.status_code == 200 and bool(r.json())
            except ValueError: ok = False
            if not ok: bad.append(f"{u} {r.status_code}")
            slow.append((round(sorted(T)[1]), u))
        e = cr.get(A.data + "/api/companies/NOPE", impersonate="chrome", timeout=30)
        if e.status_code != 404: bad.append(f"unknown company answers {e.status_code}, not 404")
        put("api_failures", bad); v, u = max(slow); res["api_slow_ms"] = {"value": v, "where": [u]}
        def rpc(m, p=None):
            r = cr.post(A.data + "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p or {}}, headers={"Accept": "application/json, text/event-stream"}, impersonate="chrome", timeout=30); t = r.text
            return json.loads(t[t.index("{"):t.rindex("}") + 1])
        bad = []
        rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "measure", "version": "1"}})
        VAL = {"ticker": "KO", "tickers": ["KO", "ASML"], "id": "macro.vix", "indicator": "macro.vix", "term": "wacc", "region": "EU", "query": "KO"}
        for t in rpc("tools/list")["result"]["tools"]:
            sc = t.get("inputSchema", {}); a = {k: VAL.get(k, "KO") for k in sc.get("required", [])}
            r = rpc("tools/call", {"name": t["name"], "arguments": a})
            if "error" in r or r.get("result", {}).get("isError"): bad.append(f"{t['name']} {a}: {json.dumps(r)[:120]}")
        put("mcp_failures", bad)
        J = lambda p: get(A.data + p).json(); mk, wa = J("/data/facts/market.json"), J("/data/facts/watchlist.json")
        put("facts_no_source", [f["id"] for g in ("indicators", "rates", "fx", "indices") for f in mk[g] if not f.get("source") or not (f.get("as_of") or f.get("observation_date"))] + [r["ticker"] for r in wa["rows"] if not r["close"].get("source") or not (r["close"].get("as_of") or r["close"].get("value") is None and r["close"].get("reason"))])
        L = {urljoin(A.data, u) for u in re.findall(r"\]\(([^)\s]+)\)", get(A.data + "/llms.txt").text)}
        with ThreadPoolExecutor(8) as ex: put("llms_dead_links", [u for u, s in zip(L, ex.map(lambda u: cr.get(u, impersonate="chrome", timeout=30).status_code, L)) if s in (404, 410)])

    def runs():
        from measure_checks import silent_sources
        quiet = silent_sources(get(A.data + "/data/news.json").json())
        if quiet is None: res["silent_news"] = {"value": None, "where": ["not measured: news.json has no record of the last fetch yet"]}
        else: put("silent_news", quiet)
        c, o = cmd("gh", "run", "list", "-R", "MUGIWARA95D/sainhe-v4", "--limit", "200", "--json", "workflowName,conclusion,createdAt,headBranch,databaseId"); since = datetime.now(timezone.utc) - timedelta(days=7)
        R = [(datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")), r) for r in json.loads(o)]; R = [(t, r) for t, r in R if t > since]
        put("failed_runs", [f"{t:%d %b %H:%M} {r['workflowName']} {r['conclusion']} ({r['headBranch']}, {r['databaseId']})" for t, r in R if r["conclusion"] in ("failure", "cancelled", "timed_out")])
        ok = sorted(t for t, r in R if r["conclusion"] == "success" and "Pipeline" in r["workflowName"] and r["headBranch"] != "night") + [datetime.now(timezone.utc)]
        g = max(((b - a).total_seconds() / 3600, a) for a, b in zip([since] + ok, ok)); res["longest_gap_h"] = {"value": round(g[0], 1), "where": [f"from {g[1]:%d %b %H:%M} UTC"]}

    def code():
        files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.split("\n"); txt = {}
        for f in files:
            if re.search(r"\.(py|mjs|js|html|md|yml|yaml|toml|txt|json|css|sh)$", f) and (ROOT / f).stat().st_size < 3_000_000: txt[f] = (ROOT / f).read_text(encoding="utf-8", errors="replace")
        # said by its kind and place, never by its content: this output can end up in a public log
        P = {"e-mail": r"[\w.+-]+@(?:gmail|hotmail|outlook|yahoo|icloud|proton\w*|bluewin|gmx)\.\w+", "key": r"(?:ghp_|github_pat_|\bsk-(?:ant|proj)-[A-Za-z0-9]{8}|\bsk-[A-Za-z0-9]{32}|AKIA[0-9A-Z]{12}|AIza[0-9A-Za-z_-]{30}|-----BEGIN [A-Z ]*PRIVATE KEY)", "home folder": r"C:[\\/]+Users[\\/]+(?!runneradmin|<|you|name|USER)\w+"}
        put("private_in_repo", [f"{k} in {f}:{t[:m.start()].count(chr(10)) + 1}" for f, t in txt.items() if not f.endswith(("measure_site_b.py",)) for k, rx in P.items() for m in list(re.finditer(rx, t))[:3]])
        put("loose_dependencies", [f"{f}: {l.strip()}" for f, t in txt.items() if f.endswith("requirements.txt") for l in t.splitlines() if l.strip() and not l.strip().startswith(("#", "-")) and "==" not in l])
        put("huge_files", [f"{f}: {t.count(chr(10))} lines" for f, t in txt.items() if t.count("\n") > 1200 and f.endswith((".py", ".mjs", ".js", ".html"))])
        from measure_checks import loaded; tests = {f: t for f, t in txt.items() if "test" in f.lower()}
        put("untested_scripts", [f for f in txt if re.match(r"scripts/\w+\.py$", f) and not loaded(f.split("/")[-1][:-3], tests)])
        used = " ".join(t for f, t in txt.items() if f.endswith((".html", ".py"))); put("orphan_templates", [f for f in txt if f.startswith("templates/partials/") and f.split("/")[-1] not in used])

    def guard():
        from curl_cffi import requests as cr
        from measure_checks import guardrails, unpinned
        W = {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in (ROOT / ".github/workflows").glob("*.yml")}
        prot = {b: cmd("gh", "api", f"repos/MUGIWARA95D/sainhe-v4/branches/{b}/protection")[0] == 0 for b in ("main", "dev")}
        ch = cmd("git", "diff", "--name-only", "origin/dev...origin/night")[1].split()
        hp = cmd("git", "config", "--worktree", "--get", "core.hooksPath")[1].strip()
        hook = bool(hp) and (Path(hp) / "pre-push").exists() and "refs/heads/night" in (Path(hp) / "pre-push").read_text(encoding="utf-8")
        put("guardrails_open", guardrails(W.get(".github/workflows/sainhe.yml", ""), prot, ch, hook))
        put("restore_untested", [] if list(ROOT.glob("tests/test_restore*.py")) + list(ROOT.glob("sainhe_backend/tests/test_restore*.py")) else ["no test downloads a kept copy, checks it and builds the site from it"])
        put("upload_unguarded", [] if re.search(r"COUNT\(", (ROOT / "scripts/gdrive_sync.py").read_text(encoding="utf-8")) else ["scripts/gdrive_sync.py upload checks integrity only: an empty or older base would replace the good one"])
        r = cr.post(A.data + "/mcp", json=[{"jsonrpc": "2.0", "id": i, "method": "ping"} for i in range(25)], headers={"Accept": "application/json, text/event-stream"}, impersonate="chrome", timeout=30)
        put("mcp_batch_unlimited", [f"a batch of 25 answered {r.status_code}"] if r.status_code == 200 else [])
        put("unpinned_code", unpinned(W, {p: get(A.pages + p).text for p in PAGES}))

    return {f.__name__: f for f in (reader, found, api, runs, code, guard)}

"""The second set of measures must see a planted fault and stay silent on a sound repository, without network.
23 Dec 2026: this script judged the others (« data scripts no test ever loads ») and no test loaded it.   python tests/test_measures_b.py"""
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import measure_site_b

bad = 0


def check(what, got, want):
    global bad; ok = got == want; bad += not ok
    print("✓" if ok else "✗", what, "" if ok else f"→ {got}, expected {want}")


def taken(name, root=Path("."), cmd=None, pages=None):
    """The figures one check gives, on false files and false answers."""
    out, res = {}, {}
    get = lambda u: SimpleNamespace(json=lambda: pages, text=json.dumps(pages))
    measure_site_b.bind(out.__setitem__, get, cmd, "node", SimpleNamespace(pages="p", data="d"), root, res)[name]()
    return out | {k: v["value"] if v["value"] is None else v["where"] for k, v in res.items()}


def repo(d, files):
    root = Path(d); subprocess.run(["git", "init", "-q", d], check=True)
    for f, t in files.items(): (root / f).parent.mkdir(parents=True, exist_ok=True); (root / f).write_text(t, encoding="utf-8")
    subprocess.run(["git", "-c", "core.autocrlf=false", "add", "-A"], cwd=d, check=True, capture_output=True)
    return root


# written in pieces: this file is public too, and the measure reads it
MAIL, KEY, HOME = "someone" + "@" + "gmail.com", "AKIA" + "ABCDEFGHIJKL", "C:" + "/Users/" + "somebody/x"
SOUND = {"requirements.txt": "# exact\nrequests==2.34.2\n", "scripts/fetch_a.py": "x = 1\n", "tests/test_a.py": "import fetch_a\n",
         "templates/partials/_a.html": "<p>a</p>\n", "templates/index.html": "{% include 'partials/_a.html' %}\n"}
FAULT = SOUND | {"requirements.txt": "requests>=2\nnumpy==2.4.6\n", "scripts/fetch_b.py": "y = 2\n", "templates/partials/_lost.html": "<p>b</p>\n",
                 "long.js": "a();\n" * 1201, "note.md": f"line\n{MAIL}\n", "conf.yml": f"k: {KEY}\n", "path.txt": HOME + "\n"}
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as a, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as b:
    s, f = taken("code", repo(a, SOUND)), taken("code", repo(b, FAULT))
    check("a sound repository: no fault anywhere", {k: v for k, v in s.items() if v}, {})
    check("a dependency without a fixed version is named, the fixed one is not", f["loose_dependencies"], ["requirements.txt: requests>=2"])
    check("a file of more than 1,200 lines", f["huge_files"], ["long.js: 1201 lines"])
    check("a data script no test loads", f["untested_scripts"], ["scripts/fetch_b.py"])
    check("a template no page uses", f["orphan_templates"], ["templates/partials/_lost.html"])
    check("an address, a key and a home folder: the place is said", sorted(f["private_in_repo"]), ["e-mail in note.md:2", "home folder in path.txt:1", "key in conf.yml:1"])
    check("... never what they hold", any(x in json.dumps(f) for x in (MAIL, KEY, HOME)), False)

ago = lambda h: (datetime.now(timezone.utc) - timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
RUN = lambda h, c, n="SAINHE — Data Pipeline", b="main": {"workflowName": n, "conclusion": c, "createdAt": ago(h), "headBranch": b, "databaseId": 1}
answer = lambda *r: lambda *a: (0, json.dumps(list(r)))
r = taken("runs", cmd=answer(RUN(1, "success"), RUN(30, "failure"), RUN(200, "failure"), RUN(40, "cancelled"), *[RUN(h, "success") for h in range(2, 168, 6)]), pages={"data": {}})
check("runs failed or cancelled in seven days, the older one left out", len(r["failed_runs"]), 2)
check("news without a record of its last fetch: not measured, never « 0 »", r["silent_news"], None)
gap = {}; measure_site_b.bind(lambda *a: None, lambda u: SimpleNamespace(json=lambda: {"data": {}}), answer(RUN(1, "success"), RUN(60, "success"), RUN(30, "success", b="night"), *[RUN(h, "success") for h in range(61, 168, 6)]), "node", SimpleNamespace(pages="p", data="d"), Path("."), gap)["runs"]()
check("the longest time without a good run; a night build does not fill it", round(gap["longest_gap_h"]["value"]), 59)
run = lambda limit: subprocess.run([sys.executable, "-X", "utf8", "scripts/measure_site.py", "--only", "huge_files", "--max", str(limit)], cwd=Path(__file__).resolve().parent.parent, capture_output=True, text=True, encoding="utf-8")
ok, over = run(9999), run(-1)
check("the command itself: green within its limit, red over it, the figure said", (ok.returncode, over.returncode != 0, "huge_files: " in ok.stdout, "NOT ok" in over.stdout), (0, True, True, True))
print("second set of measures:", "all passed" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)

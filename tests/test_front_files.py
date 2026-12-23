"""The scripts moved out of the pages: nothing lost, nothing reordered, data left in place.  py tests/test_front_files.py"""
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from front_files import move_scripts

bad = 0


def case(name, got, want):
    global bad
    if got != want: bad += 1
    print(f"{'✓' if got == want else '✗'} {name}" + ("" if got == want else f": {got!r}, expected {want!r}"))


A = '''<head><!-- not one: <script>no()</script> --><style>/* nor <script> this */</style><script>both("é → 1")</script>
<script type="application/ld+json">{"a":1}</script></head><body><script src="/lib.js"></script>
<script id="calc" data-x="1">
/* a tag in a comment: <script type="application/json"> */ first(); var s = "<\\/script>";
</script><script type="application/json" id="d">{"b":2}</script><script type="module">second()</script></body>'''
B = '<script>both("é → 1")</script><p>words</p><script>only_b()</script>'

with tempfile.TemporaryDirectory() as d:
    out = Path(d); (out / "js").mkdir(); (out / "js" / "index.000000000000.js").write_text("secret of the preview")
    (out / "index.html").write_text(A, encoding="utf-8"); (out / "learn.html").write_text(B, encoding="utf-8")
    info = move_scripts(out); a, b = ((out / f).read_text(encoding="utf-8") for f in ("index.html", "learn.html"))
    files = {p.name: p.read_text(encoding="utf-8") for p in (out / "js").iterdir()}
    calls = lambda h: re.findall(r'src="/js/([^"]+)"', h)
    back = lambda h: re.sub(r'<script([^>]*) src="/js/([^"]+)"></script>', lambda m: f"<script{m[1]}>{files[m[2]]}</script>", h)
    case("put back in place, the page is the same to the letter", (back(a), back(b)), (A, B))
    case("each script is called once, in the order of the page", [files[x].strip()[:4] for x in calls(a)], ["both", "/* a", "seco"])
    case("data, libraries, comments and styles are left alone", [x in a for x in ('{"a":1}', '{"b":2}', '<script src="/lib.js"></script>', "<script>no()</script>", "nor <script> this")], [True] * 5)
    case("a script of two pages is one file", (calls(a)[0] == calls(b)[0], calls(a)[0].split(".")[0], calls(b)[1].split(".")[0]), (True, "shared", "learn"))
    case("its marks stay on it", bool(re.search(r'<script id="calc" data-x="1" src="/js/index\.[0-9a-f]{12}\.js"></script>', a)), True)
    case("nothing of an earlier build stays", "index.000000000000.js" in files, False)
    case("what is said to the log", (info["files"], info["pages"]), (4, 2))
    first = calls(a); (out / "index.html").write_text(A.replace("first()", "changed()"), encoding="utf-8"); (out / "learn.html").write_text(B, encoding="utf-8"); move_scripts(out)
    now = calls((out / "index.html").read_text(encoding="utf-8"))
    case("a new content has a new name, the others keep theirs", [x == y for x, y in zip(first, now)], [True, False, True])

print("front files:", "all passed" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)

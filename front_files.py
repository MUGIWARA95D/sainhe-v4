"""The scripts of the finished pages, moved into files (23 Dec 2026).

A browser told « script-src 'self' » runs only the files of the site: a script slipped into a page (a headline, a company name, a
link) does nothing. That rule forbids the scripts written inside the pages, so each one becomes /js/<page>.<hash of its content>.js,
called from the very same place, neither async nor defer: same order, same moment. A script several pages share is one file
(« shared »), downloaded once; a new content is a new name, so a file can be kept for a year.

Called last by render_html.render(). The templates do not change: scripts are still written, read and tested where they serve.
Tests: tests/test_front_files.py, tests_front/test_csp.mjs"""
import hashlib
import re
import shutil
from pathlib import Path

# comments and styles are stepped over: a « <script » written there is only text
PART = re.compile(r"<!--.*?-->|<style\b.*?</style\s*>|<script\b([^>]*)>(.*?)</script\s*>", re.S | re.I)
CODE = {"", "text/javascript", "application/javascript", "module"}


def is_inline_code(m: re.Match) -> bool:
    """an executable script written in the page: neither a file, nor data (application/json, ld+json)"""
    if m[2] is None or re.search(r"\bsrc\s*=", m[1], re.I): return False
    kind = re.search(r"""\btype\s*=\s*["']?([^"'\s>]*)""", m[1], re.I)
    return (kind[1].lower() if kind else "") in CODE


def move_scripts(out: Path) -> dict:
    """Moves the scripts of every page of the folder. The folder js/ starts empty: the same output/ serves the preview, then the
    live site, and nothing of the first may leave with the second."""
    out = Path(out); js = out / "js"
    if js.exists(): shutil.rmtree(js)
    pages = {p: p.read_text(encoding="utf-8") for p in sorted(out.glob("*.html"))}
    users: dict[str, set] = {}
    for p, html in pages.items():
        for m in PART.finditer(html):
            if is_inline_code(m): users.setdefault(m[2], set()).add(p.stem)
    names = {code: f"{next(iter(on)) if len(on) == 1 else 'shared'}.{hashlib.sha256(code.encode('utf-8')).hexdigest()[:12]}.js" for code, on in users.items()}
    js.mkdir(parents=True)
    for code, name in names.items():
        (js / name).write_text(code, encoding="utf-8", newline="\n")
    for p, html in pages.items():
        p.write_text(PART.sub(lambda m: f'<script{m[1]} src="/js/{names[m[2]]}"></script>' if is_inline_code(m) else m[0], html), encoding="utf-8")
    return {"files": len(names), "kb": round(sum(len(c.encode("utf-8")) for c in names) / 1024), "pages": len(pages)}

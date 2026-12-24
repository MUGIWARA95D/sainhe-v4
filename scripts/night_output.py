"""output/ made ready for the test address as a Worker (night only, after render_html.py):   python scripts/night_output.py
Cloudflare Pages did three things by itself that a Worker does not: previews kept out of search engines, two protections
on every file (Referrer-Policy, nosniff), and _routes.json kept out of the site."""
import sys
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "output")
h = OUT / "_headers"; t = h.read_text(encoding="utf-8")
if "X-Robots-Tag" not in t:
    if not t.startswith("/*\n"): sys.exit("_headers no longer starts with the rule for every page: noindex cannot be added")
    h.write_text(t.replace("/*\n", "/*\n  X-Robots-Tag: noindex\n  Referrer-Policy: strict-origin-when-cross-origin\n  X-Content-Type-Options: nosniff\n", 1), encoding="utf-8")
(OUT / ".assetsignore").write_text("_routes.json\n_worker.js\n", encoding="utf-8")
print("night: every page is noindex, _routes.json is not published")

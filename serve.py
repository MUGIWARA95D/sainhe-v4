"""Simple static server for output/ — used by preview tool.

Serves clean URLs like Cloudflare Pages (/learn → learn.html), since the site links to them
(14 Dec 2026: every internal link to /learn.html was a 308 redirect for Google)."""
import http.server, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "output"
os.chdir(ROOT)
port = int(sys.argv[1]) if len(sys.argv) > 1 else 7723


class CleanURLHandler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        p = super().translate_path(path)
        if not os.path.exists(p) and os.path.exists(p + ".html"):
            return p + ".html"
        return p


http.server.test(HandlerClass=CleanURLHandler, port=port)

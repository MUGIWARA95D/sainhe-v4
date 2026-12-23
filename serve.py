"""Simple static server for output/ — used by preview tool.

Serves clean URLs like Cloudflare Pages (/learn → learn.html), since the site links to them
(14 Dec 2026: every internal link to /learn.html was a 308 redirect for Google), and sends the headers of
output/_headers as Cloudflare does (23 Dec 2026): what the policy would refuse online is refused here too."""
import http.server, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "output"
os.chdir(ROOT)
port = int(sys.argv[1]) if len(sys.argv) > 1 else 7723


def headers_for(path):
    """{name: value} of every rule of _headers that fits this address (« * » = anything), read again each time: a build may just have ended"""
    out, on = {}, False
    f = ROOT / "_headers"
    for line in f.read_text(encoding="utf-8").splitlines() if f.exists() else []:
        if line.startswith("/"): on = re.fullmatch(re.escape(line.strip()).replace(r"\*", ".*"), path) is not None
        elif on and ":" in line:
            name, value = (x.strip() for x in line.split(":", 1)); out[name] = f"{out[name]}, {value}" if name in out else value
    return out


class CleanURLHandler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        p = super().translate_path(path)
        if not os.path.exists(p) and os.path.exists(p + ".html"):
            return p + ".html"
        return p

    def send_response(self, code, message=None):
        self.code = code; super().send_response(code, message)

    def end_headers(self):
        for name, value in headers_for(self.path.split("?")[0]).items():
            if name == "Content-Type": continue                                # said once, by guess_type
            self.send_header(name, "no-store" if name == "Cache-Control" and self.code >= 400 else value)
        super().end_headers()

    def guess_type(self, path):
        return headers_for(self.path.split("?")[0]).get("Content-Type") or super().guess_type(path)


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128                                                   # a page asks for its twenty files at once


http.server.test(HandlerClass=CleanURLHandler, ServerClass=Server, protocol="HTTP/1.1", port=port)

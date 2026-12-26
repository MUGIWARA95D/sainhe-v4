"""The Legal page names what the site really shows (26 Dec 2026).   python tests/test_legal_sources.py

It said that no index data was used while the Dashboard showed eleven indices, and left out the press extracts, the FRED notice, ICE and the Moscow Exchange."""
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402

read = lambda f: (ROOT / f).read_text(encoding="utf-8")
bad = 0


def check(name, ok, why=""):
    global bad
    bad += not ok; print("✓" if ok else "✗", name, "" if ok else why)


page = read("templates/contact.html"); page = page[page.index('id="lrn-legal-sources"'):page.index('id="lrn-legal-errors"')]
said = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)))
about = re.sub(r"\s+", " ", read("ai_layer.py"))
FRED = "This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis."
code = "".join(f.read_text(encoding="utf-8") for f in [ROOT / "config.py", *(ROOT / "scripts").glob("fetch_*.py")])

if re.search(r"""["']\^[A-Z]""", code):
    check("indices shown are announced", "level and the change of stock indices" in said and "does not use or redistribute index data" not in said, "the site shows index levels")
if "stlouisfed" in code:
    check("the FRED notice, word for word", FRED in said and FRED in about, FRED)
    check("the FRED terms are linked", "fred.stlouisfed.org/docs/api/terms_of_use.html" in page)
if "BAML" in code:
    check("ICE is named", "ICE Data Indices" in said and "ICE BofA" in about)
if "moex" in code.lower():
    check("the Moscow Exchange is named", "Moscow Exchange" in said and "Moscow Exchange" in about)
if "resume" in read("boxes/box_03_news.py"):
    check("press extracts are announced", "short extracts" in said and "short extracts" in about)
print("legal sources:", "all good" if not bad else f"{bad} to fix"); sys.exit(1 if bad else 0)

"""The privacy text about accounts says what is really kept and who is really called (23 Dec 2026).   python tests/test_privacy_text.py

The draft left out the sign-in identifier, the day a ticker was added, and the SEC, which the night job asks for each company."""
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
read = lambda f: (ROOT / f).read_text(encoding="utf-8")
bad = 0


def check(name, ok, why=""):
    global bad
    bad += not ok; print("✓" if ok else "✗", name, "" if ok else why)


page = read("templates/contact.html"); draft = re.sub(r"<[^>]+>|\s+", " ", page[page.index("{% if accounts %}"):page.index("{% endif %}\n            <div", page.index("{% if accounts %}"))])
SAID = {"users.id": "random internal number", "users.created_at": "date it was created", "users.notice": "version of this notice", "identities.provider": "sign-in service", "identities.subject": "identifier the sign-in service gives you",
        "identities.user_id": "random internal number", "follows.user_id": "random internal number", "follows.ticker": "tickers you follow", "follows.added_at": "when you added each one",
        "adds.user_id": "random internal number", "adds.day": "the last day you added one", "adds.n": "how many you added the last day",
        "settings.user_id": "random internal number", "settings.body": "the lists you made (companies, indices, currencies, the cards of your desk), the lists of SAINHE you last saw", "settings.updated_at": "the date of your last change"}
base = sqlite3.connect(":memory:")                                      # the tables a database really makes, however they are written
for f in sorted(p for d in ("edge", "functions") for p in (ROOT / d).rglob("*.sql")): base.executescript(f.read_text(encoding="utf-8"))
QUEUE = {"ticker", "state", "reason", "asked_at", "updated_at", "orphan_since", "result"}      # tickers and their figures, nobody's name
for (table,) in base.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall():
    cols = [c[1] for c in base.execute(f'PRAGMA table_info("{table}")')]
    if table == "tickers": check("the queue holds tickers and figures only", set(cols) == QUEUE, set(cols) ^ QUEUE); continue
    for col in cols:
        words = SAID.get(f"{table}.{col}"); check(f"kept: {table}.{col}", bool(words) and words in draft, words or "a new column: say it in templates/contact.html, then here")
HOSTS = {"sec.gov": "SEC", "yahoo.com": "Yahoo Finance", "cloudflare.com": "Cloudflare", "yahoo": "Yahoo Finance", "sainhe.com": "SAINHE"}
code = "".join(read(f"scripts/{f}.py") for f in ("user_tickers", "user_valuation")) + "".join(f.read_text(encoding="utf-8") for d in ("edge", "functions") for f in (ROOT / d).rglob("*") if f.suffix in (".js", ".mjs", ".ts"))
for host in {re.sub(r"^(?:.*\.)?([\w-]+\.\w+)$", r"\1", h) for h in re.findall(r"https?://([\w.-]+)", code)} | {"yahoo"}:
    check(f"called: {host}", HOSTS.get(host, "\0") in draft, "name it in « Who handles it »")
check("the cookie of the sign-in is announced", "cookie" in draft)
check("the backups of the free plan are said as they are: 7 days", "overwritten within 7 days" in draft)
check("the author's own reach is said", "can read what it holds" in draft)
check("the short answer no longer denies accounts", "{% if accounts %}Reading SAINHE takes no account" in page and "about you{% if accounts %} unless you open an account" in page)
print("privacy text:", "all good" if not bad else f"{bad} to fix"); sys.exit(1 if bad else 0)

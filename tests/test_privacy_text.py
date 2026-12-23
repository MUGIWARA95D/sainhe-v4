"""The privacy text about accounts says what is really kept and who is really called (23 Dec 2026).   python tests/test_privacy_text.py

The draft left out the sign-in identifier, the day a ticker was added, and the SEC, which the night job asks for each company."""
import re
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
        "adds.user_id": "random internal number", "adds.day": "the last day you added one", "adds.n": "how many you added the last day"}
sql = re.sub(r"--[^\n]*", "", read("edge/accounts.sql"))
check("the tables change in their own statement, never by ALTER", not re.search(r"\bALTER\b", sql, re.I), "a column added there is not read below")
for table, body in re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?(\w+)\s*\((.*?)\);", sql, re.S):
    if table == "tickers": continue                                   # the queue: tickers and their figures, nobody's name
    for col in re.findall(r"(?:^|,)\s*([a-z_]+)\b(?! KEY)", re.sub(r"\([^()]*\)", "", body)):
        words = SAID.get(f"{table}.{col}"); check(f"kept: {table}.{col}", bool(words) and words in draft, words or "a new column: say it in templates/contact.html, then here")
HOSTS = {"sec.gov": "SEC", "yahoo.com": "Yahoo Finance", "cloudflare.com": "Cloudflare", "yahoo": "Yahoo Finance", "sainhe.com": "SAINHE"}
code = "".join(read(f"scripts/{f}.py") for f in ("user_tickers", "user_valuation")) + "".join(f.read_text(encoding="utf-8") for d in ("edge", "functions") for f in (ROOT / d).rglob("*.js"))
for host in {re.sub(r"^(?:.*\.)?([\w-]+\.\w+)$", r"\1", h) for h in re.findall(r"https?://([\w.-]+)", code)} | {"yahoo"}:
    check(f"called: {host}", HOSTS.get(host, "\0") in draft, "name it in « Who handles it »")
check("the cookie of the sign-in is announced", "cookie" in draft)
check("nothing is promised as already open", '{% if accounts == "draft" %}Once accounts are open, your{% else %}Your{% endif %} profile page' in draft)
print("privacy text:", "all good" if not bad else f"{bad} to fix"); sys.exit(1 if bad else 0)

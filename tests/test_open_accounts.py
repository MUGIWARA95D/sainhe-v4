"""scripts/open_accounts.py against an invented Cloudflare: nothing is created by a reading, a wrong list or a database outside Europe; a second run
changes nothing; the addresses are never printed.   python tests/test_open_accounts.py      No network."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import open_accounts as O

bad = 0
def ok(c, name, more=""):
    global bad
    bad += not c; print("✓" if c else "✗", name, "" if c else f"→ {str(more)[:400]}")


class Cloud:
    """The answers of Cloudflare, and every order received."""
    def __init__(self, team="t.cloudflareaccess.com", base=None, where="eu"): self.team, self.bases, self.where, self.pins, self.apps, self.orders = team, [base] if base else [], where, [], [], []
    def __call__(self, verb, path, body=None):
        if verb != "GET": self.orders.append((verb, path, body))
        if path == "/zones": return [{"name": "sainhe.com", "account": {"id": "acc"}}]
        if path.endswith("/organizations"): return {"auth_domain": self.team} if self.team else None
        if "/d1/database?name=" in path: return [{"name": b, "uuid": "u1"} for b in self.bases]
        if path.endswith("/d1/database/u1"): return {"uuid": "u1", "jurisdiction": self.where}
        if path.endswith("/d1/database"): self.bases, self.where = [body["name"]], body.get("jurisdiction"); return {"uuid": "u1"}
        if path.endswith("/query"): return [{}]
        if path.endswith("/identity_providers"):
            if verb == "POST": self.pins.append({"id": "p1", **body}); return self.pins[-1]
            return self.pins
        if verb == "DELETE": self.apps = []; return {}
        if verb in ("POST", "PUT"): self.apps = [{**body, "id": "a1", "aud": "AUD"}]; return self.apps[0]
        return [{"name": "another", "id": "x"}, *self.apps]


def stopped(cloud, **k):
    try: O.run(cloud, say=lambda t: None, **k); return ""
    except O.Stop as e: return str(e)


said = []; c = Cloud(); r = O.run(c, say=said.append); ok(not c.orders and r["aud"] is None, "a reading creates nothing", c.orders)
for wrong in ("", "nobody", "a@b.ch, <x>@y.ch"): ok("ACCOUNTS_GUESTS" in stopped(c, do="open", mails=wrong) and not c.orders, f"a wrong list ({wrong!r}) stops before anything is created", c.orders)
ok("free plan" in stopped(Cloud(team=None), do="open", mails="a@example.test") , "without Zero Trust it stops: a person chooses the plan")
c2 = Cloud(base=O.SITES["night"][0], where=None); ok("jurisdiction" in stopped(c2, do="open", mails="a@example.test") and not c2.orders, "a database outside Europe stops everything", c2.orders)
r = O.run(c, do="open", mails=" Owner@example.test, guest@example.test,", say=said.append); a = c.apps[0]
ok(r == {"team": "t.cloudflareaccess.com", "database": "u1", "aud": "AUD"} and c.where == "eu", "the database is made in Europe, the three values are given back", r)
ok([d["uri"] for d in a["destinations"]] == ["night.sainhe.workers.dev/profile", "night.sainhe.workers.dev/api/me"], "the door covers the profile and the account, nothing else", a["destinations"])
ok([x["email"]["email"] for x in a["policies"][0]["include"]] == ["guest@example.test", "owner@example.test"] and len(a["policies"]) == 1 and a["allowed_idps"] == ["p1"], "only the addresses given, only the code by e-mail", a["policies"])
ok(not any("@" in t for t in said), "no address is printed", said)
n = len(c.orders); O.run(c, do="open", mails="owner@example.test", say=said.append); new = [v for v, p, b in c.orders[n:]]
ok(new == ["POST", "PUT"] and len(c.pins) == 1 and len(c.apps[0]["policies"][0]["include"]) == 1, "a second run creates nothing twice and follows the new list", c.orders[n:])
O.run(c, do="close", say=said.append); ok(not c.apps and c.bases, "closing takes the door away and keeps the database")
p = Cloud(); O.run(p, do="open", mails="owner@example.test", say=said.append, site="sainhe.com"); a = p.apps[0]
ok([d["uri"] for d in a["destinations"]] == ["sainhe.com/profile", "sainhe.com/api/me"] and p.bases == ["sainhe-accounts-public"] and a["name"] == p.bases[0], "sainhe.com has its own door and its own base", (a["destinations"], p.bases))
n = len(p.orders); O.run(p, do="close", say=said.append); ok(len(p.orders) == n and p.apps, "closing night leaves the door of sainhe.com alone", p.orders[n:])
ok("orders are" in stopped(p, do="opne", site="sainhe.com") and "addresses are" in stopped(p, site="sainhe.ch"), "a misspelt order or address does nothing")
import tomllib; toml = tomllib.loads((O.SCHEMA.parent.parent / "wrangler.toml").read_text(encoding="utf-8")); night = (O.SCHEMA.parent.parent / "wrangler.night.jsonc").read_text(encoding="utf-8")
ok(toml["d1_databases"][0]["database_name"] == O.SITES["sainhe.com"][0] and toml["d1_databases"][0]["database_id"] not in night and toml["vars"]["ACCESS_AUD"] not in night, "sainhe.com never shares night's base or door")
ok(toml["env"]["preview"]["vars"]["REGISTRATION_MODE"] == "closed" and not toml["env"]["preview"].get("d1_databases"), "a preview of the site has no account")
sql = O.SCHEMA.read_text(encoding="utf-8"); ok("CREATE" in sql and all("IF NOT EXISTS" in line for line in sql.splitlines() if line.startswith("CREATE")) and "DROP" not in sql, "the tables can be written twice without loss")
print("open accounts:", "all good" if not bad else f"{bad} to fix"); sys.exit(1 if bad else 0)

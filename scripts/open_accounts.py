"""Opens the accounts on the test address, once: the database in Europe and the sign-in door (26 Dec 2026). Run by hand, never by a workflow.

  python scripts/open_accounts.py             reads only: what exists, what is missing
  python scripts/open_accounts.py --open      creates what is missing; the addresses allowed in come from ACCOUNTS_GUESTS (« a@x, b@y »), never from the code
  python scripts/open_accounts.py --close     takes the door away: nobody can sign in, the database stays

It prints the three values of wrangler.night.jsonc (none is a secret). It never touches sainhe.com, never changes a plan, and stops when Cloudflare wants one.
The key (D1, Access applications, Access organisation) is added to the requests by the network, or read in CLOUDFLARE_API_TOKEN. Test: tests/test_open_accounts.py."""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

API, NAME, HOST, PATHS = "https://api.cloudflare.com/client/v4", "sainhe-accounts", "night.sainhe.workers.dev", ("/profile", "/api/me")
SCHEMA = Path(__file__).resolve().parent.parent / "edge" / "accounts.sql"
MAIL = re.compile(r"^[^@\s,<>\"]+@[^@\s,<>\"]+\.[a-z]{2,}$", re.I)


class Stop(Exception):
    """Something a person has to see first."""


def web(verb: str, path: str, body=None):
    h = {"content-type": "application/json"}
    if os.environ.get("CLOUDFLARE_API_TOKEN"): h["authorization"] = f"Bearer {os.environ['CLOUDFLARE_API_TOKEN']}"
    try:
        with urllib.request.urlopen(urllib.request.Request(API + path, None if body is None else json.dumps(body).encode(), h, method=verb), timeout=60) as r: o = json.load(r)
    except urllib.error.HTTPError as e:
        try: o = json.load(e)
        except ValueError: o = {}
        raise Stop(f"{verb} {path.split('/accounts/')[0] or '/accounts'}…{path.rsplit('/', 1)[-1]}: {e.code} " + "; ".join(str(x.get("message")) for x in o.get("errors") or [])) from None
    if not o.get("success"): raise Stop(f"{verb} {path}: {o.get('errors')}")
    return o.get("result")


def guests(text: str) -> list[str]:
    out = sorted({x.strip().lower() for x in text.split(",") if x.strip()})
    if not out or not all(MAIL.match(x) for x in out): raise Stop("ACCOUNTS_GUESTS must hold the addresses allowed in, separated by commas")
    return out


def door(mails: list[str], pin: str) -> dict:
    return {"name": NAME, "type": "self_hosted", "domain": HOST + PATHS[0], "destinations": [{"type": "public", "uri": HOST + p} for p in PATHS], "session_duration": "168h",
            "allowed_idps": [pin], "auto_redirect_to_identity": True, "app_launcher_visible": False, "http_only_cookie_attribute": True, "same_site_cookie_attribute": "lax",
            "policies": [{"name": f"{NAME}: addresses invited", "decision": "allow", "precedence": 1, "include": [{"email": {"email": m}} for m in mails]}]}


def run(call=web, do: str = "", mails: str = "", say=print) -> dict:
    owners = {z["account"]["id"] for z in call("GET", "/zones")}      # a key limited to D1 and Access may not list the accounts (seen on 26 Dec 2026): the domain names its own
    if len(owners) != 1: raise Stop(f"the key reaches {len(owners)} Cloudflare accounts: one is expected")
    a = f"/accounts/{owners.pop()}"; apps = [x for x in call("GET", a + "/access/apps") if x.get("name") == NAME]
    if do == "close":
        for x in apps: call("DELETE", f"{a}/access/apps/{x['id']}")
        say(f"door closed ({len(apps)} removed); the database is kept"); return {}
    team = (call("GET", a + "/access/organizations") or {}).get("auth_domain")
    if not team: raise Stop("Zero Trust is not set up on this Cloudflare account: a person has to choose the free plan, without a card")
    bases = [x for x in call("GET", a + "/d1/database?name=" + NAME) if x.get("name") == NAME]; pins = [x for x in call("GET", a + "/access/identity_providers") if x.get("type") == "onetimepin"]
    say(f"team {team} · database {'there' if bases else 'missing'} · code by e-mail {'on' if pins else 'missing'} · door {'there' if apps else 'missing'}")
    if do != "open": return {"team": team, "database": bases[0]["uuid"] if bases else None, "aud": apps[0]["aud"] if apps else None}
    who = guests(mails)                                       # everything is checked before the first thing is created
    if len(bases) > 1 or len(apps) > 1: raise Stop("two databases or two doors have this name: look at them first")
    if bases:
        base = call("GET", f"{a}/d1/database/{bases[0]['uuid']}")
        if base.get("jurisdiction") != "eu": raise Stop("the database exists outside the European jurisdiction, which cannot be added later: look at it first")
    else: base = call("POST", a + "/d1/database", {"name": NAME, "jurisdiction": "eu"})
    call("POST", f"{a}/d1/database/{base['uuid']}/query", {"sql": SCHEMA.read_text(encoding="utf-8")})       # « IF NOT EXISTS » everywhere: a second run changes nothing
    pin = pins[0] if pins else call("POST", a + "/access/identity_providers", {"name": "Code by e-mail", "type": "onetimepin", "config": {}})
    app = call("PUT", f"{a}/access/apps/{apps[0]['id']}", door(who, pin["id"])) if apps else call("POST", a + "/access/apps", door(who, pin["id"]))
    say(f"open for {len(who)} addresses"); return {"team": team, "database": base["uuid"], "aud": app["aud"]}


if __name__ == "__main__":
    try: print(json.dumps(run(do=sys.argv[1].lstrip("-") if len(sys.argv) > 1 else "", mails=os.environ.get("ACCOUNTS_GUESTS", "")), indent=1))
    except Stop as e: sys.exit(f"stopped: {e}")

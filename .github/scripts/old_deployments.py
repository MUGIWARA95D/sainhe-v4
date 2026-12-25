"""Deletes the versions of the site that Cloudflare Pages keeps for more than KEEP_DAYS days.

Every publication leaves a copy of the whole site at its own public address (xxxxxxxx.sainhe.pages.dev), with the
news of its day. The owner, 25 Dec 2026: no old news link stays public. The versions of the last seven days stay, to
go back quickly; an older one is built again from its commit.

    python old_deployments.py            lists what would go, deletes nothing
    python old_deployments.py --delete   deletes it for good

Never deleted: the version that sainhe.com serves, whatever its age. If Cloudflare does not name it, nothing goes.
The logs of a public repository are public: dates and branches are printed, never an address.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

PROJECT = "sainhe"
KEEP_DAYS = 7
PER_PAGE = 25          # the most that Cloudflare gives in one page of deployments
API = "https://api.cloudflare.com/client/v4/accounts/{account}/pages/projects/" + PROJECT


def when(deployment):
    return datetime.fromisoformat(deployment["created_on"][:19]).replace(tzinfo=timezone.utc)


def branch(deployment):
    return ((deployment.get("deployment_trigger") or {}).get("metadata") or {}).get("branch") or "?"


def newest_of_branches(deployments):
    """Ids of the last version of each branch: Cloudflare may refuse to delete those."""
    last = {}
    for d in deployments:
        key = (d["environment"], branch(d))
        if key not in last or when(d) > when(last[key]):
            last[key] = d
    return {d["id"] for d in last.values()}


def to_delete(deployments, live_id, now, days=KEEP_DAYS):
    if not live_id or live_id not in {d["id"] for d in deployments}:
        raise SystemExit("the version served by sainhe.com is not in the list: nothing is deleted")
    limit = now - timedelta(days=days)
    return sorted((d for d in deployments if d["id"] != live_id and when(d) < limit), key=when)


def call(path, method="GET"):
    url = API.format(account=os.environ["CF_ACCOUNT_ID"]) + path
    request = urllib.request.Request(url, method=method, headers={"Authorization": "Bearer " + os.environ["CF_API_TOKEN"]})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                return json.load(answer)
        except urllib.error.HTTPError as error:
            if error.code != 429 and error.code < 500:
                raise
            if attempt == 3:
                raise
        time.sleep(20 * (attempt + 1))


def read_all():
    found, page = {}, 1
    while True:
        answer = call(f"/deployments?page={page}&per_page={PER_PAGE}")
        found.update({d["id"]: d for d in answer["result"]})
        if len(answer["result"]) < PER_PAGE:
            return list(found.values())
        page += 1


def why(error):
    try:
        return "; ".join(f"{e.get('code')} {e.get('message')}" for e in json.load(error)["errors"])
    except Exception:
        return f"HTTP {error.code}"


def main(delete):
    live_id = (call("")["result"].get("canonical_deployment") or {}).get("id")
    deployments = read_all()
    old, newest = to_delete(deployments, live_id, datetime.now(timezone.utc)), newest_of_branches(deployments)
    print(f"{len(deployments)} versions kept by Cloudflare, from {min(map(when, deployments)):%Y-%m-%d} to {max(map(when, deployments)):%Y-%m-%d}")
    print(f"{len(old)} older than {KEEP_DAYS} days" + (f", from {when(old[0]):%Y-%m-%d} to {when(old[-1]):%Y-%m-%d}" if old else ""))
    for (env, name), n in sorted(Counter((d["environment"], branch(d)) for d in old).items()):
        print(f"  {env} · {name}: {n}")
    if not delete:
        print("list only: nothing was deleted")
        return 0
    gone, failed = 0, 0
    for d in old:
        try:
            call(f"/deployments/{d['id']}?force=true", "DELETE")
            gone += 1
        except urllib.error.HTTPError as error:
            last = d["id"] in newest
            failed += not last
            print(f"  not deleted: {d['environment']} · {branch(d)}, {when(d):%Y-%m-%d}{', last of its branch' if last else ''}: {why(error)}")
        time.sleep(0.3)      # Cloudflare allows 1,200 requests in five minutes
    print(f"{gone} versions deleted, {len(old) - gone} left")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main("--delete" in sys.argv[1:]))

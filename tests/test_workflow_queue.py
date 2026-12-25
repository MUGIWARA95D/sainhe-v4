"""A waiting price fetch must never be cancelled by another job (run 50201424229, 18 Dec 2026).

GitHub keeps ONE waiting job per concurrency group by default: a newer one cancels it. `queue: max` keeps up to 100
(docs.github.com, "Control workflow concurrency"). Every job of the group must say it, or that job still cancels.
No dependency: a small simulation of GitHub's rule is replayed on the groups read in the workflow.
    python tests/test_workflow_queue.py [workflow file]"""
import re, sys
from pathlib import Path

FILE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / ".github/workflows/sainhe.yml"
text = FILE.read_text(encoding="utf-8")
jobs = dict(re.findall(r"^  ([a-z_]+):\n((?:(?:    .*|\s*)\n)+)", text.split("\njobs:\n", 1)[1] + "\n", re.M))
bad = 0


def ok(name, cond, info=""):
    global bad
    bad += not cond
    print(("ok   " if cond else "FAIL ") + name + (f" - {info}" if info and not cond else ""))


def rule(body):
    m = re.search(r"^    concurrency:\n((?:      .*\n)+)", body, re.M)
    return dict(re.findall(r"^      ([a-z-]+): *(.+?) *(?:#.*)?$", m[1], re.M)) if m else {}


def survivors(arrivals):
    """GitHub's rule: one runs, the rest wait; an arrival whose queue is `single` cancels whoever waits."""
    waiting = []
    for name in arrivals[1:]:
        if rules[name].get("queue", "single") != "max":
            waiting = []
        waiting.append(name)
    return arrivals[:1] + waiting


rules = {k: rule(v) for k, v in jobs.items()}
db = {k for k, r in rules.items() if "sainhe-db" in r.get("group", "")}
writers = {k for k, v in jobs.items() if "gdrive_sync.py upload" in v}
ok("the four jobs that write the database are found", writers == {"deploy", "news", "fx", "pipeline"}, sorted(writers))
ok("they never run together: one group", writers <= db, sorted(writers - db))
for a in sorted(db):
    ok(f"{a}: arriving after a waiting price fetch, it does not cancel it", "pipeline" in survivors(["news", "pipeline", a]))
    ok(f"{a}: never stops the job that is running", rules[a].get("cancel-in-progress") == "false")
ok("a price fetch does not cancel waiting news or FX either", survivors(["deploy", "news", "fx", "pipeline"]) == ["deploy", "news", "fx", "pipeline"])
upload_if = re.search(r"- name: Upload DB to Google Drive\n        if: \|\n((?:          .*\n)+)", jobs["deploy"])
ok("a push replaces the database from dev only, never from preview or night", upload_if and "github.ref == 'refs/heads/dev' && (" in upload_if[1], upload_if and upload_if[1].split("\n")[0].strip())
# The same render was published twice, « dev » then « main », from 22 Nov to 26 Dec 2026: twice the versions to erase on Cloudflare.
for k in sorted(writers):
    pages = re.findall(r"command: pages deploy output .*--branch=(\S+)", jobs[k])
    ok(f"{k}: publishes sainhe.com once, and nothing else on Pages", pages == ["main"], pages)
    ok(f"{k}: renders the page once, before it is saved and published", jobs[k].count("run: python render_html.py") == 1 and jobs[k].index("render_html.py") < jobs[k].index("gdrive_sync.py upload") < jobs[k].index("pages deploy output"))
sys.exit(1 if bad else 0)

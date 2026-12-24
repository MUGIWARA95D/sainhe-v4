"""The news are read about every two hours, whatever GitHub skips: the check of sainhe.yml, run on invented runs.   python tests/test_news_due.py"""
import os, re, subprocess, sys, tempfile, textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path

text = (Path(__file__).resolve().parent.parent / ".github/workflows/sainhe.yml").read_text(encoding="utf-8")
code = textwrap.dedent(re.search(r"  news_due:\n.*?<<'PY'\n(.*?)\n          PY\n", text, re.S)[1])
bad = 0


def due(jobs: list[str], event="schedule") -> str:
    """jobs: one line « status conclusion end » per run, as the GitHub API gives it."""
    with tempfile.TemporaryDirectory() as d:
        gh, out = Path(d) / "gh", Path(d) / "out"
        lines = "\n".join(f"  */runs/{i}/jobs) echo '{j}';;" for i, j in enumerate(jobs, 1))
        gh.write_text(f"#!/bin/sh\ncase \"$2\" in\n  *sainhe.yml/runs*) printf '%s\\n' {' '.join(map(str, range(1, len(jobs) + 1)))} 99;;\n{lines}\nesac\n"); gh.chmod(0o755)
        subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, env={**os.environ, "PATH": f"{d}:{os.environ['PATH']}", "GITHUB_OUTPUT": str(out), "RUNS": "repos/x/actions", "EVENT": event, "SELF": "99"})
        return out.read_text().strip()


def check(what, got, want):
    global bad
    ok = got == want; bad += not ok
    print("✓" if ok else "✗", what, "" if ok else f"got {got!r}, want {want!r}")


ago = lambda m: (datetime.now(timezone.utc) - timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ")
check("no reading in the last hours: due", due([]), "due=true")
check("read 30 minutes ago: not again", due([f"completed success {ago(30)}"]), "due=false")
check("read two hours ago: due", due([f"completed success {ago(120)}"]), "due=true")
check("the last one failed: due at once", due([f"completed failure {ago(20)}"]), "due=true")
check("one skipped as too early does not count as a reading", due([f"completed skipped {ago(5)}", f"completed success {ago(130)}"]), "due=true")
check("one is waiting for the database: not a second one", due(["queued  "]), "due=false")
check("asked by hand: always", due([f"completed success {ago(3)}"], "workflow_dispatch"), "due=true")
check("the schedule and the condition of the job name the same hours", len(re.findall(r"3,23,43 \* \* \* \*", text)), 2)
sys.exit(1 if bad else 0)

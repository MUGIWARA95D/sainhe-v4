"""Security check of the code with Semgrep Community Edition (code) and Trivy (packages, keys, settings).

    python .github/security/scan.py FOLDER [FOLDER ...]          counts only: the logs of a public repository are public
    python .github/security/scan.py --show FOLDER [FOLDER ...]   the findings themselves: on a private machine only

It changes nothing. A finding already read and judged harmless is in known.json, with the reason. Its key holds the text of the line and
not its number: moving a line changes nothing, changing it asks for a new reading.
"""
import hashlib, json, os, re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
RULES = ("p/default", "p/security-audit", "p/secrets", "p/python", "p/javascript", "p/xss", "p/github-actions")
SCRIPT = re.compile(r"<script(?![^>]*json)[^>]*>(.*?)</script>", re.S)
JINJA = re.compile(r"\{%.*?%\}|\{#.*?#\}", re.S)


def key(*parts) -> str:
    return " | ".join(str(p) for p in parts)


def run(cmd: list, out: Path, **kw) -> dict:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600, **kw)
    if r.returncode or not out.exists():
        raise SystemExit(f"::error::{Path(cmd[0]).name} did not run (code {r.returncode})")
    return json.loads(out.read_text("utf-8"))


def page_scripts(root: Path, to: Path):
    """The JavaScript written inside the pages: Semgrep does not read it in an HTML file."""
    for p in sorted((root / "templates").rglob("*.html")):
        text = p.read_text("utf-8")
        parts = SCRIPT.findall(text) if "<script" in text else [text] if "_js" in p.name else []
        code = re.sub(r"\{\{.*?\}\}", "0", JINJA.sub("", "\n;\n".join(parts)), flags=re.S)
        if code.strip():
            f = to / (p.relative_to(root).as_posix() + ".js")
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(code, "utf-8")


def semgrep(root: Path, tmp: Path) -> set:
    env = os.environ | {"SEMGREP_SEND_METRICS": "off", "SEMGREP_ENABLE_VERSION_CHECK": "0"}
    found, seen = set(), 0
    pages = tmp / "pages"
    pages.mkdir()
    page_scripts(root, pages)
    for n, folder in enumerate((root, pages)):
        out = tmp / f"semgrep{n}.json"
        d = run(["semgrep", "scan", "--metrics=off", "--quiet", "--no-git-ignore", *(a for r in RULES for a in ("--config", r)), "--json", "-o", str(out), "."],
                out, cwd=folder, env=env)
        seen += len(d["paths"]["scanned"])
        for x in d["results"]:
            line = (folder / x["path"]).read_text("utf-8", "replace").splitlines()[x["start"]["line"] - 1]
            found.add(key("semgrep", x["check_id"].split(".")[-1], x["path"], hashlib.sha256(line.strip().encode()).hexdigest()[:12]))
    if seen < 50:
        raise SystemExit(f"::error::Semgrep read {seen} files only")
    return found


def trivy(root: Path, tmp: Path) -> set:
    out = tmp / "trivy.json"
    d = run([os.environ.get("TRIVY", "trivy"), "fs", "--scanners", "vuln,secret,misconfig", "--format", "json", "-o", str(out), "."],
            out, cwd=root, env=os.environ | {"TRIVY_DISABLE_TELEMETRY": "true", "TRIVY_SKIP_VERSION_CHECK": "true"})
    found, files = set(), 0
    for r in d.get("Results") or []:
        files += r.get("Class") == "lang-pkgs"
        found |= {key("trivy", v["VulnerabilityID"], r["Target"], f"{v['PkgName']} {v['InstalledVersion']}") for v in r.get("Vulnerabilities") or []}
        found |= {key("trivy", s["RuleID"], r["Target"], s["StartLine"]) for s in r.get("Secrets") or []}
        found |= {key("trivy", m["ID"], r["Target"], m.get("CauseMetadata", {}).get("StartLine", 0)) for m in r.get("Misconfigurations") or []}
    if not files:
        raise SystemExit("::error::Trivy read no list of packages")
    return found


def main(args: list) -> int:
    show = "--show" in args
    known = {k for g in json.loads((HERE / "known.json").read_text("utf-8")) for k in g["findings"]}
    new = set()
    for folder in (Path(a).resolve() for a in args if a != "--show"):
        with tempfile.TemporaryDirectory() as t:
            found = semgrep(folder, Path(t)) | trivy(folder, Path(t))
        print(f"{folder.name}: {len(found)} findings, {len(found - known)} to read")
        new |= found - known
    if show:
        print(*sorted(new), sep="\n")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"new={len(new)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

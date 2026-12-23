"""Every figure published as N/D says why, in English, in a sentence.   PYTHONPATH=. python tests/test_missing_reasons.py

Owner, 23 Dec 2026: « I prefer an empty value to a false one; find why the values are missing ». An N/D without its reason
is a hole nobody looks into: KAP.IL said « inputs manquants » without naming the input, the CAPE and the emerging P/E said nothing."""
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "sainhe_backend")]
import facts
import schema

FRENCH = re.compile(r"[éèêàâçùœîô]|\b(?:le|la|les|des|du|une|est|pas|sur|dans|avec|pour|aux|sans|manquants?|donn[ée]es|insuffisantes|moins|indisponibles?|exercice)\b", re.I)
GENERIC = {"n/d", "n/a", "na", "none", "null", "unknown", "error", "missing", "unavailable", "not available", "no data", "missing inputs", "missing data", "insufficient data", "not applicable"}
fails = n = 0


def check(name, bad):
    global fails, n
    n += 1; fails += bool(bad)
    print("✓" if not bad else "✗", name, "" if not bad else f"→ {len(bad)}: " + " | ".join(map(str, bad[:6])))


def wrong(reason):
    """What is wrong with a reason, or None."""
    if not isinstance(reason, str) or not reason.strip(): return "no reason"
    t = re.sub(r"^N/D\s*[—:-]?\s*", "", reason.strip()).strip(" .")
    if t.lower() in GENERIC or len(t.split()) < 5: return f"generic: « {reason} »"
    if FRENCH.search(t): return f"French: « {reason} »"
    return None


def holes(o, path=""):
    """(path, note of its own block) of every figure left empty: 'N/D' or null."""
    if isinstance(o, dict):
        if o.get("value", "x") in (None, "N/D") and o.get("note"): yield path, o["note"]; return
        for k, v in o.items():
            if k != "missing_reasons": yield from holes(v, f"{path}.{k}" if path else k)
    elif isinstance(o, list):
        for v in o: yield from holes(v, path + "[]")
    elif o is None or isinstance(o, str) and o.strip().upper() == "N/D": yield path, None


def unexplained(o, who):
    r = o.get("missing_reasons") or {}
    return [f"{who} {p}: {w}" for p, note in holes(o) for w in [wrong(note or r.get(p))] if w]


# the check itself sees the faults it was written for
check("a known fault is seen: KAP.IL, « inputs manquants »", [] if wrong("inputs manquants") else ["not seen"])
check("a generic word is not a reason", [x for x in ("N/D", "not available", "Missing inputs.", "", None) if not wrong(x)])
check("an N/D without reason is seen", [] if unexplained({"a": {"b": "N/D"}}, "X") else ["not seen"])
check("a sentence in English passes", [x for x in ["The accounts of fiscal year 2025 give no accounts payable."] if wrong(x)])

R = {p.name[:-12]: json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "data/stock").glob("*_report.json")) if not p.name.startswith(("portfolio", "quality"))}
vmap = json.loads((ROOT / "data/stock/valuation_map.json").read_text(encoding="utf-8"))
check(f"company reports ({len(R)})", [x for t, r in R.items() for x in unexplained(r, t)])
check(f"valuation map ({len(vmap['rows'])} rows)", [x for r in vmap["rows"] for x in unexplained(r, r["ticker"])])
notes = lambda o: ([o["note"]] if isinstance(o.get("note"), str) else []) + [x for v in o.values() for x in notes(v)] if isinstance(o, dict) else [x for v in o for x in notes(v)] if isinstance(o, list) else []
check("no note of a company report in French", sorted({x for r in R.values() for x in notes(r) if FRENCH.search(x)}))
check("the cost-of-capital mode shown on the page is in English", sorted({m for r in R.values() for m in [r["drill_down"]["wacc_detail"]["mode"]] if m != "complet" and FRENCH.search(m)}))

# the engine writes the same reasons as the stored files, so the weekly run does not lose them
from output import missing
def redo(r):
    x = json.loads(json.dumps(r)); x.pop("missing_reasons", None); missing.annotate(x); return x.get("missing_reasons")
check("the engine gives the stored reasons again", [t for t, r in R.items() if redo(r) != r.get("missing_reasons")])
got = json.loads(json.dumps(vmap))
for r in got["rows"]: r.pop("missing_reasons", None)
missing.annotate_map(got, list(R.values()))
check("same for the map", [a["ticker"] for a, b in zip(got["rows"], vmap["rows"]) if a.get("missing_reasons") != b.get("missing_reasons")])

# the facts read by the API, the MCP server and the fact sheets
with tempfile.TemporaryDirectory() as d:
    from render_html import _build_macro_dataset
    ds = _build_macro_dataset({"ts": "2026-12-23T00:00:00Z", "liq": {}}, "2026-12-23T00:00:00Z")
    check("macro.json: every empty indicator", [f"{k}: {w}" for k, m in ds["data"].items() for w in [wrong(m.get("reason"))] if w])
    (Path(d) / "macro.json").write_text(json.dumps(ds), encoding="utf-8")
    out = facts.market_facts(facts.Registry(), Path(d), [], None)
    empty = [f for g in out.values() for f in g if f["value"] is None]
    check(f"market facts, every source silent ({len(empty)})", [f"{f['id']}: {w}" for f in empty for w in [wrong(f.get("note"))] if w] + ([] if len(empty) >= len(schema.MACRO_METRICS) else ["not all tried"]))
html = (ROOT / "templates/partials/boxes/box_01_macro.html").read_text(encoding="utf-8")
rows = re.findall(r'\{ label:"([^"]+)",\s*val: null,(.*)', html)
check(f"Dashboard, regional cards: the {len(rows)} figures that never exist say why", [f"{a}: {w}" for a, x in rows for w in [wrong((re.search(r'why:"([^"]+)"', x) or [None, None])[1])] if w] + ([] if rows else ["none found"]))
_, files = facts.company_facts(facts.Registry(), ROOT / "data", vmap, {})
empty = [(t, f) for t, c in files.items() for f in c["facts"] if f["value"] is None]
check(f"company facts left empty ({len(empty)})", [f"{t} {f['id']}: {w}" for t, f in empty for w in [wrong(f.get("note"))] if w])
print(f"missing reasons: {n - fails}/{n}"); sys.exit(1 if fails else 0)

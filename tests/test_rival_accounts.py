"""Accounts of the direct rivals (sainhe_backend/rivals.py, data/stock/rivals/).   PYTHONPATH=. python tests/test_rival_accounts.py

Each rival has a report or a written reason; no empty value without its cause; the companies of SAINHE, their map and their lists
never change because of a rival; one currency per set of accounts. No network: the engine is replaced by made-up reports."""
import ast, hashlib, json, os, re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["SAINHE_RF_LIVE"] = "0"
sys.path.insert(0, str(ROOT / "sainhe_backend"))
import config, pipeline, rivals                                          # noqa: E402
from edgar.xbrl_parser import parse_companyfacts                         # noqa: E402
from output import report_builder                                        # noqa: E402

STOCK = ROOT / "data" / "stock"
fails = 0
num = rivals.num


def check(name, bad=None):
    global fails
    fails += bool(bad)
    print("✓" if not bad else "✗", name, "" if not bad else f"→ {bad[:12] if isinstance(bad, list) else bad}")


def digest(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob("*.json"))}


def no_silent_hole(row):
    """fields of the row that are empty without a cause in plain English"""
    why, bad = row["reasons"], []
    for f in rivals.FIELDS:
        empty = row["sgr_status"] != "ok" if f == "sgr" else row.get(f) in (None, "N/D")
        if empty and not why.get(f):
            bad.append(f"{row['ticker']}.{f}")
    bad += [f"{row['ticker']}.roic {y}" for y, v in row["roic_by_year"].items() if num(v) is None and not (why.get("roic_by_year") or {}).get(y)]
    bad += [f"{row['ticker']}.accounts.{f}" for f in rivals.ACCOUNTS if num(row["accounts"].get(f)) is None and not why.get(f"accounts.{f}")]
    texts = [t for v in why.values() for t in (v.values() if isinstance(v, dict) else [v])]
    return bad + [f"{row['ticker']}: « {t} »" for t in texts if t == "could not be computed" or re.search(r"[éèàçù]|None", str(t))]


# ---- the lists
site = ast.parse((ROOT / "config.py").read_text(encoding="utf-8"))
val = lambda n: next(ast.literal_eval(x.value) for x in site.body if isinstance(x, ast.Assign) and getattr(x.targets[0], "id", "") == n)
ours, R = set(config.COVERAGE_TICKERS), config.RIVAL_TICKERS
expected = {v[0] for v in val("COMPETITORS").values() if v} - ours - {"IAU", "ETH-USD"}      # a fund and a crypto-asset have no accounts
check("the list is the rivals of COMPETITORS that have accounts", sorted(expected ^ set(R)))
check("each rival has one route only", sorted(t for t in R if R.count(t) > 1))
check("28 companies in the coverage, no rival among them", [len(ours)] * (len(ours) != 28) + sorted(ours & set(R)))
check("no rival in the watchlist or in the portfolio lists", sorted(set(R) & (set(config.PORTFOLIO_TICKERS) | set(config.EDGAR_TICKERS) | set(config.ADR_TICKERS))))

# ---- the published files
vm = json.loads((STOCK / "valuation_map.json").read_text(encoding="utf-8"))
check("no rival in valuation_map.json", sorted({r["ticker"] for r in vm["rows"]} & set(R)))
check("no rival report beside the companies", sorted(t for t in R if (STOCK / f"{t}_report.json").exists()))
changed = subprocess.run(["git", "status", "--porcelain", "--", "data/stock"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
if not os.environ.get("CI"):
    check("the files of the companies are byte-identical to the last commit", [x for x in changed if "data/stock/rivals/" not in x])
m = json.loads((STOCK / "rivals" / rivals.MAP_NAME).read_text(encoding="utf-8"))
rows = {r["ticker"]: r for r in m["rows"]}
check("one row per rival", sorted(set(R) ^ set(rows)))
check("each rival has a report or a written reason", [t for t in R if not (STOCK / "rivals" / f"{t}_report.json").exists() and not (rows[t]["status"] == "not read" and rows[t]["status_note"])])
check("no empty value without its cause", [b for r in rows.values() for b in no_silent_hole(r)])
check("an estimated range is nowhere", [p.name for p in (STOCK / "rivals").glob("*.json") if "confidence_range" in p.read_text(encoding="utf-8").lower()])
bad = []
for t, r in rows.items():
    p = STOCK / "rivals" / f"{t}_report.json"
    if not p.exists():
        continue
    d = json.loads(p.read_text(encoding="utf-8"))
    units = {str(s.get("unit") or "").split("/")[0] for s in d["drill_down"]["source_map_per_tag"].values()} - {"", "shares", "pure"}
    if units != {r["currency"]} or r["rf_currency"] != r["currency"] or d["meta"]["reporting_currency"] != r["currency"]:
        bad.append(f"{t}: units {units}, row {r['currency']}, rate {r['rf_currency']}")
    a, L = d["meta"], d["meta"]["listing_currency"]
    if ("GBP" if L in ("GBp", "GBX") else L) == r["currency"] and num(r["price"]) is not None:
        want = a["price_listing"] * (0.01 if L in ("GBp", "GBX") else 1) / a["adr_ratio"]
        if abs(r["price"] / want - 1) > 1e-6:
            bad.append(f"{t}: price {r['price']} against {want}")
    if not r["source"].startswith("Yahoo") and not r["filing_url"]:
        bad.append(f"{t}: no address of the filing")
check("one currency per set of accounts, the rate and the price in it", bad)

# ---- the engine, without network
def made_up(ticker):
    """a report of the engine on made-up accounts"""
    from tests.fixtures.testco import testco_companyfacts
    if ticker == "AMD":
        raise RuntimeError("EDGAR_CONTACT_EMAIL manquant : …")
    if ticker == "BA.L":
        raise TimeoutError("slow")
    cd = parse_companyfacts(ticker, 1, testco_companyfacts())
    if ticker == "PEP":
        cd.series.pop("capex")
    r = report_builder.build_report(cd, price=None if ticker == "CVX" else 10.0, yf_info={}, edgar_meta={}, currency="USD")
    r["meta"] = {"source": "SEC EDGAR 10-K", "listing_currency": "USD", "reporting_currency": "USD", "price_listing": None if ticker == "CVX" else 10.0,
                 "price_in_reporting_currency": None if ticker == "CVX" else 10.0, "fiscal_year_end": "2023-12-31", "adr_ratio": 1.0}
    return r


before = digest(STOCK)
with tempfile.TemporaryDirectory() as d:
    old = {**made_up("BA"), "ticker": "BA.L", "as_of": "2026-01-02"}
    report_builder.save(old, os.path.join(d, "BA.L_report.json"))
    w = {r["ticker"]: r for r in rivals.run(["AMD", "BA.L", "PEP", "CVX", "MP"], read=made_up, out_dir=d)["rows"]}
    check("a rival that fails is named with its cause, the others go on", [t for t in ("PEP", "CVX", "MP") if w[t]["status"] != "ok"] + [w["AMD"]["status_note"]] * ("contact address" not in w["AMD"]["status_note"]))
    check("a rival that fails keeps its last report and says its date", None if w["BA.L"]["status"] == "kept" and "2026-01-02" in w["BA.L"]["status_note"] and num(w["BA.L"]["wacc"]) else str(w["BA.L"]["status_note"]))
    check("a rival without a report has no figure", [f for f in rivals.FIELDS if w["AMD"][f] != "N/D"])
    check("the cause names the missing line", None if "capital expenditure" in w["PEP"]["reasons"]["implied_growth"] else w["PEP"]["reasons"])
    check("a missing price is said to be the price", None if "price" in w["CVX"]["reasons"]["implied_growth"] else w["CVX"]["reasons"])
    check("no empty value without its cause (made-up accounts)", [b for r in w.values() for b in no_silent_hole(r)])
    late = rivals.run(["MP"], read=made_up, out_dir=d, budget=-1)["rows"]
    check("over time: the rival is not started and says so", None if "time" in (next(r for r in late if r["ticker"] == "MP")["status_note"] or "") else "no note")
gap = {"field": "total_debt", "status": "gap", "fiscal_end": "2025-12-27", "xbrl": 4096.0, "second_value": 3222.0, "gap_pct": 27.1}
r = {**made_up("MP"), "rival_checks": [gap]}
base = report_builder.build_valuation_map([json.loads(json.dumps(r, default=str))])["rows"][0]
row = rivals.full_row(json.loads(json.dumps(base)), json.loads(json.dumps(r, default=str)), {"name": "x", "rival_of": []})
check("two sources disagree on the debt: what is built on it is empty, both numbers are given", None if row["implied_growth"] == row["epv_per_share"] == row["accounts"]["net_debt"] == "N/D"
      and "4,096" in row["reasons"]["implied_growth"] and "3,222" in row["reasons"]["implied_growth"] and row["rdcf"] == {} and num(row["accounts"]["revenue"]) and not no_silent_hole(row) else [row["implied_growth"], row["reasons"]])
check("the run of the rivals wrote nothing beside the companies", sorted(set(before.items()) ^ set(digest(STOCK).items())))

calls = []
real, config_budget = subprocess.run, config.RIVAL_TIME_BUDGET_S
subprocess.run = lambda *a, **k: (calls.append(k.get("timeout")), (_ for _ in ()).throw(subprocess.TimeoutExpired("x", 1)))[1]
try:
    check("a hanging rival is cut and never stops the job", None if pipeline.run_rivals() is None and calls == [config_budget * 1.5] else calls or ["not called"])
finally:
    subprocess.run = real

fact = lambda v, unit="CAD": {"units": {unit: [{"val": v, "start": "2025-01-01", "end": "2025-12-31", "form": "40-F", "accn": "0001"}]}}
FACTS_40F = {"facts": {"ifrs-full": {"Revenue": fact(3000), "ProfitLoss": fact(300)}}}
at = lambda v: {"units": {"USD": [{"val": v, "end": "2025-12-27", "form": "10-K", "accn": "0001"}]}}
amd = parse_companyfacts("AMD", 1, {"facts": {"us-gaap": {"ShortTermBorrowings": at(874), "LongTermDebtCurrent": at(874), "LongTermDebtNoncurrent": at(2348)}}})
check("one debt filed under two tags is counted once (AMD 2025: 3,222 in all)", None if amd.value("st_debt") + amd.value("lt_debt") == 3222 else amd.value("st_debt"))
from compute import metrics                                              # noqa: E402
bare = parse_companyfacts("RR.L", 1, {"facts": {"us-gaap": {"Revenues": at(10), "CashAndCashEquivalentsAtCarryingValue": at(6)}}})
bare.unread_debt = pipeline._unread_debt(bare, "RR.L")
check("a debt that was not found is unknown, not zero", None if metrics.net_debt(bare, 2025) is None and pipeline._unread_debt(bare, "KO") == () else metrics.net_debt(bare, 2025))
cd = parse_companyfacts("CCJ", 1, FACTS_40F, forms=("40-F",))
check("a 40-F in IFRS is read, in the currency of the accounts", None if cd.value("revenue") == 3000 and cd.reporting_currency() == "CAD" else {k: cd.value(k) for k in cd.series})

print("\n" + ("ALL GOOD" if not fails else f"{fails} FAILED"))
sys.exit(1 if fails else 0)

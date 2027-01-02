"""Accounts of the direct rivals: the same engine as the companies of SAINHE, in separate files.

    python rivals.py [TICKER ...]          every rival of config.RIVAL_TICKERS by default
    pipeline.py --coverage                 runs this file after its own companies, in a process of its own

Writes data/stock/rivals/<TICKER>_report.json (same shape as the other reports) and data/stock/rivals/rivals_map.json: one row per
rival with the fields of valuation_map.json, the accounts behind them, and « reasons »: why each empty value is empty.
A value that no filing gives stays « N/D ». Nothing here is estimated, and nothing here writes outside data/stock/rivals/.
A rival that cannot be read today keeps its last report, with its date and the cause; the others go on.
"""
from __future__ import annotations
import ast, datetime, json, logging, os, sys, time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, coherence  # noqa: E402
from output import report_builder  # noqa: E402

log = logging.getLogger("sainhe.rivals")
ND = "N/D"
MAP_NAME = "rivals_map.json"
# What each series is called on the site
LABEL = {"revenue": "revenue", "ebit": "operating income", "dep_amort": "depreciation and amortisation", "ocf": "operating cash flow",
         "capex": "capital expenditure", "tax_expense": "income tax", "pretax_income": "pre-tax income", "equity": "shareholders' equity",
         "cash": "cash", "lt_debt": "long-term debt", "st_debt": "short-term debt", "net_income": "net income", "shares_diluted": "diluted shares",
         "total_assets": "total assets", "ar": "receivables", "inventory": "inventories", "ap": "payables", "interest_expense": "interest expense"}
NM_REASON = {"negative_net_reinvestment": "not meaningful: the capital it uses shrank instead of growing",
             "reinvestment_exceeds_nopat": "not meaningful: it put more into the business than its operations earned after tax",
             "invested_capital_near_zero": "not meaningful: it uses almost no capital to measure it on"}
# The rows of the comparison table, as fields of the map
FIELDS = ("price", "implied_growth", "implied_minus_risk_free", "sgr", "implied_minus_sustainable_pts", "roic_years_above_wacc",
          "epv_per_share", "epv_vs_price_pct", "no_growth_multiple", "wacc", "rf", "fiscal_year_end")
ACCOUNTS = ("revenue", "net_income", "operating_margin", "net_margin", "total_debt", "cash", "net_debt", "net_debt_ebitda", "equity")

# Figures built on a field of the accounts: held back when the filing and the second source disagree on it
CASHFLOW = ("implied_growth", "implied_minus_risk_free", "implied_minus_sustainable_pts")
RETURNS = ("sgr", "implied_minus_sustainable_pts", "roic_years_above_wacc", "roic_by_year")
DEBT = CASHFLOW + RETURNS + ("epv_per_share", "epv_vs_price_pct", "accounts.net_debt", "accounts.net_debt_ebitda")
BUILT_ON = {"revenue": ("accounts.revenue", "accounts.operating_margin", "accounts.net_margin"), "net_income": ("accounts.net_income", "accounts.net_margin"),
            "cash": DEBT + ("accounts.cash",), "total_debt": DEBT + ("wacc", "no_growth_multiple", "accounts.total_debt"), "total_assets": RETURNS}


def num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def direct_rivals() -> dict[str, dict]:
    """rival → {name, rival_of} read in COMPETITORS of the site's own config.py (never copied here)."""
    tree = ast.parse((Path(__file__).resolve().parent.parent / "config.py").read_text(encoding="utf-8"))
    table = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "COMPETITORS")
    out: dict[str, dict] = {}
    for company, v in table.items():
        if v:
            out.setdefault(v[0], {"name": v[1], "rival_of": []})["rival_of"].append(company)
    return out


def failure_text(e: Exception) -> str:
    """The error of a run in plain English."""
    if "EDGAR_CONTACT_EMAIL" in str(e):
        return "its SEC filing has not been read yet: the SEC only serves a program that gives a contact address, and this run had none"
    return f"its accounts could not be read ({type(e).__name__})"


# ------------------------------------------------------------------ why a value is empty
def _missing(report: dict, names, year) -> list[str]:
    st = report["drill_down"].get("three_statement_10y") or {}
    return [n for n in names if num((st.get(n) or {}).get(str(year))) is None]


def _why(report: dict, names, year, notes: dict) -> str | None:
    """Cause of the series missing for this fiscal year: the one checked in the filing (config.RIVAL_GAPS) or the plain fact."""
    miss = _missing(report, names, year)
    if not miss:
        return None
    known = [notes[n] for n in miss if n in notes]
    down = report["meta"].get("esef_unreachable") or {}
    silent = [LABEL.get(n, n) for n in miss if n not in notes and n in down.get("lines", ())]
    if silent:
        known.append(f"{' and '.join(silent)} could not be read: on {down['on']} the filings repository (filings.xbrl.org) did not answer for the last annual report")
    plain = [LABEL.get(n, n) for n in miss if n not in notes and n not in down.get("lines", ())]
    src = "in the statements published by Yahoo Finance" if "Yahoo" in str(report["meta"].get("source")) else "in the tagged part of the report"
    return "; ".join(dict.fromkeys(known + ([f"{' and '.join(plain)} not found {src} for fiscal {year}"] if plain else [])))


def _net_debt_why(report: dict, year, notes: dict) -> str:
    det = report["drill_down"].get("net_debt_detail") or {}
    return _why(report, [n for n in ("lt_debt", "st_debt", "cash") if num(det.get(n)) is None], year, notes) or "net debt could not be computed"


def reasons(report: dict, row: dict, notes: dict | None = None) -> dict:
    """{field: why it is empty} for every « N/D » of the row (fields of the comparison table, accounts, each ROIC year)."""
    notes, out = notes or {}, {}
    fy, dd, a = report.get("fiscal_year"), report["drill_down"], report["bloc_A_verdict"]
    nd_why = _net_debt_why(report, fy, notes) if num((dd.get("net_debt_detail") or {}).get("net_debt")) is None else None
    mi = dd.get("minority_detail")
    mi_why = f"the share of the other owners of its subsidiaries, filed until {mi.get('last_filed_year')}, is not found for fiscal {fy}" if mi and num(mi.get("value")) is None else None
    tax_why = None
    if num((dd.get("tax_detail") or {}).get("rate")) is None:
        tax_why = _why(report, ("tax_expense", "pretax_income"), fy, notes) or "no usable tax rate: loss before tax, or tax outside the normal range, in every year read"
    price_why = None if num(row.get("price")) is not None else (
        "accounts older than a split or a demerger: the price is not comparable" if num(report["meta"].get("price_in_reporting_currency")) is not None
        else "no exchange rate between the price and the accounts today" if num(report["meta"].get("price_listing")) is not None
        else "no share price from Yahoo Finance today")
    void = a.get("SGR", {}).get("note", "") if isinstance(a.get("SGR"), dict) else ""
    split = "accounts older than a demerger or a similar operation" if "spin-off" in str(void) else None

    def put(field, *causes):
        out[field] = next((c for c in causes if c), "could not be computed")

    if num(row.get("price")) is None:
        put("price", price_why)
    if num(row.get("implied_growth")) is None:
        fcf_why = _why(report, ("ocf", "capex"), fy, notes)
        put("implied_growth", split, price_why, fcf_why, nd_why, mi_why, _why(report, ("shares_diluted",), fy, notes),
            "free cash flow after share-based pay is zero or negative, in the last year and in the middle of the last five: no growth rate can be read in the price")
    if num(row.get("implied_minus_risk_free")) is None:
        put("implied_minus_risk_free", out.get("implied_growth"), out.get("rf"))
    if row.get("sgr_status") != "ok":
        put("sgr", split, NM_REASON.get(row.get("sgr_nm_reason")), _why(report, ("capex", "dep_amort", "ebit"), fy, notes), tax_why, nd_why,
            None if _missing(report, ("ar",), fy) == [] or _missing(report, ("inventory",), fy) == [] or _missing(report, ("ap",), fy) == []
            else _why(report, ("ar", "inventory", "ap"), fy, notes),
            "the year before is not published in the same form: the change in working capital is unknown")
    if num(row.get("implied_minus_sustainable_pts")) is None:
        put("implied_minus_sustainable_pts", out.get("implied_growth"), out.get("sgr") and ("sustainable growth is " if out["sgr"].startswith("not meaningful") else "no sustainable growth: ") + out["sgr"])
    if num(row.get("epv_per_share")) is None:
        put("epv_per_share", split, _why(report, ("ebit",), fy, notes), tax_why, nd_why, mi_why, _why(report, ("shares_diluted",), fy, notes))
    if num(row.get("epv_vs_price_pct")) is None:
        put("epv_vs_price_pct", out.get("epv_per_share"), price_why)
    for f in ("wacc", "no_growth_multiple", "rf"):
        if num(row.get(f)) is None:
            put(f, "no risk-free rate today for the currency of the accounts")
    if row.get("fiscal_year_end") in (None, ND):
        put("fiscal_year_end", "the source gives no date of year end")
    years = {}
    for y, v in (row.get("roic_by_year") or {}).items():
        if num(v) is None:
            years[y] = (_why(report, ("ebit", "tax_expense", "pretax_income", "equity", "cash"), y, notes)
                        or _why(report, [n for n in ("lt_debt", "st_debt") if (dd["three_statement_10y"].get(n) or {})], y, notes)
                        or "no usable tax rate that year")
    if years:
        out["roic_by_year"] = years
    if row.get("roic_years_above_wacc") in (None, ND):
        nm = set(row.get("roic_nm_years") or [])
        put("roic_years_above_wacc", NM_REASON["invested_capital_near_zero"] if nm and nm >= {y for y, v in row["roic_by_year"].items() if num(v) is not None} else None,
            next(iter(years.values()), None), _why(report, ("ebit", "tax_expense", "pretax_income", "equity"), fy, notes), tax_why, nd_why,
            "no year of return on capital could be computed")
    acc, need = row.get("accounts") or {}, {"operating_margin": ("ebit", "revenue"), "net_margin": ("net_income", "revenue"),
                                            "net_debt_ebitda": ("ebit", "dep_amort")}
    for f in ACCOUNTS:
        if num(acc.get(f)) is None:
            out[f"accounts.{f}"] = (nd_why if f in ("total_debt", "net_debt") else None) or _why(report, need.get(f, (f,)), fy, notes) or nd_why \
                or "could not be computed"
    return out


# ------------------------------------------------------------------ the row of a rival
def debt_tags(report: dict) -> tuple[str, bool]:
    """(tags of the debt lines read, are the leases counted in them?)"""
    fy, src = report.get("fiscal_year"), report["drill_down"]["source_map_per_tag"]
    tags = " + ".join(str(src[n].get("xbrl_tag")) for n in ("lt_debt", "st_debt") if src.get(n) and src[n].get("fiscal_year") == fy)
    filed = "Yahoo" not in str(report["meta"].get("source"))
    return tags, "lease" in tags.lower() or (filed and report["ticker"] in config.RIVAL_LEASES_IN_DEBT)


def accounts(report: dict) -> dict:
    """Figures of the last fiscal year as filed, in the currency of the accounts, and the plain ratios between them."""
    fy, st, det = str(report.get("fiscal_year")), report["drill_down"]["three_statement_10y"], report["drill_down"]["net_debt_detail"]
    g = lambda n: num((st.get(n) or {}).get(fy))
    div = lambda x, y: round(x / y, 6) if None not in (x, y) and y else ND
    lt, sd = num(det.get("lt_debt")), num(det.get("st_debt"))
    v = {"revenue": g("revenue"), "net_income": g("net_income"), "operating_margin": div(g("ebit"), g("revenue")),
         "net_margin": div(g("net_income"), g("revenue")), "total_debt": lt + sd if None not in (lt, sd) else None, "cash": g("cash"),
         "net_debt": num(det.get("net_debt")), "net_debt_ebitda": num(report["bloc_E_health"].get("net_debt_ebitda")), "equity": g("equity")}
    return {**{k: ND if x is None else x for k, x in v.items()}, "leases_in_debt": debt_tags(report)[1] if None not in (lt, sd) else None}


def empty_row(ticker: str, who: dict, cause: str) -> dict:
    row = {"ticker": ticker, **who, "status": "not read", "status_note": cause, **{f: ND for f in FIELDS}, "sgr_status": ND, "sgr_nm_reason": None,
           "roic_by_year": {}, "roic_nm_years": [], "rf_currency": ND, "rf_proxy": False, "rdcf": {}, "epv_inputs": {}, "common_rate": ND,
           "flags": [], "n_flags": 0, "currency": ND, "source": ND, "stale_financials": False, "accounts": {**{f: ND for f in ACCOUNTS}, "leases_in_debt": None}, "checks": []}
    row["reasons"] = {**{f: cause for f in (*FIELDS, "roic_by_year", "source", "currency")}, **{f"accounts.{f}": cause for f in ACCOUNTS}}
    return row


def full_row(base: dict, report: dict, who: dict, notes: dict | None = None) -> dict:
    m = report["meta"]
    row = {k: v for k, v in base.items() if k not in ("prix", "ecart_pct", "consensus_median")}
    g, rf = num(row.get("implied_growth")), num(row.get("rf"))
    row.update(who, status="ok", status_note=None, as_of=report.get("as_of"), implied_minus_risk_free=round(g - rf, 6) if None not in (g, rf) else ND,
               price_listing=m.get("price_listing"), listing_currency=m.get("listing_currency"), price_date=m.get("price_date"),
               quote_ticker=m.get("quote_ticker"), adr_ratio=m.get("adr_ratio"), accounts=accounts(report), checks=report.get("rival_checks") or [],
               filing_url=((report["drill_down"].get("source_map_per_tag") or {}).get("revenue") or {}).get("edgar_filing_url") or None)
    row["reasons"] = reasons(report, row, notes)
    hold(row, config.RIVAL_GAPS_EXPLAINED.get(row["ticker"], {}))
    return row


def hold(row: dict, explained: dict) -> None:
    """A field on which two sources disagree by more than CROSS_CHECK_TOL, and nobody has looked why: the figures built on it are
    emptied, with both numbers in the cause. An empty value rather than a doubtful one."""
    for c in row["checks"]:
        f = c.get("field")
        if c.get("status") != "gap" or f not in BUILT_ON:
            continue
        if f in explained:
            c["explained"] = explained[f]
            continue
        why = (f"not shown, two sources disagree: {LABEL.get(f, f.replace('_', ' '))} is {c['xbrl']:,.0f} in the filing and {c['second_value']:,.0f} "
               f"at Yahoo Finance ({c['gap_pct']:g}% apart, year ended {c.get('fiscal_end')})")
        for t in BUILT_ON[f]:
            if t == "roic_by_year":
                years = {y: why for y, v in row[t].items() if num(v) is not None}
                row[t] = {y: ND for y in row[t]}
                row["reasons"][t] = {**(row["reasons"].get(t) or {}), **years}
            elif t.startswith("accounts."):
                row["accounts"][t[9:]] = ND
            else:
                row[t] = ND
            if t == "sgr":
                row["sgr_status"], row["sgr_nm_reason"], row["sgr_rr"] = ND, None, ND
            if t != "roic_by_year":
                row["reasons"][t] = why
        if set(BUILT_ON[f]) & {"implied_growth", "sgr"}:      # the page recomputes from these
            row.update(rdcf={}, epv_inputs={}, common_rate=ND)


def debt_check(report: dict, ticker: str, session) -> list[dict]:
    """Total debt of the filing against the balance sheet of Yahoo Finance, leases in or out as in the lines of the filing (the other
    fields are in quality_check.py). Accounts read at Yahoo because the last report is not indexed: same test on the last year that is."""
    import yfinance as yf
    end, dd = str(report["meta"].get("fiscal_year_end"))[:10], report["drill_down"]
    if "Yahoo" in str(report["meta"].get("source")):
        filed = dd.get("esef_debt") or {}
        if not filed:
            return []
        y = max(filed, key=int)
        total, tags, end = filed[y]["value"], filed[y]["tags"], y + end[4:]
        leases = "lease" in tags.lower() or ticker in config.RIVAL_LEASES_IN_DEBT
    else:
        lt, sd, (tags, leases) = num(dd["net_debt_detail"].get("lt_debt")), num(dd["net_debt_detail"].get("st_debt")), debt_tags(report)
        total = None if None in (lt, sd) else lt + sd
    if not total:
        return []
    b = yf.Ticker(ticker, session=session).balance_sheet
    days = lambda c: abs((datetime.date.fromisoformat(str(c)[:10]) - datetime.date.fromisoformat(end)).days)
    col = next((c for c in b.columns if days(c) <= 40), None)
    if col is None:
        return []
    get = lambda r: num(float(b.loc[r, col])) if r in b.index else None
    rows = ("Long Term Debt And Capital Lease Obligation", "Current Debt And Capital Lease Obligation") if leases else ("Long Term Debt", "Current Debt")
    vals = [get(r) for r in rows]
    if all(v is None for v in vals):
        return []
    other = sum(v or 0 for v in vals)
    gap = abs(total - other) / other if other else 1.0
    return [{"field": "total_debt", "fiscal_end": end, "xbrl": total, "xbrl_tag": tags, "second_source": "yfinance balance_sheet",
             "second_source_row": " + ".join(rows), "second_source_period": str(col)[:10], "second_value": other, "gap_pct": round(gap * 100, 2),
             "tolerance_pct": round(config.CROSS_CHECK_TOL * 100, 2), "status": "gap" if gap > config.CROSS_CHECK_TOL else "ok"}]


def checks(report: dict, ticker: str, session) -> list[dict]:
    """The audits of quality_check.py on one rival: second source (never Yahoo against Yahoo) and accounting identities."""
    import quality_check
    out = []
    if "Yahoo" in str(report["meta"].get("source")):
        out += coherence.esef_cross_check(report)
    else:
        issues, _, details = quality_check.cross_check(report, ticker, session)
        out += details + [i for i in issues if i["type"] == "cross_source_unavailable"]
    try:
        out += debt_check(report, ticker, session)
    except Exception as e:
        out.append({"type": "cross_source_unavailable", "detail": f"yfinance : {type(e).__name__}"})
    return out + [{**c, "field": c["check"]} for c in coherence.identity_checks(report)]


# ------------------------------------------------------------------ run
def _load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def run(tickers: list[str] | None = None, read=None, out_dir: str | None = None, budget: float | None = None) -> dict:
    """read(ticker) → report; the engine of pipeline.py by default (the tests give their own). Returns the map written."""
    out = Path(out_dir or config.RIVAL_DIR)
    out.mkdir(parents=True, exist_ok=True)
    t0, budget = time.time(), config.RIVAL_TIME_BUDGET_S if budget is None else budget
    who, wanted = direct_rivals(), tickers or config.RIVAL_TICKERS
    read = read or _engine(out)
    fresh, notes = {}, {}
    for t in wanted:
        if time.time() - t0 > budget:
            notes[t] = "the time given to the rivals was over before its turn"
            continue
        try:
            r = read(t)
            (r.get("bloc_A_verdict") or {}).pop("EPV_confidence_range", None)      # an estimated range: not in these files
            fresh[t] = r
        except Exception as e:
            log.error("RIVAL FAILED %s : %s", t, e)
            notes[t] = failure_text(e)
    path = lambda t: out / f"{t}_report.json"
    reports = {}
    for t in config.RIVAL_TICKERS:
        r = fresh.get(t) or _load(path(t))
        if r:
            reports[t] = json.loads(json.dumps(r, default=str))      # same keys (text) whether computed now or read back
    vmap = report_builder.build_valuation_map(list(reports.values()))
    report_builder.apply_universe_flags(list(reports.values()), vmap)
    for t in fresh:
        report_builder.save(reports[t], str(path(t)))
    base = {r["ticker"]: r for r in vmap["rows"]}
    rows = []
    for t in config.RIVAL_TICKERS:
        w = who.get(t, {"name": t, "rival_of": []})
        if t not in reports:
            rows.append(empty_row(t, w, notes.get(t, "its accounts have not been read yet")))
            continue
        row = full_row(base[t], reports[t], w, config.RIVAL_GAPS.get(t))
        if t in notes:
            row.update(status="kept", status_note=f"figures of {row['as_of']}: on {datetime.date.today().isoformat()}, {notes[t]}")
        rows.append(row)
    result = {"as_of": datetime.date.today().isoformat(), "schema_version": config.RIVAL_MAP_SCHEMA_VERSION,
              "note": ("Direct rivals of the companies of SAINHE, read with the same engine. Prices and per-share values in the currency of the "
                       "accounts (field currency), for one ordinary share. N/D = not published or not computable: the cause is in « reasons »."),
              "common_rate": vmap["common_rate"], "thresholds": vmap["thresholds"], "disclaimer": config.DISCLAIMER,
              "seconds": round(time.time() - t0), "rows": rows}
    report_builder.save(result, str(out / MAP_NAME))
    log.info("%s : %d rivals, %d read today, %d s", MAP_NAME, len(rows), len(fresh), result["seconds"])
    return result


def _engine(out: Path):
    """read(ticker) with the real sources: SEC, ESEF, Yahoo statements."""
    import pipeline
    from edgar.edgar_client import EdgarClient
    from esef.esef_client import EsefClient
    client, esef = EdgarClient(), EsefClient()

    def read(t):
        r = pipeline.run_ticker(client, t, esef, out_dir=str(out))
        r = json.loads(json.dumps(r, default=str))
        r["rival_checks"] = checks(r, t, pipeline._yf_session())
        return r
    return read


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(name)s %(levelname)s %(message)s")
    run(sys.argv[1:] or None)

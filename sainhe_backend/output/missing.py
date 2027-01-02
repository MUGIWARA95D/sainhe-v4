"""Why a figure is empty, in English, next to the figure (owner, 23 Dec 2026: an empty value rather than a false one, and its cause).

annotate(report) writes report["missing_reasons"] = {path of the empty figure: reason}; annotate_map does the same for each row
of the valuation map. The reason names the line that is absent from the accounts: it is read in the report itself, never guessed.
A figure left empty by a new path gets no invented sentence: it is logged, and tests/test_missing_reasons.py fails."""
from __future__ import annotations
import logging

log = logging.getLogger("sainhe.missing")

SPIN_OFF = ("The last annual report describes the company before its spin-off, today's price the company after it: the two cannot be "
            "compared. The value comes back with the first annual report filed after the spin-off.")
LINES = {"revenue": "revenue", "cogs": "cost of goods sold", "ar": "accounts receivable", "inventory": "inventory", "ap": "accounts payable",
         "current_assets": "total current assets", "current_liabilities": "total current liabilities", "lt_debt": "long-term debt",
         "interest_expense": "interest expense", "ebit": "operating income", "dep_amort": "total depreciation and amortisation",
         "capex": "capital expenditure", "net_income": "net income", "equity": "shareholders' equity"}
NM = {"invested_capital_near_zero": "invested capital is close to zero", "negative_net_reinvestment": "net reinvestment is negative",
      "reinvestment_exceeds_nopat": "the company reinvests more than its after-tax operating profit"}


def _empty(v) -> bool:
    return v is None or v == "N/D"


def _has(r: dict, line: str) -> bool:
    s = ((r.get("drill_down") or {}).get("three_statement_10y") or {}).get(line) or {}
    return any(str(y) == str(r.get("fiscal_year")) and not _empty(v) for y, v in s.items())


def _lack(r: dict, what: str, *lines: str) -> str | None:
    """« Interest coverage needs interest expense: … give none for fiscal year 2025. » None when every line is there."""
    gone = [LINES[x] for x in lines if not _has(r, x)]
    if not gone:
        return None
    names = gone[0] if len(gone) == 1 else ", ".join(gone[:-1]) + " and " + gone[-1]
    src = str((r.get("meta") or {}).get("source") or "")
    down = (r.get("meta") or {}).get("esef_unreachable") or {}
    if any(x in down.get("lines", ()) for x in lines if not _has(r, x)):
        return (f"{what} needs {names}: on {down['on']} the filings repository (filings.xbrl.org) did not answer for the last annual "
                f"report, so the line could not be read for fiscal year {r.get('fiscal_year')}. It is asked again at the next reading.")
    who = ("the Yahoo Finance statements used for this company do not give it" if src.startswith("Yahoo") else
           "the filed accounts do not carry it under the tags SAINHE reads")
    return f"{what} needs {names}: {who} for fiscal year {r.get('fiscal_year')}."


def _debt(r: dict, what: str) -> str | None:
    return None if _has(r, "lt_debt") or _has(r, "st_debt") else f"{what} needs a debt: the accounts of fiscal year {r.get('fiscal_year')} show no borrowing under the lines SAINHE reads."


def _sgr(r: dict) -> str | None:
    s = r["bloc_A_verdict"].get("SGR") or {}
    if s.get("value") == "N/D":
        return s.get("note")
    if s.get("status") == "n/m":
        return f"Sustainable growth is not meaningful for fiscal year {r.get('fiscal_year')}: {NM.get(s.get('nm_reason'), s.get('nm_reason'))}."
    if _empty(s.get("sgr")):
        need = _lack(r, "Sustainable growth", "capex", "dep_amort")
        return need or s.get("note") or f"Sustainable growth needs the return on invested capital: equity or net debt is absent for fiscal year {r.get('fiscal_year')}."
    return None


def _payback(r: dict) -> str | None:
    return _lack(r, "The debt payback time", "lt_debt", "net_income") or "The debt payback time needs a profit: net income of the year is zero or negative."


NOT_PROXY = "Not applicable: the risk-free rate is the published 10-year rate of the currency, with no stand-in and no inflation adjustment."


def _inflation(r: dict) -> str:
    peg = (r["drill_down"]["wacc_detail"] or {}).get("rf_proxy_reason") == "usd_peg"
    return "Not applicable: the currency is pegged to the US dollar, so the US rate is used without an inflation adjustment." if peg else NOT_PROXY


RULES = {
    "bloc_A_verdict.SGR.sgr": _sgr, "bloc_A_verdict.SGR.rr": _sgr,
    "bloc_A_verdict.SGR.nm_reason": lambda r: "Not applicable: sustainable growth is meaningful for this fiscal year.",
    "bloc_A_verdict.RE_valuation.inputs.g_sgr": _sgr,
    "bloc_A_verdict.flag_growth_unfinanceable": _sgr,
    "bloc_A_verdict.reverse_dcf.implied_g": lambda r: r["bloc_A_verdict"]["reverse_dcf"].get("note"),
    "bloc_B_flags[].details.inflation": _inflation,
    "bloc_E_health.ccc.dso": lambda r: _lack(r, "Days of sales outstanding", "ar", "revenue"),
    "bloc_E_health.ccc.dio": lambda r: _lack(r, "Days of inventory", "inventory", "cogs"),
    "bloc_E_health.ccc.dpo": lambda r: _lack(r, "Days of payables", "ap", "cogs"),
    "bloc_E_health.ccc.ccc": lambda r: _lack(r, "The cash conversion cycle", "ar", "revenue", "inventory", "cogs", "ap"),
    "bloc_E_health.current_ratio": lambda r: _lack(r, "The current ratio", "current_assets", "current_liabilities"),
    "bloc_E_health.quick_ratio": lambda r: _lack(r, "The quick ratio", "current_assets", "current_liabilities"),
    "bloc_E_health.de_ratio": lambda r: _debt(r, "Debt to equity"),
    "bloc_E_health.interest_coverage": lambda r: _lack(r, "Interest coverage", "ebit", "interest_expense"),
    "bloc_E_health.net_debt_ebitda": lambda r: _lack(r, "Net debt / EBITDA", "ebit", "dep_amort"),
    "bloc_E_health.lt_debt_payback.years": _payback, "bloc_E_health.lt_debt_payback.passes": _payback,
    "bloc_E_health.retained_earnings_test.ratio": lambda r: r["bloc_E_health"]["retained_earnings_test"].get("note"),
    "bloc_H_sensitivity.matrix": lambda r: r["bloc_H_sensitivity"].get("note"),
    "bloc_I_macro.geographic_exposure.us_pct": lambda r: r["bloc_I_macro"]["geographic_exposure"].get("note"),
    "bloc_I_macro.geographic_exposure.non_us_pct": lambda r: r["bloc_I_macro"]["geographic_exposure"].get("note"),
    "bloc_I_macro.leading_indicator.value": lambda r: "The indicator is named for context only: its reading is not attached to the company report.",
    "drill_down.net_debt_detail.st_investments": lambda r: f"Short-term investments are not filed for fiscal year {r.get('fiscal_year')} under the lines SAINHE reads: nothing is deducted from the debt.",
    "drill_down.wacc_detail.E": lambda r: _spin(r),
    "drill_down.wacc_detail.kd": lambda r: _lack(r, "The cost of debt", "interest_expense") or _debt(r, "The cost of debt"),
    "drill_down.wacc_detail.rf_inflation": _inflation,
    "drill_down.wacc_detail.rf_proxy_reason": lambda r: NOT_PROXY,
    "ttm.values.sbc": lambda r: "Stock-based pay is not tagged for these four quarters in the quarterly reports: nothing is deducted for it.",
}


def _spin(r: dict) -> str | None:
    e = r["bloc_A_verdict"].get("EPV") or {}
    return e.get("note") if e.get("value") == "N/D" else None


def _holes(o, path=""):
    """Paths of the empty figures; a block {value: N/D, note} carries its own reason."""
    if isinstance(o, dict):
        if _empty(o.get("value", "x")) and o.get("note"):
            return
        for k, v in o.items():
            if k != "missing_reasons":
                yield from _holes(v, f"{path}.{k}" if path else k)
    elif isinstance(o, list):
        for v in o:
            yield from _holes(v, path + "[]")
    elif _empty(o):
        yield path


def _write(o: dict, rules: dict, arg, who: str) -> None:
    out = {}
    for p in _holes(o):
        why = rules[p](arg) if p in rules else None
        if why:
            out[p] = why
        else:
            log.warning("%s: %s is empty and no reason is known", who, p)
    o.pop("missing_reasons", None)
    if out:
        o["missing_reasons"] = out


def annotate(report: dict) -> dict:
    _write(report, RULES, report, report.get("ticker"))
    return report


def _block(name: str):
    return lambda r: (r["bloc_A_verdict"].get(name) or {}).get("note")


def _roic_years(r: dict) -> str | None:
    s = (r.get("bloc_D_trends") or {}).get("invested_capital_share_10y") or {}
    return (f"Invested capital is close to zero in every fiscal year read ({', '.join(sorted(map(str, s)))}): a return on it would mean nothing."
            if s else "The accounts give no invested capital for any fiscal year read.")


_EPV, _RD, _RE = _block("EPV"), _block("reverse_dcf"), _block("RE_valuation")
_GAP = lambda r: _RD(r) or _sgr(r)
ROW_RULES = {
    "epv_per_share": _EPV, "epv_vs_price_pct": _EPV, "ecart_pct": _EPV, "epv_inputs.nopat": _EPV, "epv_inputs.net_debt": _EPV, "epv_inputs.minority": _EPV, "epv_inputs.shares": _EPV,
    "common_rate.epv_per_share": _EPV, "common_rate.epv_vs_price_pct": _EPV,
    "implied_growth": _RD, "common_rate.implied_growth": _RD, "rdcf.ev": _RD, "rdcf.fcf_adj": _RD, "rdcf.market_cap": _RD, "rdcf.net_debt": _RD, "rdcf.minority": _RD,
    "re_per_share": _RE, "sgr": _sgr, "sgr_rr": _sgr, "sgr_status": _sgr,
    "sgr_nm_reason": lambda r: _sgr(r) or RULES["bloc_A_verdict.SGR.nm_reason"](r),
    "implied_minus_sustainable_pts": _GAP, "common_rate.implied_minus_sustainable_pts": _GAP,
    "roic_years_above_wacc": _roic_years,
    "consensus_median": _block("consensus"),
}


def annotate_map(vmap: dict, reports: list[dict]) -> dict:
    by = {r["ticker"]: r for r in reports}
    for row in vmap["rows"]:
        _write(row, ROW_RULES, by[row["ticker"]], row["ticker"])
    return vmap

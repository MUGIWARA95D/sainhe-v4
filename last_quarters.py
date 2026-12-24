"""The implied growth a second time, on the free cash flow of the last four quarters instead of the last fiscal year (owner, 24 Dec 2026: show both).

Same price, same debt, same cost of capital: only the cash flow changes. g = (WACC × EV − FCF) / (EV + FCF).
Written into the published copy of valuation_map.json, from the figures the engine already filed in each company's report.
A cash flow at or below zero, or no quarterly accounts: N/D with the reason, never a guess.
"""
from __future__ import annotations

UNIT = {"unit": "object", "definition": "Implied growth on the free cash flow of the last four quarters: implied_growth (fraction or N/D), fcf_adj, period_end, why (reason of an N/D). "
                                        "Same EV and WACC as implied_growth, which uses the last fiscal year."}
WHY = {"secondary source": "its quarterly accounts are not read here", "no 10-Q after": "its annual report is the latest one",
       "foreign private issuers": "it files no quarterly report at the SEC", "European issuers": "it files no quarterly accounts"}


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def last_quarters(row: dict, report: dict) -> dict:
    ttm, rd = report.get("ttm") or {}, row.get("rdcf") or {}
    f, ev, w = _num(ttm.get("fcf_adj")) if ttm.get("available") else None, _num(rd.get("ev")), _num(row.get("wacc"))
    out = {"implied_growth": "N/D", "fcf_adj": f, "period_end": ttm.get("period_end"), "why": None}
    if _num(row.get("implied_growth")) is None and (ev is None or w is None):
        why = "same reason as for the last year"
    elif not ttm.get("available"):
        why = next((v for k, v in WHY.items() if (ttm.get("reason") or "").startswith(k)), "no quarterly accounts are read for it")
    elif f is None:
        why = "its quarterly accounts give no free cash flow"
    elif f <= 0:
        why = "its free cash flow is below zero over these four quarters"
    elif ev is None or w is None:
        why = "no enterprise value or cost of capital"
    else:
        return {**out, "implied_growth": round((w * ev - f) / (ev + f), 6)}
    return {**out, "why": why}


def add(vmap: dict, report_of) -> dict:
    """report_of(ticker) → the company's report, {} when there is none."""
    for row in vmap.get("rows", []):
        row["last_quarters"] = last_quarters(row, report_of(row.get("ticker")))
    if isinstance(vmap.get("units"), dict):
        (vmap["units"]["rows"] if isinstance(vmap["units"].get("rows"), dict) else vmap["units"])["last_quarters"] = UNIT
    return vmap

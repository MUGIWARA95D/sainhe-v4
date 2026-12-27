"""Cards of the Dashboard's decks: data/decks.json, built from the facts registry of the same build.

One card = one measure already published on the site (same figure, date and source). Nothing is computed here.
A figure the registry does not have is "N/D"; an unknown one is left out. Read by templates/partials/_decks.html."""
import json
from datetime import date
from pathlib import Path

# id: (label, one plain sentence saying what the figure is, never what to do)
WHAT = {
    "vix": ("VIX", "How much movement option prices imply for the S&P 500 over the next 30 days."),
    "erp": ("Earnings yield gap", "What S&P 500 companies earn per dollar of price, minus what the US 10-year pays."),
    "yield_curve_10y_3m": ("US yield curve", "The 10-year yield minus the 3-month yield. Below zero, the curve is inverted."),
    "dxy": ("US dollar index", "The dollar against six major currencies, the euro first."),
    "hy_oas_us": ("US high-yield spread", "What risky US companies pay above the Treasury to borrow."),
    "hy_oas_eu": ("Euro high-yield spread", "The same extra cost for risky borrowers in euros."),
    "hy_oas_em": ("Emerging high-yield spread", "The same extra cost for risky emerging-market companies."),
    "us_10y": ("US 10-year", "The yearly yield of US government debt due in ten years."),
    "us_3m": ("US 3-month", "The yearly yield of a three-month US Treasury bill."),
    "us_tips_10y": ("US real 10-year", "The 10-year yield left after expected inflation."),
    "us_breakeven_10y": ("Inflation breakeven", "The average US inflation that bond prices imply over ten years."),
    "bund_10y": ("German 10-year", "The yearly yield of German government debt due in ten years."),
    "uk_10y": ("UK 10-year", "The yearly yield of British government debt. Monthly figure."),
    "jgb_10y": ("Japan 10-year", "The yearly yield of Japanese government debt due in ten years."),
    "cgb_10y": ("China 10-year", "The yearly yield of Chinese government debt due in ten years."),
    "global_cb_trend": ("Fed and ECB together", "The direction of the two balance sheets."),
    "fed_balance_sheet": ("Fed balance sheet", "Everything the US central bank holds. Weekly figure."),
    "ecb_balance_sheet": ("ECB balance sheet", "Everything the euro area central banks hold. Weekly figure."),
    "us_m2_yoy": ("US money growth", "Change in the US money supply (M2) over a year."),
    "eu_m3_yoy": ("Euro money growth", "Change in the euro area money supply (M3) over a year."),
    "japan_m2_yoy": ("Japan money growth", "Change in the Japanese money supply (M2) over a year."),
    "china_m2_yoy": ("China money growth", "Change in the Chinese money supply (M2) over a year."),
    "treasury_general_acct": ("US Treasury account", "Cash the US Treasury keeps at the Fed."),
    "sp500_pe": ("S&P 500 P/E", "Price of the S&P 500 fund divided by last year's earnings."),
    "pe_eu": ("Europe P/E", "Price of a European fund divided by last year's earnings."),
    "pe_jp": ("Japan P/E", "Price of a Japanese fund divided by last year's earnings."),
    "pe_cn": ("China P/E", "Price of a Chinese fund divided by last year's earnings."),
    "cape_us": ("Shiller CAPE", "Price of US stocks divided by ten years of earnings, after inflation."),
    "copper_gold_ratio": ("Copper / gold", "Price of copper divided by the price of gold, scaled by 100."),
    "jpy_usd": ("Yen per dollar", "How many yen one US dollar buys."),
    "cnh_usd": ("Offshore yuan per dollar", "How many offshore yuan one US dollar buys."),
}
# Why a sustainable growth has no meaning, in plain words; the full sentences are in _sa_js.html (NM_TXT)
SGR_WHY = {
    "negative_net_reinvestment": "the capital it uses shrank instead of growing",
    "reinvestment_exceeds_nopat": "it put more into the business than its operations earned after tax",
    "invested_capital_near_zero": "it uses almost no capital to measure it on",
}
DECKS = [
    ("risk", "Market mood", ["vix", "erp", "yield_curve_10y_3m", "dxy", "hy_oas_us", "hy_oas_eu", "hy_oas_em"]),
    ("rates", "Interest rates", ["us_10y", "us_3m", "us_tips_10y", "us_breakeven_10y", "bund_10y", "uk_10y", "jgb_10y", "cgb_10y"]),
    ("money", "Money", ["global_cb_trend", "fed_balance_sheet", "ecb_balance_sheet", "us_m2_yoy", "eu_m3_yoy", "japan_m2_yoy", "china_m2_yoy", "treasury_general_acct"]),
    ("price", "Prices and currencies", ["sp500_pe", "pe_eu", "pe_jp", "pe_cn", "cape_us", "copper_gold_ratio", "jpy_usd", "cnh_usd"]),
]


# The engine's reasons (missing_reasons of valuation_map.json) in the few words a card can hold; another short reason is shown as it is, a long one is left to the file of the company.
SHORT_WHY = {
    "The last annual report describes the company before its spin-off": "last annual report older than its spin-off",
    "Invested capital is close to zero in every fiscal year read": "it uses almost no capital",
    "Sustainable growth needs total depreciation and amortisation: the filed accounts": "its filings, as read, give no total depreciation",
    "Sustainable growth needs total depreciation and amortisation": "Yahoo Finance gives no total depreciation",
}


def missing_growth(r):
    """Why a growth rate of the card is N/D: igw for the rate the price assumes, sgw for the one the accounts can finance;
    epw: why its value without growth is not given; row: why the years above the cost of capital are not counted."""
    m = r.get("missing_reasons") or {}
    short = lambda k: next((v for s, v in SHORT_WHY.items() if m[k].startswith(s)), first if len(first := m[k].split(". ")[0].rstrip(".")) <= 60 else "the reason is in its file") if m.get(k) else None
    ig = short("implied_growth") if _num(r.get("implied_growth")) is None else None
    sg = short("sgr") if r.get("sgr_status") == "N/D" else None
    row = short("roic_years_above_wacc") if r.get("roic_years_above_wacc") in (None, "N/D") else None
    ep = short("epv_per_share") if _num(r.get("epv_vs_price_pct")) is None else None
    return {**({"epw": ep} if ep else {}), **({"row": row} if row else {}), **({"igw": ig} if ig else {}), **({"sgw": "same reason" if sg == ig else sg} if sg else {})}


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _day(d: str) -> str:
    return date.fromisoformat(d).strftime("%d %b %Y").lstrip("0")


def macro_card(x: dict, label: str, what: str) -> dict:
    f = 100 if x["unit"] == "fraction" else 1                    # the scale is drawn in the unit shown
    v, show = _num(x["value"]), x["display"]
    if show != "N/D":
        show = (show.capitalize() if isinstance(x["value"], str) else show).replace(" pts", " pt").replace(" per USD", "")
    p = x.get("past")                                            # measured, not judged: its own lowest, average and highest
    past = {"t": [["lowest", p["low"]], ["average", p["average"]], ["highest", p["high"]]], "tl": f"{_day(p['from'])} to {_day(p['to'])}"} if p else {}
    return {"l": label, "w": what, "v": show, "s": x["source"], **({"y": x["note"]} if show == "N/D" and x.get("note") else {}), "d": x.get("observation_date") or "read " + x["as_of"][:10],
            "n": None if v is None else round(v * f, 4),
            "t": [[a.replace("_", " "), round(b * f, 4)] for a, b in (x.get("thresholds") or {}).items()], **past}


def region(t: str) -> str:
    """Region of the sector fund shown next to a company: its home market, not where it is listed (TSMC, ASML, Ferrari)."""
    suf = t.rsplit(".", 1)[-1] if "." in t else ""
    if suf in ("PA", "MI", "SW", "DE") or t in ("ASML", "RACE"):
        return "EU"
    if suf in ("T", "SS", "HK") or t == "TSM":
        return "ASIE"
    return "MONDE" if suf else "USA"                             # Saudi Arabia, Kazakhstan: no regional fund, the world one


def build(out: Path) -> dict:
    data = Path(out) / "data"
    load = lambda p: json.loads((data / p).read_text(encoding="utf-8")) if (data / p).exists() else {}
    ind = {x["id"].removeprefix("macro."): x for x in load("facts/market.json").get("indicators", [])}
    macro = {k: macro_card(ind[k], *WHAT[k]) for k in WHAT if k in ind}
    sec, watch, vmap = load("facts/sectors.json"), load("facts/watchlist.json"), load("stock/valuation_map.json")
    sectors = []
    for s in sec.get("sectors", []):
        r = {z: {"e": d["etf"], "v": _num(d["returns"].get("ret_3m")), "y": _num(d["returns"].get("ret_1y")),
                 "a": d.get("above_200d_average"), "o": d.get("obv_signal"), "m": d.get("mfi_signal"), "d": d.get("close_date")}
             for z, d in s["regions"].items() if d and d.get("etf")}
        if r:
            sectors.append({"n": s["sector"], "r": r})
    names = {r["ticker"]: r["name"] for f in (watch.get("rows", []), load("facts/companies.json").get("companies", []))
             for r in f if r.get("name")}
    info = {}                                                    # sector of a company, and the watchlist's 200-day average
    for f in (watch.get("rows", []), load("facts/companies.json").get("companies", [])):
        for r in f:
            info.setdefault(r["ticker"], {}).update({k: r[k] for k in ("sector", "above_200d_average") if r.get(k) is not None})
            if isinstance(r.get("close"), dict):
                info[r["ticker"]]["day"] = r["close"].get("as_of")
    companies = [{
        "sec": info.get(r["ticker"], {}).get("sector"), "reg": region(r["ticker"]), "a": info.get(r["ticker"], {}).get("above_200d_average"),
        "ad": info.get(r["ticker"], {}).get("day"),
        "t": r["ticker"], "n": names.get(r["ticker"], r["ticker"]), "p": _num(r.get("price")),
        "c": r.get("currency"),
        "pd": (load(f"stock/{r['ticker']}_report.json").get("meta") or {}).get("price_date"),        # the day of this price, not the day of the calculation
        "ig": _num(r.get("implied_growth")), "iq": _num((r.get("last_quarters") or {}).get("implied_growth")), "iqe": (r.get("last_quarters") or {}).get("period_end"), "iqw": (r.get("last_quarters") or {}).get("why"), "sg": _num(r.get("sgr")) if r.get("sgr_status") == "ok" else None,
        "sgn": "not meaningful" if r.get("sgr_status") == "n/m" else "N/D",
        **({"sgw": SGR_WHY[r["sgr_nm_reason"]]} if r.get("sgr_status") == "n/m" and r.get("sgr_nm_reason") in SGR_WHY else {}),
        **missing_growth(r),
        "ro": str(r.get("roic_years_above_wacc") or "N/D"),
        "w": _num(r.get("wacc")), "ep": _num(r.get("epv_vs_price_pct")), "s": r.get("source") or "N/D",
        "fy": r.get("fiscal_year_end") or "N/D"} for r in vmap.get("rows", [])]
    companies.sort(key=lambda r: r["n"].lower())
    decks = [[k, t, ["m:" + i for i in ids if i in macro]] for k, t, ids in DECKS]
    decks += [["sector", "Sectors", ["s:" + s["n"] for s in sectors]], ["company", "Companies", ["c:" + c["t"] for c in companies]]]
    out_ = {"decks": [d for d in decks if d[2]], "macro": macro, "sectors": sectors, "companies": companies,
            "sectors_as_of": sec.get("as_of"), "sectors_source": sec.get("source"), "companies_as_of": vmap.get("as_of")}
    (data / "decks.json").write_text(json.dumps(out_, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return {d[0]: len(d[2]) for d in out_["decks"]}

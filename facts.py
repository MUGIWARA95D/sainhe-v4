"""
facts.py — the facts registry: ONE record per published number, with its unit, currency, date,
source and method, written at every build from the same JSON the pages draw.

Why (plan of 29 Nov 2026): an agent reading several pages saw the same concept with different
values (US 10Y 4.936 on the Dashboard vs 4.848 in Stock Analysis; ASML $1,325.82 vs €1,198.00;
EUR/USD 1.0957 vs 1.0972) and had no way to know which one to quote. Each difference was real
but unlabelled: a date, a listing, a source. The registry gives each its own fact id, with
the date / listing / source written next to the value, and refuses to publish when the SAME
fact (same id, same date, same source) carries two values.

Output (output/data/facts/, small per-entity files so the edge functions parse little):
  manifest.json            datasets, as_of, stale_after_hours, their late lines, entity lists, gate report
  market.json              macro indicators, rates (latest and at valuation), FX, indices
  sectors.json             16 sectors × 4 regions (sector ETFs)
  watchlist.json           the watchlist (prices, returns, momentum labels with their definition)
  companies.json           one summary row per company in Stock Analysis
  company/{TICKER}.json    every fact for one company, with filing provenance
  glossary.json            terms (glossary.py)
  facts.schema.json        JSON Schema of a fact, validated at build (no third-party library)

Read by ai_layer (fact sheets /stock/{TICKER}.md, /glossary.md) and by the edge functions
(functions/api, functions/mcp), which compute nothing: they only select facts and add freshness.

The consistency gate (gate()):
  conflict → same id, same as_of, same source, two values: the build stops (FACTS_GATE=warn to override)
  timing   → same concept at two dates: published as two ids (…latest / …at_valuation), logged
  listing / source → two securities or two sources: two labelled ids, logged
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path

import last_quarters
from config import FX_SOURCES, PRICE_SOURCES, SITE_URL, WATCHLIST
from glossary import GLOSSARY

log = logging.getLogger(__name__)

SCHEMA_VERSION = "sainhe.facts/1"
DISCLAIMER = ("Informational only, not investment advice. SAINHE publishes measurements computed from public data; "
              "it does not recommend buying or selling any security.")
STALE_AFTER_HOURS = {"market": 100, "valuation": 100, "watchlist": 100, "sectors": 100}  # 100 h covers a weekend

UNITS = {
    "fraction": "decimal share: 0.061 = 6.1%",
    "percent": "already in percent: 4.94 = 4.94%",
    "pct_points": "difference between two percentages, in points",
    "bps": "basis points (100 bp = 1 percentage point)",
    "index": "index level, in points",
    "multiple": "times (×)",
    "ratio": "dimensionless ratio",
    "currency": "amount in the currency given by the fact's currency field",
    "per_share": "amount per share, in the fact's currency",
    "usd_per_unit": "US dollars for one unit of the currency",
    "per_usd": "units of the currency for one US dollar",
    "count": "number",
    "years": "years",
    "days": "days",
    "score_0_100": "score from 0 to 100",
    "date": "ISO 8601 date",
    "text": "text",
    "category": "categorical label",
    "trillion_usd": "trillions of US dollars", "trillion_eur": "trillions of euros", "billion_usd": "billions of US dollars",
}

# Macro keys: unit in the registry, source, term. Values in macro.json already carry these units
# (pct = percent there); the registry says it explicitly so a percent is never read as a fraction.
MACRO = {
    "vix": ("index", "Yahoo Finance ^VIX (Cboe VIX), last close", "vix"),
    "erp": ("fraction", "computed: S&P 500 earnings yield (1 / SPY trailing P/E, Yahoo Finance) − US 10Y (^TNX)", "earnings_yield_gap"),
    "yield_curve_10y_3m": ("pct_points", "computed: US 10Y (^TNX) − US 3M (^IRX), Yahoo Finance", "yield_curve"),
    "us_10y": ("percent", "Yahoo Finance ^TNX (Cboe 10-year Treasury yield index), last close", "risk_free_rate"),
    "us_3m": ("percent", "Yahoo Finance ^IRX (13-week Treasury bill), last close", None),
    "dxy": ("index", "Yahoo Finance DX-Y.NYB (ICE US dollar index), last close", "dxy"),
    "sp500_pe": ("multiple", "Yahoo Finance, SPY trailing P/E (proxy for the S&P 500)", None),
    "fed_balance_sheet": ("trillion_usd", "FRED WALCL (Fed total assets, weekly)", None),
    "fed_balance_sheet_wow": ("percent", "FRED WALCL, change on the previous week", None),
    "ecb_balance_sheet": ("trillion_eur", "ECB Data Portal ILM (Eurosystem total assets, weekly); FRED ECBASSETSW if unavailable", None),
    "ecb_balance_sheet_wow": ("percent", "ECB Data Portal ILM, change on the previous week", None),
    "reverse_repo": ("billion_usd", "FRED RRPONTSYD (overnight reverse repo, daily)", None),
    "treasury_general_acct": ("billion_usd", "FRED WTREGEN (Treasury General Account, weekly)", None),
    "global_cb_trend": ("category", "computed: direction of the Fed and ECB balance sheets", None),
    "us_m2_yoy": ("percent", "FRED M2SL, change on a year earlier", None),
    "eu_m3_yoy": ("percent", "ECB Data Portal BSI M3, change on a year earlier", None),
    "china_m2_yoy": ("percent", "People's Bank of China, Financial Statistics Report (monthly): M2, change on a year earlier", None),
    "japan_m2_yoy": ("percent", "Bank of Japan MD02 M2, change on a year earlier", None),
    "hy_oas_us": ("bps", "FRED BAMLH0A0HYM2 (ICE BofA US High Yield OAS)", "hy_oas"),
    "hy_oas_eu": ("bps", "FRED BAMLHE00EHYIOAS (ICE BofA Euro High Yield OAS)", "hy_oas"),
    "hy_oas_em": ("bps", "FRED BAMLEMHBHYCRPIOAS (ICE BofA EM Corporate Plus High Yield OAS)", "hy_oas"),
    "bund_10y": ("percent", "Deutsche Bundesbank, 10-year Bund yield (daily)", "risk_free_rate"),
    "bund_2y": ("percent", "Deutsche Bundesbank, 2-year Bund yield (daily)", None),
    "jgb_10y": ("percent", "Ministry of Finance Japan, 10-year JGB yield (FRED monthly if unavailable)", None),
    "jgb_2y": ("percent", "Ministry of Finance Japan, 2-year JGB yield", None),
    "cgb_10y": ("percent", "ChinaBond (CCDC), 10-year government bond yield", None),
    "uk_10y": ("percent", "FRED IRLTLT01GBM156N (OECD UK 10-year gilt yield, monthly)", None),
    "us_tips_10y": ("percent", "FRED DFII10 (10-year TIPS real yield)", None),
    "us_breakeven_10y": ("percent", "FRED T10YIE (10-year breakeven inflation)", None),
    "cape_us": ("multiple", "Robert J. Shiller, workbook of shillerdata.com (monthly, last month built on published consumer prices)", "cape"),
    "pe_eu": ("multiple", "Yahoo Finance, VGK trailing P/E (Europe proxy)", None),
    "pe_jp": ("multiple", "Yahoo Finance, EWJ trailing P/E (Japan proxy)", None),
    "pe_em": ("multiple", "Vanguard, price/earnings ratio of its emerging markets ETF, VWO (monthly, emerging markets proxy)", None),
    "pe_cn": ("multiple", "Yahoo Finance, MCHI trailing P/E (China proxy)", None),
    "copper_gold_ratio": ("ratio", "computed: copper (HG=F, USD/lb) × 100 / gold (GC=F, USD/oz), Yahoo Finance", None),
    "jpy_usd": ("per_usd", "Yahoo Finance JPY=X (yen per dollar)", None),
    "cnh_usd": ("per_usd", "Yahoo Finance CNH=X (offshore yuan per dollar)", None),
    "gold_stocks": ("ratio", "computed: gold (GC=F, front-month future, USD/oz) / S&P 500 (^GSPC), last day both have, Yahoo Finance", None),
}
# Why an indicator is empty: said on the Dashboard, in macro.json and in the facts. The others share the last sentence.
MACRO_MISSING = {
    "cape_us": "No figure of the last four months is on record from Professor Shiller's own file (shillerdata.com), updated about once a month.",
    "china_m2_yoy": "No figure of the last four months is on record from the People's Bank of China, which publishes it once a month.",
    "pe_em": "No figure of the last four months is on record from Vanguard, which publishes this fund's P/E once a month.",
}


def macro_missing(k: str) -> str:
    return (MACRO_MISSING.get(k) or "The source gave no usable figure at the last reading.") + " No estimate is put in its place."


# calc.py: chg_pct compares two closes as quoted; the longer returns are converted first, so that regions can be compared.
RETURNS_CURRENCY = "chg_pct: the line's own quote currency; ret_1m and longer: US dollars"

FX_PEGS = {"SAR": 3.75}  # same official peg as scripts/fetch_fx.py FX_PEGS and sainhe_backend config.FX_FIXED_PEGS
ECB_CURRENCIES = {"AUD", "BGN", "BRL", "CAD", "CHF", "CNY", "CZK", "DKK", "EUR", "GBP", "HKD", "HUF", "IDR", "ILS", "INR",
                  "ISK", "JPY", "KRW", "MXN", "MYR", "NOK", "NZD", "PHP", "PLN", "RON", "SEK", "SGD", "THB", "TRY", "ZAR"}

FLAG_TITLES = {  # English titles, same text as FLAG_EN in templates/partials/stock/_sa_js.html
    "altman_distress": "Altman Z-score in the distress zone",
    "beneish_inconclusive": "Earnings-manipulation screen inconclusive",
    "corporate_action_after_filing": "Corporate action after the last annual report",
    "nt_filing": "Late-filing notice",
    "restatement_2y": "Restated accounts in the last two years",
    "goodwill_30pct": "Goodwill above 30% of assets",
    "sbc_15pct_fcf": "Stock-based pay above 15% of free cash flow",
    "transitory_items": "Transitory items",
    "invested_capital_near_zero": "Invested capital close to zero",
    "sgr_not_meaningful": "Sustainable growth not meaningful",
    "fcf_basis_median": "Free cash flow negative last year",
    "growth_near_wacc": "Implied growth close to the cost of capital",
    "tax_rate_abnormal": "Tax rate out of the normal range",
    "secondary_field": "Figure taken from a second source",
    "ebit_proxy": "Operating income not tagged this year",
    "rf_currency_proxy": "Risk-free rate proxy",
    "currency_rate_gap": "Discount rate set by the reporting currency",
}
MOMENTUM_DEFINITION = ("Mechanical reading of trend and volume, not a recommendation. " + 'Uptrend = 3-month return above +5%, price above its 200-day average and on-balance volume not distributing; Downtrend = 3-month return below −5%, or price below the 200-day average with on-balance volume distributing; Mixed = every other case.')
FINANCIAL_LABELS = {
    "revenue": "Revenue", "cogs": "Cost of goods sold", "gross_profit": "Gross profit", "sga": "Selling, general and administrative",
    "rnd": "Research and development", "ebit": "Operating income (EBIT)", "dep_amort": "Depreciation and amortisation",
    "interest_expense": "Interest expense", "tax_expense": "Income tax expense", "income_taxes_paid": "Income taxes paid (cash)",
    "pretax_income": "Pre-tax income", "net_income": "Net income", "eps_diluted": "Diluted EPS", "shares_diluted": "Diluted shares",
    "shares_outstanding": "Shares outstanding", "cash": "Cash and equivalents", "ar": "Accounts receivable", "inventory": "Inventory",
    "current_assets": "Current assets", "total_assets": "Total assets", "ppe_net": "Property, plant and equipment (net)",
    "rou_asset": "Right-of-use assets", "operating_lease_liab": "Operating lease liabilities", "finance_lease_liab": "Finance lease liabilities",
    "goodwill": "Goodwill", "intangibles": "Intangible assets", "ap": "Accounts payable", "current_liabilities": "Current liabilities",
    "lt_debt": "Long-term debt", "total_liabilities": "Total liabilities", "equity": "Shareholders' equity",
    "retained_earnings": "Retained earnings", "ocf": "Operating cash flow", "capex": "Capital expenditure",
    "sbc": "Stock-based compensation", "buybacks": "Share buybacks", "dividends_paid": "Dividends paid", "debt_issued": "Debt issued",
    "debt_repaid": "Debt repaid", "goodwill_impairment": "Goodwill impairment", "asset_disposal_gain": "Gain on asset disposals",
    "st_debt": "Short-term debt",
}


class FactConflict(RuntimeError):
    pass


# ───────────────────────────── helpers ─────────────────────────────
def _load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def iso(ts) -> str | None:
    """'2026-11-29 08:27 UTC' / '2026-11-29T08:27:15Z' / '2026-11-28' → ISO 8601 (UTC)."""
    if not ts:
        return None
    s = str(ts).strip()
    m = re.match(r"^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})(:\d{2})?", s)
    if m:
        return f"{m.group(1)}T{m.group(2)}{m.group(3) or ':00'}Z"
    m = re.match(r"^(\d{4}-\d{2}-\d{2})$", s)
    return m.group(1) if m else s


def _newest(dates) -> str | None:
    """The as_of of a dataset: the newest date found in its data, never the hour of the build; None (stale) without any date."""
    return max((iso(d) for d in dates if d), default=None)


def _reached(dates) -> str | None:
    """The day that more than a third of the lines have reached. One coin that trades on Sundays, or one market whose fetch still
    works, does not speak for the others; a holiday in one region does not make the set old either."""
    d = sorted((iso(x) for x in dates if x), reverse=True)
    return d[len(d) // 3] if d else None


def _valuation_asof(files: dict) -> str | None:
    """The close the valuations rest on: they are computed after midnight, on the prices of the day before."""
    return _reached((c.get("as_of") or {}).get("price") for c in files.values())


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _big(v: float) -> str:
    a = abs(v)
    for div, suf in ((1e12, " tn"), (1e9, " bn"), (1e6, " m")):
        if a >= div:
            return f"{'−' if v < 0 else ''}{a / div:,.2f}{suf}"
    return f"{'−' if v < 0 else ''}{a:,.2f}"


DECIMALS = {"fraction": 2, "percent": 3, "pct_points": 2, "bps": 0, "multiple": 2, "currency": 2, "per_share": 2}   # as display() writes them


def display(value, unit: str, currency: str | None = None) -> str:
    """Ready-to-quote text of a value: the agent never has to guess percent vs fraction."""
    if value is None:
        return "N/D"
    if not _num(value):
        return str(value)
    v = float(value)
    if unit in DECIMALS and round(v * 100 if unit == "fraction" else v, DECIMALS[unit]) == 0:
        v = 0.0                             # a figure that rounds to zero has no sign, as on the pages
    sign = "−" if v < 0 else ""
    if unit == "fraction":
        return f"{sign}{abs(v) * 100:.2f}%"
    if unit == "percent":
        return f"{sign}{abs(v):.3f}%"
    if unit == "pct_points":
        return f"{'+' if v > 0 else sign}{abs(v):.2f} pts"
    if unit == "bps":
        return f"{v:,.0f} bp"
    if unit == "multiple":
        return f"{v:,.2f}×"
    if unit in ("currency", "per_share"):
        return f"{_big(v) if unit == 'currency' else f'{v:,.2f}'} {currency or ''}".strip()
    if unit == "usd_per_unit":
        return f"{v:.6g} USD per {currency}"
    if unit == "per_usd":
        return f"{v:,.6g} {currency or ''} per USD".replace("  ", " ")
    if unit in ("trillion_usd", "trillion_eur"):
        return f"{'$' if unit.endswith('usd') else '€'}{v:,.3f} tn"
    if unit == "billion_usd":
        return f"${v:,.1f} bn"
    if unit == "index":
        return f"{v:,.2f}"
    if unit == "count":
        return f"{v:,.0f}"
    if unit in ("years", "days"):
        return f"{v:,.1f} {unit}"
    return f"{v:,.4g}"


def fact(fid: str, label: str, value, unit: str, *, as_of, source: str, currency=None, source_url=None,
         method=None, term=None, page=None, note=None, extra=None) -> dict:
    value = _nd(value) if unit not in ("text", "category") else value
    f = {"id": fid, "label": label, "value": value, "unit": unit, "display": display(value, unit, currency),
         "as_of": iso(as_of), "source": source}
    for k, v in (("currency", currency), ("source_url", source_url), ("method", method), ("term", term),
                 ("page", page), ("note", note)):
        if v not in (None, ""):
            f[k] = v
    if extra:
        f.update(extra)
    return f


# ───────────────────────────── the registry with its gate ─────────────────────────────
class Registry:
    def __init__(self):
        self.facts: dict[str, dict] = {}
        self.report = {"conflicts": [], "timing": [], "listing": [], "source": []}

    def add(self, f: dict) -> dict:
        old = self.facts.get(f["id"])
        if old is None:
            self.facts[f["id"]] = f
            return f
        if _same(old["value"], f["value"]):
            return old
        self.report["conflicts"].append({"id": f["id"], "values": [old["value"], f["value"]],
                                         "as_of": [old["as_of"], f["as_of"]], "sources": [old["source"], f["source"]]})
        return old

    def check(self, kind: str, what: str, a, b, *, a_label: str, b_label: str, tol: float = 1e-4, why: str = ""):
        """Two published copies of one number. kind=conflict → must be equal (else the build stops);
        timing/listing/source → expected to differ, the difference is logged with its reason."""
        a, b = _nd(a), _nd(b)
        if a is None and b is None or _same(a, b, tol):
            return
        self.report["conflicts" if kind == "conflict" else kind].append(
            {"what": what, a_label: a, b_label: b, **({"why": why} if why else {})})


def _nd(v):
    """'N/D' / 'n/m' strings are the absence of a value, like None."""
    return None if isinstance(v, str) and v.strip().upper() in ("N/D", "N/M", "") else v


def _same(a, b, tol: float = 1e-6) -> bool:
    if _num(a) and _num(b):
        return abs(a - b) <= tol * max(1.0, abs(a), abs(b)) or abs(a - b) <= 1e-9
    return a == b


# ───────────────────────────── market: macro, rates, FX, indices ─────────────────────────────
def market_facts(reg: Registry, data: Path, fx_rows: list[tuple] | None, vmap: dict | None) -> dict:
    macro = _load(data / "macro.json") or {}
    m_asof = macro.get("as_of")
    out = {"indicators": [], "rates": [], "fx": [], "indices": []}
    for k, m in (macro.get("data") or {}).items():
        unit, source, term = MACRO.get(k, (m.get("unit"), macro.get("source", ""), None))
        extra = {}
        if m.get("thresholds"):
            extra["thresholds"] = m["thresholds"]
        if m.get("past"):
            extra["past"] = m["past"]
        if m.get("regime"):
            extra["regime"] = m["regime"]
        if m.get("obs_date"):
            extra["observation_date"] = m["obs_date"]
        out["indicators"].append(reg.add(fact(f"macro.{k}", _macro_label(k), m.get("value"), unit, as_of=m.get("read_at") or m_asof,
                                              note=macro_missing(k) if m.get("value") is None else None, source=source, term=term, page=f"{SITE_URL}/", extra=extra)))

    # Rates: latest (Dashboard) and on the valuation date (Stock Analysis) are two facts with two dates.
    mv = {k: (m or {}).get("value") for k, m in (macro.get("data") or {}).items()}
    latest = {"USD": ("us_10y", "US 10-year Treasury yield"), "EUR": ("bund_10y", "German Bund 10-year yield")}
    for cur, (k, lbl) in latest.items():
        out["rates"].append(reg.add(fact(f"rate.{cur}.10y.latest", f"{lbl}, latest", mv.get(k), "percent", as_of=m_asof,
                                         source=MACRO[k][1], term="risk_free_rate", page=f"{SITE_URL}/",
                                         note="Latest observation, shown on the Dashboard." if mv.get(k) is not None else macro_missing(k))))
    if vmap:
        by_cur: dict[str, list] = {}
        for r in vmap.get("rows", []):
            if _num(r.get("rf")) and r.get("rf_currency") and not r.get("rf_proxy"):
                by_cur.setdefault(r["rf_currency"], []).append(r)
        for cur, rows in sorted(by_cur.items()):
            v0 = rows[0]["rf"]
            for r in rows[1:]:  # one valuation run → one rate per currency
                reg.check("conflict", f"risk-free rate {cur} inside the valuation map ({rows[0]['ticker']} vs {r['ticker']})",
                          v0, r["rf"], a_label=rows[0]["ticker"], b_label=r["ticker"], tol=1e-6)
            f = reg.add(fact(f"rate.{cur}.10y.at_valuation", f"Risk-free rate {cur} (10-year) used in Stock Analysis", round(v0 * 100, 4),
                             "percent", as_of=vmap.get("as_of"), source=_rf_source(data, rows[0]["ticker"]), term="risk_free_rate",
                             page=f"{SITE_URL}/stock-analysis", note="Rate on the valuation date, used in every cost of equity in this currency.",
                             extra={"companies": [r["ticker"] for r in rows]}))
            out["rates"].append(f)
            lt = next((x for x in out["rates"] if x["id"] == f"rate.{cur}.10y.latest"), None)
            if lt and _num(lt["value"]):
                reg.check("timing", f"{cur} 10-year yield: Dashboard (latest) vs Stock Analysis (valuation date)", lt["value"], f["value"],
                          a_label=f"latest ({lt['as_of']})", b_label=f"at_valuation ({f['as_of']})", tol=1e-4,
                          why="two dates, published as rate.%s.10y.latest and rate.%s.10y.at_valuation" % (cur, cur))

    # FX: one reference per currency (the Dashboard's table, ECB reference rates first).
    for row in sorted(fx_rows or []):
        pair, rate, ts = row[:3]
        used = row[3] if len(row) > 3 else None          # the source this rate actually came from (fx_rates.source)
        if not pair.startswith("USD_") or not _num(rate) or rate <= 0:
            continue
        cur = pair.split("_", 1)[1]
        src = (f"official peg: {FX_PEGS[cur]:g} {cur} per US dollar" if cur in FX_PEGS else
               used if used else
               "ECB reference rate (api.frankfurter.app); Yahoo Finance when the ECB feed fails that day" if cur in ECB_CURRENCIES
               else "Yahoo Finance daily close (the ECB does not publish this currency)")
        out["fx"].append(reg.add(fact(f"fx.{cur}", f"{cur} per US dollar", round(rate, 6), "per_usd", as_of=ts, source=src,
                                      currency=cur, page=f"{SITE_URL}/", extra={"usd_per_unit": round(1 / rate, 8)})))
    if vmap and vmap.get("fx"):
        dash = {f["id"][3:]: f for f in out["fx"]}
        for cur, x in sorted(vmap["fx"].items()):
            if cur == "USD" or not _num(x.get("usd_per_unit")) or cur not in dash:
                continue
            d = dash[cur]["usd_per_unit"]
            sx = str(x.get("source"))
            same_source = ("ECB" in sx and cur in ECB_CURRENCIES and cur not in FX_PEGS) or ("peg" in sx and cur in FX_PEGS)
            reg.check("timing" if same_source else "source", f"{cur}/USD: Dashboard vs Stock Analysis display rate",
                      d, x["usd_per_unit"], a_label="dashboard_usd_per_unit", b_label="stock_analysis_usd_per_unit", tol=5e-4,
                      why=("same source, fetched on different days" if same_source else
                           f"different sources: Dashboard {dash[cur]['source']}; Stock Analysis {sx} (unified at the next pipeline run)"))

    ind = (_load(data / "indices.json") or {})
    for reg_name, items in ((ind.get("data") or {}).get("par_region") or {}).items():
        for x in items:
            t = x.get("ticker")
            out["indices"].append(reg.add(fact(
                f"index.{t}", x.get("nom") or t, x.get("close"), "index", as_of=x.get("price_date"),
                source=f"Yahoo Finance {t}, last close", page=f"{SITE_URL}/",
                extra={"observation_date": x.get("price_date"), "previous_close_date": x.get("previous_price_date"),   # chg_pct runs between these two days
                       "region": reg_name, "quote_currency": x.get("native_devise"), "returns": {k: x.get(k) for k in ("chg_pct", "ret_1m", "ret_1y")}, "returns_unit": "fraction", "returns_currency": RETURNS_CURRENCY,
                       "above_200d_average": {1: True, 0: False}.get(x.get("above_dma200"))})))
    idx = {f["id"][6:]: f for f in out["indices"]}
    # Macro indicators read from the same Yahoo closes: the date of that close (14 Dec 2026 audit: they carried
    # only the time of the build). The curve is as old as the older of its two yields.
    for mid, tks in (("macro.vix", ["^VIX"]), ("macro.us_10y", ["^TNX"]), ("macro.us_3m", ["^IRX"]), ("macro.dxy", ["DX-Y.NYB"]),
                     ("macro.yield_curve_10y_3m", ["^TNX", "^IRX"]), ("rate.USD.10y.latest", ["^TNX"])):
        ds = [idx[t].get("observation_date") for t in tks if t in idx and idx[t].get("observation_date")]
        if len(ds) == len(tks):
            for f in out["indicators"] + out["rates"]:
                if f["id"] == mid and not f.get("observation_date"):
                    f["observation_date"] = f["as_of"] = min(ds)          # like the index itself: a close is dated by its session, not by the build
    # Same source and same snapshot table → must agree; a different fetch time → timing.
    if "DX-Y.NYB" in idx:
        reg.check("conflict", "DXY: macro card vs indices table (same snapshot)", mv.get("dxy"), idx["DX-Y.NYB"]["value"],
                  a_label="macro.dxy", b_label="index.DX-Y.NYB", tol=1e-4)
    for k, t in (("vix", "^VIX"), ("us_10y", "^TNX"), ("us_3m", "^IRX")):
        if t in idx and _num(mv.get(k)):
            reg.check("timing", f"{k}: macro card vs indices table", mv[k], idx[t]["value"], a_label=f"macro.{k}",
                      b_label=f"index.{t}", tol=1.5e-3, why="macro card (last calc run) vs index table (last snapshot, 2 decimals)")
    return out


def _macro_label(k: str) -> str:
    try:
        from ai_layer import MACRO_LABELS
        return MACRO_LABELS.get(k, k)
    except Exception:
        return k


def _rf_source(data: Path, ticker: str) -> str:
    r = _load(data / "stock" / f"{ticker}_report.json") or {}
    return rf_source_en(((r.get("drill_down") or {}).get("wacc_detail") or {}).get("rf_source"))


def rf_source_en(s: str | None, currency: str | None = None) -> str:
    """The valuation engine writes its risk-free source in French and points at its own macro.json;
    the registry says, in English, which series it is and that it was read on the valuation date."""
    s = str(s or "")
    m = re.match(r"^sainhe macro\.json (\w+)", s)
    if m:
        return f"{MACRO.get(m.group(1), ('', m.group(1)))[1]}, read from {SITE_URL}/data/macro.json on the valuation date"
    if s.startswith("PROXY"):
        why = "currency pegged to the US dollar" if "pegged" in s else f"no free 10-year government yield in {currency or 'this currency'}"
        return f"US 10-year Treasury yield (^TNX, from {SITE_URL}/data/macro.json) used as a proxy: {why}"
    return s or "valuation map"


# ───────────────────────────── sectors and watchlist ─────────────────────────────
def sector_facts(reg: Registry, data: Path) -> dict:
    sec = _load(data / "sectors.json") or {}
    days, before = ((sec.get("data") or {}).get(k) or {} for k in ("price_dates", "previous_price_dates"))
    sen = (_load(data / "rotation.json") or {}).get("data") or {}
    grid = sen.get("grid") or {}
    out = []
    for s in (sec.get("data") or {}).get("secteurs", []):
        regions = {}
        for rg, c in (s.get("regions") or {}).items():
            if not c:
                regions[rg] = None
                continue
            g = (grid.get(rg) or {}).get(s["nom"]) or {}
            if g:
                reg.check("conflict", f"{s['nom']} {rg}: ETF ticker, Sector Valuation vs Rotation box", c.get("ticker"), g.get("ticker"),
                          a_label="sectors", b_label="rotation")
                reg.check("conflict", f"{s['nom']} {rg}: 1-month return, Sector Valuation vs Rotation box", c.get("ret_1m"), g.get("ret_1m"),
                          a_label="sectors", b_label="rotation", tol=1e-6)
            regions[rg] = {"etf": c.get("ticker"), "close": c.get("close"),
                           "close_date": days.get(c.get("ticker")), "previous_close_date": before.get(c.get("ticker")),   # chg_pct runs between these two days
                           "returns": {k: c.get(k) for k in ("chg_pct", "ret_1m", "ret_3m", "ret_6m", "ret_1y")},
                           "returns_display": {k: display(c.get(k), "fraction") for k in ("chg_pct", "ret_1m", "ret_3m", "ret_6m", "ret_1y")},
                           "above_200d_average": {1: True, 0: False}.get(c.get("above_dma200")),
                           "alpha_vs_region": {k: g.get(k) for k in ("alpha_1m", "alpha_3m", "alpha_6m", "alpha_1y")} if g else None,
                           "mfi_signal": g.get("mfi_signal"), "obv_signal": g.get("obv_signal")}
        out.append({"sector": s["nom"], "regions": regions})
    b = sen.get("breadth") or {}
    return {"as_of": _reached(days.values()), "source": "Yahoo Finance daily closes of sector ETFs (day change in the quote currency, longer returns in US dollars)", "returns_unit": "fraction", "returns_currency": RETURNS_CURRENCY,
            "sectors": out, "breadth": {"above_200d": b.get("count_above"), "total": b.get("count_total"),
                                        "share_percent": b.get("pct"), "label": b.get("label")},
            "regime": sen.get("regime"), "term": "breadth"}


def watchlist_facts(reg: Registry, data: Path) -> dict:
    p = _load(data / "portfolio.json") or {}
    rows, days = [], []
    for x in (p.get("data") or {}).get("tickers", []):
        t = x.get("ticker")
        if t not in PRICE_SOURCES:          # GAZP: another source, frozen on purpose, says nothing about the fetch
            days.append(x.get("price_date"))
        f = fact(f"watchlist.{t}.close", f"{x.get('nom') or t} — last close ({t})", x.get("close"), "currency",
                 currency=x.get("native_devise"), as_of=x.get("price_date"),
                 source=f"Yahoo Finance close {t}" + (" (Moscow Exchange; source stopped)" if x.get("price_stale") else ""),
                 page=f"{SITE_URL}/", extra={"stale_source": bool(x.get("price_stale")),
                                              **({"reason": "No daily close has been collected for this company yet."} if x.get("close") is None else {})})
        f["display"] = display(x.get("close"), "per_share", x.get("native_devise"))
        reg.add(f)
        rows.append({"ticker": t, "name": x.get("nom"), "sector": x.get("secteur"), "close": f,
                     "close_date": x.get("price_date"), "previous_close_date": x.get("previous_price_date"),   # chg_pct runs between these two days
                     "returns": None if x.get("price_stale") else {k: x.get(k) for k in ("chg_pct", "ret_1m", "ret_3m", "ret_1y")},
                     "above_200d_average": {1: True, 0: False}.get(x.get("above_dma200")),
                     "momentum_label": (x.get("signal") or "").title() or None})
    return {"as_of": _reached(days), "returns_unit": "fraction", "returns_currency": RETURNS_CURRENCY, "momentum_label_definition": MOMENTUM_DEFINITION,
            "note": "The author's personal watchlist; he may or may not hold positions. Daily price series are not redistributed. "
                    "Day change in the quote currency; returns over a month or more in US dollars.",
            "rows": rows}


# ───────────────────────────── companies ─────────────────────────────
# fact → field of the valuation map or of the report whose emptiness explains it
FACT_FIELD = {"valuation.implied_growth": "implied_growth", "valuation.sgr": "sgr", "valuation.roic_latest": "sgr",
              "valuation.roic_years_above_wacc": "roic_years_above_wacc", "valuation.epv_per_share": "epv_per_share",
              "valuation.epv_vs_price": "epv_vs_price_pct", "valuation.common_rate.epv_per_share": "common_rate.epv_per_share",
              "valuation.common_rate.epv_vs_price": "common_rate.epv_vs_price_pct", "valuation.common_rate.implied_growth": "common_rate.implied_growth",
              "valuation.residual_earnings_per_share": "re_per_share", "health.net_debt_to_ebitda": "bloc_E_health.net_debt_ebitda",
              "health.interest_coverage": "bloc_E_health.interest_coverage", "health.current_ratio": "bloc_E_health.current_ratio"}


def company_facts(reg: Registry, data: Path, vmap: dict, watch: dict) -> tuple[list[dict], dict[str, dict]]:
    names = {t: w.get("nom", t) for t, w in WATCHLIST.items()}
    sectors = {t: w.get("secteur") for t, w in WATCHLIST.items()}
    wl = {r["ticker"]: r for r in watch.get("rows", [])}
    summary, files = [], {}
    vm_common = vmap.get("common_rate") or {}
    for row in sorted(vmap.get("rows", []), key=lambda r: r["ticker"]):
        t = row["ticker"]
        rep = _load(data / "stock" / f"{t}_report.json") or {}
        A, meta = rep.get("bloc_A_verdict") or {}, rep.get("meta") or {}
        dd = rep.get("drill_down") or {}
        wd = dd.get("wacc_detail") or {}
        cur = row.get("currency") or meta.get("reporting_currency")
        v_asof = vmap.get("as_of")
        acc = row.get("source") or meta.get("source") or "filings"
        page = f"{SITE_URL}/stock-analysis"
        P = f"company.{t}."
        no_value = {**(rep.get("missing_reasons") or {}), **(row.get("missing_reasons") or {})}   # reasons written by the engine (output/missing.py)
        fs = []

        def add(key, label, value, unit, **kw):
            kw.setdefault("as_of", v_asof)
            kw.setdefault("source", f"SAINHE valuation engine on {acc} accounts")
            kw.setdefault("page", page)
            if _nd(value) is None and not kw.get("note"):
                kw["note"] = no_value.get(FACT_FIELD.get(key))
            f = reg.add(fact(P + key, label, value, unit, **kw))
            fs.append(f)
            return f

        # identity
        add("fiscal_year_end", "Fiscal year end of the accounts used", row.get("fiscal_year_end") or meta.get("fiscal_year_end"), "date",
            source=acc)
        add("accounts_source", "Source of the accounts", acc, "text", source=acc)
        add("stale_financials", "Accounts older than 15 months", bool(row.get("stale_financials", meta.get("stale_financials"))), "category",
            source="SAINHE (fiscal year end vs today)", term="stale_financials")

        # prices: valuation (home listing, accounts currency) vs watchlist (its own listing)
        qt = meta.get("quote_ticker") or t
        pv = add("price.valuation", f"Share price used in the valuation ({qt})", _vm(row, "price", "prix"), "per_share", currency=cur,
                 as_of=meta.get("price_date") or v_asof, source=f"Yahoo Finance close {qt}" + (
                     f", converted from {meta.get('listing_currency')} at {meta.get('fx_listing_to_reporting')}"
                     if meta.get("listing_currency") and meta.get("listing_currency") != cur else ""),
                 term="home_listing", extra={"listing": qt, "adr_ratio": meta.get("adr_ratio")})
        reg.check("conflict", f"{t}: price in the valuation map vs the company report", _vm(row, "price", "prix"), A.get("prix"),
                  a_label="valuation_map", b_label="report", tol=1e-6)
        w = wl.get(t)
        if w and _num(w["close"]["value"]):
            wc = w["close"]
            same_listing = qt == t and (wc.get("currency") or "USD") == cur
            f = add("price.watchlist", f"Last close on the Dashboard watchlist ({t})", wc["value"], "per_share",
                    currency=wc.get("currency"), as_of=wc["as_of"], source=wc["source"], term="home_listing", page=f"{SITE_URL}/",
                    note=None if same_listing else (f"Different security from price.valuation: {t} trades in {wc.get('currency')}, "
                                                    f"the valuation uses {qt} in {cur}" +
                                                    (f"; 1 ADR = {meta.get('adr_ratio'):g} shares" if _num(meta.get("adr_ratio")) and meta.get("adr_ratio") != 1 else "")
                                                    + "."),
                    extra={"listing": t})
            if same_listing and f["as_of"] == pv["as_of"]:
                reg.check("conflict", f"{t}: same listing, same date, watchlist vs valuation price", pv["value"], f["value"],
                          a_label="valuation", b_label="watchlist", tol=0.01)
            elif not same_listing:
                reg.check("listing", f"{t}: watchlist {t} ({wc.get('currency')}) vs valuation {qt} ({cur})", f["value"], pv["value"],
                          a_label="watchlist", b_label="valuation", why="two listings, published as price.watchlist and price.valuation")

        # valuation
        rd = A.get("reverse_dcf") or {}
        reg.check("conflict", f"{t}: implied growth, map vs report", row.get("implied_growth"), rd.get("implied_g"),
                  a_label="valuation_map", b_label="report", tol=1e-5)
        reg.check("conflict", f"{t}: WACC, map vs report", row.get("wacc"), wd.get("wacc"), a_label="valuation_map", b_label="report", tol=1e-5)
        reg.check("conflict", f"{t}: EPV per share, map vs report", row.get("epv_per_share"), (A.get("EPV") or {}).get("epv_per_share"),
                  a_label="valuation_map", b_label="report", tol=1e-5)
        ri = rd.get("inputs") or {}
        add("valuation.implied_growth", "Implied growth (reverse DCF): perpetual FCF growth the price assumes", row.get("implied_growth"),
            "fraction", term="implied_growth", method="EV = FCF × (1 + g) / (WACC − g), solved for g",
            extra={"inputs": {"ev": ri.get("ev"), "fcf_adj": ri.get("fcf_adj"), "wacc": ri.get("wacc"), "fcf_basis": ri.get("fcf_basis"),
                              "fcf_years": ri.get("fcf_years"), "currency": cur}})
        lq = row.get("last_quarters") or last_quarters.last_quarters(row, rep)
        add("valuation.implied_growth_last_quarters", "Implied growth on the free cash flow of the last four quarters (valuation.implied_growth uses the last fiscal year)", lq.get("implied_growth"),
            "fraction", term="implied_growth", method="EV = FCF × (1 + g) / (WACC − g), solved for g; same EV and WACC as valuation.implied_growth", note=lq.get("why"),
            extra={"inputs": {"fcf_adj": lq.get("fcf_adj"), "period_end": lq.get("period_end"), "currency": cur}})
        sg = A.get("SGR") or {}
        f_sgr = add("valuation.sgr", "Sustainable growth (ROIC × net reinvestment rate)", None if row.get("sgr_status") == "n/m" else row.get("sgr"),
            "fraction", term="sgr", method="SGR = ROIC × net reinvestment rate",
            note=(f"n/m: {row.get('sgr_nm_reason', '').replace('_', ' ')} (computed {display(row.get('sgr'), 'fraction')})"
                  if row.get("sgr_status") == "n/m" else None),
            extra={"status": row.get("sgr_status"), "net_reinvestment_rate": sg.get("rr"), "roic": sg.get("roic")})
        if row.get("sgr_status") == "n/m":
            f_sgr["display"] = "n/m (not meaningful)"
        add("valuation.roic_latest", f"ROIC, fiscal year {rep.get('fiscal_year')}", sg.get("roic"), "fraction", term="roic")
        add("valuation.roic_years_above_wacc", "Fiscal years with ROIC above WACC (of the last ten available)",
            row.get("roic_years_above_wacc"), "text", term="roic", extra={"roic_by_year": row.get("roic_by_year"), "roic_by_year_unit": "fraction"})
        add("valuation.wacc", "WACC", row.get("wacc"), "fraction", term="wacc",
            method="E/(D+E) × ke + D/(D+E) × kd × (1 − t)",
            extra={"ke": wd.get("ke"), "kd": wd.get("kd"), "tax_rate": wd.get("tax_rate"), "equity_value": wd.get("E"),
                   "debt": wd.get("D"), "currency": cur})
        add("valuation.cost_of_equity", "Cost of equity (ke)", wd.get("ke"), "fraction", term="cost_of_equity", method="rf + beta × ERP")
        add("valuation.risk_free_rate", f"Risk-free rate used ({wd.get('rf_currency') or row.get('rf_currency')})", row.get("rf"), "fraction",
            source=rf_source_en(wd.get("rf_source"), row.get("rf_currency")), term="risk_free_rate",
            note=(("US 10-year adjusted for the inflation gap (Fisher, IMF realised inflation): no free 10-year yield in this currency"
                   if wd.get("rf_proxy_reason") == "inflation_differential" else
                   "US 10-year used as a proxy (currency pegged to the dollar)" if wd.get("rf_proxy_reason") == "usd_peg" else
                   "US 10-year used as a proxy (no free 10-year yield in this currency)") if row.get("rf_proxy") else None),
            extra={"rf_currency": row.get("rf_currency"), "proxy": bool(row.get("rf_proxy"))})
        add("valuation.erp", "Equity risk premium", wd.get("erp"), "fraction", source=wd.get("erp_source") or "Damodaran",
            source_url=wd.get("erp_url"), term="erp", as_of=wd.get("erp_date") or v_asof)
        add("valuation.beta", "Beta (Blume-adjusted, vs MSCI World)", wd.get("beta"), "ratio", source=wd.get("beta_source") or "SAINHE",
            term="beta", extra={"beta_raw": wd.get("beta_raw")})
        add("valuation.epv_per_share", "Earnings power value per share (no growth)", row.get("epv_per_share"), "per_share", currency=cur,
            term="epv", method="EBIT_adj × (1 − t) / WACC − net debt − minority interests + holdings in other companies, per diluted share")
        add("valuation.epv_vs_price", "EPV per share vs price (positive = price below the no-growth value)", _vm(row, "epv_vs_price_pct", "ecart_pct"),
            "fraction", term="epv", method="EPV per share / price − 1")
        add("valuation.no_growth_multiple", "No-growth multiple: 1 / WACC", row.get("no_growth_multiple"), "multiple", term="epv",
            method="1 / WACC — what one unit of after-tax operating income is worth with zero growth")
        cr, crt = row.get("common_rate"), vm_common
        if isinstance(cr, dict) and crt.get("rf") is not None:
            why = (f"same company with its {row.get('rf_currency')} risk-free rate replaced by the common {crt.get('currency')} rate "
                   f"({display(crt.get('rf'), 'fraction')}) in the cost of equity and of debt; beta, debt and tax unchanged — the view "
                   "in which companies reporting in different currencies can be ranked")
            add("valuation.common_rate.wacc", "WACC at the common risk-free rate", cr.get("wacc"), "fraction", term="wacc", method=why)
            add("valuation.common_rate.epv_per_share", "EPV per share at the common risk-free rate", cr.get("epv_per_share"), "per_share",
                currency=cur, term="epv", method=why)
            add("valuation.common_rate.epv_vs_price", "EPV per share vs price at the common risk-free rate", cr.get("epv_vs_price_pct"),
                "fraction", term="epv", method=why)
            add("valuation.common_rate.implied_growth", "Implied growth at the common risk-free rate", cr.get("implied_growth"), "fraction",
                term="implied_growth", method=why)
        add("valuation.residual_earnings_per_share", "Residual earnings value per share", row.get("re_per_share"), "per_share",
            currency=cur, term="residual_earnings")
        cons = A.get("consensus") or {}
        if cons.get("available"):
            add("consensus.target_median", "Analyst consensus: median 12-month target", cons.get("target_median"), "per_share",
                currency=cur, source="Yahoo Finance analyst consensus (external opinion)", term="consensus",
                extra={"target_mean": cons.get("target_mean"), "target_high": cons.get("target_high"), "target_low": cons.get("target_low"),
                       "n_analysts": cons.get("n_analysts"), "dispersion": cons.get("dispersion")})
        nd = dd.get("net_debt_detail") or {}
        add("balance.net_debt", f"Net debt, fiscal year {nd.get('fy')}", nd.get("net_debt"), "currency", currency=cur, term="net_debt",
            source=acc, method="long-term debt + short-term debt + finance leases − cash")
        mi = dd.get("minority_detail") or {}
        add("balance.minority_interests", f"Minority interests, fiscal year {mi.get('fy')}", mi.get("value"), "currency", currency=cur, term="minority_interests",
            source=acc, method="line of the balance sheet, at book value" if mi.get("source") == "filed" else "no such line this year: total assets − liabilities − shareholders' equity")
        E = rep.get("bloc_E_health") or {}
        add("health.net_debt_to_ebitda", "Net debt / EBITDA", E.get("net_debt_ebitda"), "multiple", source=acc)
        add("health.interest_coverage", "Interest coverage (EBIT / interest expense)", E.get("interest_coverage"), "multiple", source=acc)
        add("health.current_ratio", "Current ratio", E.get("current_ratio"), "ratio", source=acc)
        C = rep.get("bloc_C_dupont") or {}
        if C.get("available"):
            add("dupont.rnoa", f"Return on net operating assets, fiscal year {C.get('fy')}", C.get("RNOA"), "fraction", term="dupont", source=acc)
            add("dupont.roe", f"Return on equity (DuPont), fiscal year {C.get('fy')}", C.get("ROE_dupont"), "fraction", term="dupont", source=acc)

        # filings: every line with its XBRL tag and filing
        fin = []
        for key, sm in (dd.get("source_map_per_tag") or {}).items():
            if not isinstance(sm, dict):
                continue
            f = reg.add(fact(P + f"financials.{key}", f"{FINANCIAL_LABELS.get(key, key)}, fiscal year {sm.get('fiscal_year')}",
                             sm.get("value"), "count" if key.startswith("shares") else ("per_share" if key == "eps_diluted" else "currency"),
                             currency=None if key.startswith("shares") else sm.get("unit"), as_of=sm.get("end_date"),
                             source=f"{sm.get('filing_form') or acc} — XBRL {sm.get('xbrl_tag')}" if sm.get("xbrl_tag") else acc,
                             source_url=sm.get("edgar_filing_url"),
                             extra={k: sm.get(k) for k in ("fiscal_year", "accession", "xbrl_tag") if sm.get(k)}))
            fin.append(f)

        flags = [{"id": x.get("id"), "severity": x.get("severity"), "title": FLAG_TITLES.get(x.get("id"), str(x.get("id")).replace("_", " ")),
                  "details": x.get("details") or {}} for x in rep.get("bloc_B_flags") or []]
        files[t] = {"schema": SCHEMA_VERSION, "entity": "company", "ticker": t, "name": names.get(t, t), "sector": sectors.get(t),
                    "currency": cur, "accounts": acc, "as_of": {"valuation": iso(v_asof), "price": pv["as_of"],
                                                                 "fiscal_year_end": row.get("fiscal_year_end")},
                    "page": page, "markdown": f"{SITE_URL}/stock/{t}.md", "audit_trail": f"{SITE_URL}/data/stock/{t}_report.json",
                    "filings_index": dd.get("edgar_filings_index"), "facts": fs, "financials": fin, "flags": flags,
                    "disclaimer": DISCLAIMER}
        summary.append({"ticker": t, "name": names.get(t, t), "sector": sectors.get(t), "currency": cur, "accounts": acc,
                        "price": pv["display"], "price_listing": qt,
                        "implied_growth": display(row.get("implied_growth"), "fraction"),
                        "implied_growth_last_quarters": display((row.get("last_quarters") or {}).get("implied_growth"), "fraction"),
                        "sgr": "n/m" if row.get("sgr_status") == "n/m" else display(row.get("sgr"), "fraction"),
                        "roic_years_above_wacc": row.get("roic_years_above_wacc"), "wacc": display(row.get("wacc"), "fraction"),
                        "epv_vs_price": display(_vm(row, "epv_vs_price_pct", "ecart_pct"), "fraction"),
                        "epv_vs_price_common_rate": display((row.get("common_rate") or {}).get("epv_vs_price_pct")
                                                            if isinstance(row.get("common_rate"), dict) else None, "fraction"),
                        "flags": [f["id"] for f in flags],
                        "url": f"/data/facts/company/{_safe(t)}.json"})
    return summary, files


def _vm(row: dict, key: str, legacy: str):
    """Champ de valuation_map.json, schéma 2.x, avec repli sur le nom 1.x (prix, ecart_pct)."""
    v = row.get(key)
    return row.get(legacy) if v is None else v


def _safe(t: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", t)


# ───────────────────────────── schema and validation (no third-party library) ─────────────────────────────
FACT_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": f"{SITE_URL}/data/facts/facts.schema.json",
    "title": "SAINHE fact",
    "type": "object",
    "required": ["id", "label", "value", "unit", "display", "as_of", "source"],
    "properties": {
        "id": {"type": "string", "pattern": r"^[A-Za-z0-9_.^=\-]+$"},
        "label": {"type": "string", "minLength": 1},
        "value": {"type": ["number", "string", "boolean", "null"]},
        "unit": {"type": "string", "enum": sorted(UNITS)},
        "display": {"type": "string"},
        "as_of": {"type": ["string", "null"]},
        "source": {"type": "string", "minLength": 1},
        "currency": {"type": "string"},
        "source_url": {"type": "string"},
        "method": {"type": "string"},
        "term": {"type": "string"},
        "page": {"type": "string"},
        "note": {"type": "string"},
    },
}
_JS_TYPES = {"number": lambda v: _num(v), "string": lambda v: isinstance(v, str), "boolean": lambda v: isinstance(v, bool),
             "null": lambda v: v is None}


def validate(f: dict) -> list[str]:
    errs = [f"missing {k}" for k in FACT_SCHEMA["required"] if k not in f]
    for k, rule in FACT_SCHEMA["properties"].items():
        if k not in f:
            continue
        v = f[k]
        types = rule["type"] if isinstance(rule["type"], list) else [rule["type"]]
        if not any(_JS_TYPES[t](v) for t in types):
            errs.append(f"{k}: type {type(v).__name__} not in {types}")
        elif "enum" in rule and v not in rule["enum"]:
            errs.append(f"{k}: {v!r} not an allowed unit")
        elif "pattern" in rule and isinstance(v, str) and not re.match(rule["pattern"], v):
            errs.append(f"{k}: {v!r} does not match {rule['pattern']}")
        elif rule.get("minLength") and isinstance(v, str) and len(v) < rule["minLength"]:
            errs.append(f"{k}: empty")
    terms = {g["term"] for g in GLOSSARY}
    if f.get("term") and f["term"] not in terms:
        errs.append(f"term {f['term']!r} not in the glossary")
    return errs


# ───────────────────────────── build ─────────────────────────────
def build(out: Path, ts_render: str, stock_live: bool, fx_rows: list[tuple] | None = None) -> dict:
    out = Path(out)
    data = out / "data"
    dest = data / "facts"
    if dest.exists():
        for p in sorted(dest.rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
    (dest / "company").mkdir(parents=True, exist_ok=True)

    reg = Registry()
    vmap = _load(data / "stock" / "valuation_map.json") if stock_live else None
    market = market_facts(reg, data, fx_rows, vmap)
    sectors = sector_facts(reg, data)
    watch = watchlist_facts(reg, data)
    summary, files = company_facts(reg, data, vmap, watch) if vmap else ([], {})

    errors = [f"{f['id']}: {e}" for f in reg.facts.values() for e in validate(f)]
    if errors:
        raise FactConflict("facts schema: " + "; ".join(errors[:20]))

    gen = iso(ts_render)
    write = lambda name, obj: (dest / name).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    write("market.json", {"schema": SCHEMA_VERSION, "as_of": _market_asof(data, market),
                          "disclaimer": DISCLAIMER, **market})
    write("sectors.json", {"schema": SCHEMA_VERSION, "disclaimer": DISCLAIMER, **sectors})
    write("watchlist.json", {"schema": SCHEMA_VERSION, "disclaimer": DISCLAIMER, **watch})
    write("companies.json", {"schema": SCHEMA_VERSION, "as_of": iso(vmap.get("as_of")) if vmap else None, "disclaimer": DISCLAIMER,
                             "out_of_scope": (vmap or {}).get("out_of_scope") or {}, "companies": summary})
    for t, obj in files.items():
        write(f"company/{_safe(t)}.json", obj)
    write("glossary.json", {"schema": SCHEMA_VERSION, "terms": GLOSSARY})
    write("facts.schema.json", FACT_SCHEMA)

    datasets = {
        "market": {"url": "/data/facts/market.json", "as_of": _market_asof(data, market), "stale_after_hours": STALE_AFTER_HOURS["market"]},
        "sectors": {"url": "/data/facts/sectors.json", "as_of": sectors.get("as_of"), "stale_after_hours": STALE_AFTER_HOURS["sectors"]},
        "watchlist": {"url": "/data/facts/watchlist.json", "as_of": watch.get("as_of"), "stale_after_hours": STALE_AFTER_HOURS["watchlist"]},
    }
    if vmap:
        datasets["valuation"] = {"url": "/data/facts/companies.json", "as_of": _valuation_asof(files) or iso(vmap.get("as_of")),
                                 "stale_after_hours": STALE_AFTER_HOURS["valuation"]}
    for k, x in lines_report(gen, data, market, files).items():
        if k in datasets:
            datasets[k]["lines"] = x
    gate_report = {k: v for k, v in reg.report.items()}
    manifest = {"schema": SCHEMA_VERSION, "site": SITE_URL, "generated": gen, "disclaimer": DISCLAIMER, "units": UNITS,
                "datasets": datasets, "lines_rule": LINES_RULE, "companies": sorted(files), "indicators": [f["id"] for f in market["indicators"]],
                "rates": [f["id"] for f in market["rates"]], "fx": [f["id"] for f in market["fx"]],
                "indices": [f["id"] for f in market["indices"]], "glossary_terms": [g["term"] for g in GLOSSARY],
                "n_facts": len(reg.facts), "consistency": {
                    "conflicts": len(gate_report["conflicts"]), "timing": gate_report["timing"],
                    "listing": gate_report["listing"], "source": gate_report["source"],
                    "rule": "One id = one value. A concept seen at two dates, on two listings or from two sources is published "
                            "as two ids, each with its as_of, listing and source."}}
    write("manifest.json", manifest)
    gate(gate_report)
    return {"facts": len(reg.facts), "companies": len(files), "conflicts": len(gate_report["conflicts"]),
            "timing": len(gate_report["timing"]), "listing": len(gate_report["listing"]), "source": len(gate_report["source"])}


# ───────────────────────────── the lines of a dataset that stand still ─────────────────────────────
LINES_RULE = ("lines counts, at this build, the lines whose last close or reading is older than stale_after_hours (older_than_limit), and names them. "
              "late: another line of the same market has a newer close, or the wait is longer than that market was ever shut in the last 400 days, "
              "or the source of a reading has not answered since; a null date is an unknown one. market_quiet: no line of the same market has a newer "
              "close and the wait is no longer than that, as on a holiday. frozen_on_purpose: the source stopped, the last price is kept with its date. "
              "without_value: no figure to date, published as N/D.")
MARKET_OF = {"^FCHI": "PA", "^GDAXI": "DE", "^FTSE": "L", "^N225": "T", "^HSI": "HK", "^NSEI": "NS", "^GSPTSE": "TO", "^AXJO": "AX", "^SSMI": "SW",
             "BTC-USD": "crypto", "SZ": "SS", "IL": "L"}       # an index trades with its shares, Shenzhen with Shanghai


def _market_of(ticker: str) -> str:
    place = ticker.rsplit(".", 1)[1] if "." in ticker else "US"
    return MARKET_OF.get(ticker) or MARKET_OF.get(place, place)


def lines_report(now: str, data: Path, market: dict, files: dict) -> dict[str, dict]:
    """One dead line does not make a set old, and a set that reads fresh does not say that all its lines are: each set names its own.
    No calendar is guessed: a market that is shut is told from a dead source by the closes of its other lines, then by how long it was
    ever shut in the past year (two days are added: the close is read the night after, and a holiday can be a day longer than last year)."""
    load = lambda f: (_load(data / f"{f}.json") or {}).get("data") or {}
    index = [x for r in (load("indices").get("par_region") or {}).values() for x in r]
    watch, sec = load("portfolio").get("tickers") or [], load("sectors")
    funds = {c["ticker"]: c.get("close") for s in sec.get("secteurs") or [] for c in (s.get("regions") or {}).values() if c}
    etf = [{"ticker": t, "close": v, "price_date": (sec.get("price_dates") or {}).get(t)} for t, v in funds.items()]
    newest, shut = {}, {}
    for x in index + watch + etf:
        m, d, k = _market_of(x["ticker"]), x.get("price_date"), x.get("longest_closure_days")
        if d and x.get("close") is not None:
            newest[m] = max(newest.get(m, d), d)
        if k:
            shut[m] = min(shut.get(m, k), k)          # a hole in one history is not a closure

    def at(d):
        try:
            return datetime.fromisoformat((f"{d}T23:59:59Z" if len(d) == 10 else d).replace("Z", "+00:00"))      # a plain date counts to its end, as in edge/core.js
        except (TypeError, ValueError):
            return None                   # no date, or one that cannot be read: unknown, so late

    def report(name, lines):
        out = {"late": [], "market_quiet": [], "frozen_on_purpose": []}
        for i, d, m, v in lines:
            t = at(d)
            if v is None or (t and (at(now) - t).total_seconds() <= STALE_AFTER_HOURS[name] * 3600):
                continue
            closed = t and m and newest.get(m, d) <= d and not (m in shut and (at(now).date() - t.date()).days > shut[m] + 2)
            out["frozen_on_purpose" if i in PRICE_SOURCES else "market_quiet" if closed else "late"].append({"id": i, "as_of": d})
        return {"total": sum(v is not None for *_, v in lines), "older_than_limit": sum(map(len, out.values())), **out,
                "without_value": [i for i, _, _, v in lines if v is None]}

    closes = lambda rows, p="": [(p + x["ticker"], iso(x.get("price_date")), _market_of(x["ticker"]), x.get("close")) for x in rows]
    macro, fx = load("macro"), {f["id"]: f for f in market["fx"]}
    read = [(f["id"], iso((macro.get(f["id"][6:]) or {}).get("read_at")), None, f["value"]) for f in market["indicators"]
            if (macro.get(f["id"][6:]) or {}).get("read_at") or f["value"] is None or len(f["as_of"] or "") != 10]      # the others are dated by the close of an index, counted there
    rates = [(i, fx[i]["as_of"] if i in fx else None, None, fx[i]["value"] if i in fx else None)
             for i in sorted({f"fx.{p.split('_', 1)[1]}" for p in FX_SOURCES} | set(fx)) if i[3:] not in FX_PEGS]        # a peg is a constant, it is not read
    prices = [(t, f["as_of"], _market_of(f.get("listing") or t), f["value"]) for t, c in files.items() for f in c["facts"] if f["id"].endswith(".price.valuation")]
    return {"market": report("market", closes(index, "index.") + rates + read), "sectors": report("sectors", closes(etf)),
            "watchlist": report("watchlist", closes(watch)), "valuation": report("valuation", prices)}


def _market_asof(data: Path, market: dict):
    """The market set is as old as the slowest of its three fetches: closes of the indices, exchange rates, macro readings. Taking the
    newest of all let the exchange rates of the day hide dead prices (review of 22 Dec 2026), and one live currency hid the others.
    macro.json's own as_of is the hour of the build and an official peg is a constant: neither says anything about a fetch."""
    macro = ((_load(data / "macro.json") or {}).get("data") or {}).items()
    empty = {f["id"][6:] for f in market["indicators"] if f["value"] is None}       # nothing was read there, whatever the hour of the row
    parts = [_reached(f.get("observation_date") for f in market["indices"] if f["value"] is not None),
             _reached(f["as_of"] for f in market["fx"] if f["id"][3:] not in FX_PEGS),
             _reached(m.get("read_at") for k, m in macro if k not in empty) or _newest(f.get("observation_date") for f in market["indicators"])]
    have = [p for p, group in zip(parts, (market["indices"], market["fx"], market["indicators"])) if group]       # a group without any date: unknown, so stale
    return None if not have or None in have else min(have, key=lambda p: p + "T23:59:59Z" if len(p) == 10 else p)


def gate(report: dict):
    for kind in ("timing", "listing", "source"):
        for x in report[kind]:
            log.info("facts %s: %s", kind, x)
    if report["conflicts"]:
        msg = "facts gate: the same fact has two values →\n  " + "\n  ".join(json.dumps(c, ensure_ascii=False) for c in report["conflicts"])
        if os.getenv("FACTS_GATE", "block").strip().lower() == "warn":
            log.warning("%s\n(FACTS_GATE=warn: published anyway)", msg)
        else:
            raise FactConflict(msg + "\nFix the source, or set FACTS_GATE=warn to publish anyway.")

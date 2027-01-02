"""Tests de validation — chaque formule vérifiée contre les valeurs calculées à la main
(cf. docstring de tests/fixtures/testco.py). Règle Phase 1 du prompt :
'le Net Debt doit matcher au million près' → ici au centime, fixture déterministe.
"""
from __future__ import annotations
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Tests hermétiques : pas d'appel réseau pour le taux sans risque (valeurs attendues
# calculées à la main avec config.DEFAULT_RISK_FREE = 4,2 %).
os.environ["SAINHE_RF_LIVE"] = "0"

from edgar.xbrl_parser import parse_companyfacts
from compute import metrics, valuation, dupont, buffett, scores
from compute.adjustments import adjust
from output import report_builder
from tests.fixtures.testco import testco_companyfacts, badco_companyfacts

PASS, FAIL = 0, 0


def check(name, got, expected, tol=1e-2):
    global PASS, FAIL
    ok = (got is not None and expected is not None and abs(got - expected) <= tol)
    if ok:
        PASS += 1
        print(f"  ✓ {name}: {got:.4f}")
    else:
        FAIL += 1
        print(f"  ✗ {name}: got={got} expected={expected}")


def check_true(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1; print(f"  ✓ {name}")
    else:
        FAIL += 1; print(f"  ✗ {name}")


print("=" * 60)
print("TESTCO — formules de base")
print("=" * 60)
cd = parse_companyfacts("TESTCO", 999999, testco_companyfacts())
m = metrics.derive(cd, 2023)

check("Net Debt ASC842 (300+30+15-100-20 placements CT)", m["net_debt"], 225.0)
check("EBITDA (250+50)", m["ebitda"], 300.0)
check("Effective tax (46/230)", m["effective_tax_rate"], 0.20)
check("NOPAT (250×0.8)", m["nopat"], 200.0)
check("Invested Capital (700+225)", m["invested_capital"], 925.0)
check("ROIC (200/925)", m["roic"], 200.0 / 925.0, tol=1e-4)
check("FCF brut (260-70)", m["fcf_brut"], 190.0)
check("FCF ajusté SBC (190-25)", m["fcf_adj"], 165.0)
check("Owner Earnings (260-50-25)", m["owner_earnings"], 185.0)
check("Gross Margin (400/1000)", m["gross_margin"], 0.40, tol=1e-4)
check("Interest Coverage (250/20)", m["interest_coverage"], 12.5)
check("OCF/NI (260/184)", m["ocf_ni"], 260.0 / 184.0, tol=1e-4)
check("DSO (120/1000×365)", m["dso"], 43.8)
check("CCC (43.8+48.67-54.75)", m["ccc"], 43.8 + 80/600*365 - 90/600*365, tol=0.1)

print("\nReformulation Penman")
ref = m["reformulation"]
check("FA (100+20)", ref["FA"], 120.0)
check("FO (300+30+15)", ref["FO"], 345.0)
check("NOA (1380-455)", ref["NOA"], 925.0)
check("NFO (345-120)", ref["NFO"], 225.0)
check("Equity check (NOA-NFO-Equity=0)", ref["equity_check"], 0.0)

print("\nAdvanced DuPont")
d = dupont.advanced_dupont(cd, 2023)
check("RNOA (200/925)", d["RNOA"], 200.0 / 925.0, tol=1e-4)
check("FLEV (225/700)", d["FLEV"], 225.0 / 700.0, tol=1e-4)
check("NBC (20×0.8/225)", d["NBC"], 16.0 / 225.0, tol=1e-4)
check("ROE dupont ≈ ROE direct", d["coherence_gap"], 0.0, tol=1e-3)

print("\nInstance XBRL d'un dépôt (companyfacts en retard)")
from edgar import instance as _inst
_xml = """<xbrl xmlns="http://www.xbrl.org/2003/instance" xmlns:iso4217="http://www.xbrl.org/2003/iso4217"
 xmlns:ifrs-full="https://xbrl.ifrs.org/taxonomy/2025-03-27/ifrs-full" xmlns:xbrldi="http://xbrl.org/2006/xbrldi">
 <context id="FY25"><entity><identifier scheme="x">1</identifier></entity><period><startDate>2025-01-01</startDate><endDate>2025-12-31</endDate></period></context>
 <context id="I25"><entity><identifier scheme="x">1</identifier></entity><period><instant>2025-12-31</instant></period></context>
 <context id="SEG"><entity><identifier scheme="x">1</identifier><segment><xbrldi:explicitMember dimension="a">b</xbrldi:explicitMember></segment></entity><period><instant>2025-12-31</instant></period></context>
 <unit id="TWD"><measure>iso4217:TWD</measure></unit>
 <ifrs-full:Revenue contextRef="FY25" unitRef="TWD" decimals="-6">3809000000000</ifrs-full:Revenue>
 <ifrs-full:Assets contextRef="I25" unitRef="TWD" decimals="-6">7000000000000</ifrs-full:Assets>
 <ifrs-full:Assets contextRef="SEG" unitRef="TWD" decimals="-6">1</ifrs-full:Assets>
</xbrl>"""
_ex = _inst.parse_instance(_xml, "0001628280-26-025362", "20-F")
_rev = _ex["ifrs-full"]["Revenue"]["units"]["TWD"][0]
check("instance : chiffre d'affaires lu", _rev["val"], 3.809e12, tol=1)
check_true("instance : période annuelle conservée", _rev["start"] == "2025-01-01" and _rev["end"] == "2025-12-31")
check_true("instance : fait dimensionnel écarté", len(_ex["ifrs-full"]["Assets"]["units"]["TWD"]) == 1)
_subs = {"filings": {"recent": {"form": ["6-K", "20-F"], "accessionNumber": ["a", "0001628280-26-025362"],
                                "reportDate": ["2026-09-30", "2025-12-31"], "isXBRL": [0, 1]}}}
check_true("instance : dépôt annuel plus récent détecté", (_inst.newer_annual_filing(_subs, ("20-F",), 2024) or {}).get("accn") == "0001628280-26-025362")
check_true("instance : rien si companyfacts est à jour", _inst.newer_annual_filing(_subs, ("20-F",), 2025) is None)
_cx = _xml.replace('<ifrs-full:Revenue', '<de:LongTermDebtAndFinanceLeasesNoncurrent xmlns:de="http://www.deere.com/20251102" contextRef="I25" unitRef="TWD">42000</de:LongTermDebtAndFinanceLeasesNoncurrent><ifrs-full:Revenue')
_cf = _inst.custom_facts(_cx, {"LongTermDebtAndFinanceLeasesNoncurrent"})
check("instance : élément propre à la société lu (Deere)", _cf["LongTermDebtAndFinanceLeasesNoncurrent"]["2025-12-31"][0], 42000.0)
check_true("instance : éléments standards ignorés par custom_facts", "Revenue" not in _cf)

print("\nSource secondaire Yahoo (relevés simulés, sans réseau)")
import pandas as _pd
from secondary import yahoo_statements as _ys
_cols = [_pd.Timestamp("2025-12-31"), _pd.Timestamp("2024-12-31")]
_frames = {"income": _pd.DataFrame({_cols[0]: [100.0, 30.0, 20.0, 5.0], _cols[1]: [90.0, 27.0, float("nan"), 4.0]},
                                   index=["Total Revenue", "Operating Income", "Pretax Income", "Tax Provision"]),
           "balance": _pd.DataFrame({_cols[0]: [12.0], _cols[1]: [10.0]}, index=["Cash And Cash Equivalents"]),
           "cashflow": _pd.DataFrame({_cols[0]: [25.0, -8.0], _cols[1]: [22.0, -7.0]}, index=["Operating Cash Flow", "Capital Expenditure"])}
_ycd = _ys.company_from_frames("ROP.SW", _frames, "CHF")
check("Yahoo : chiffre d'affaires 2025", _ycd.value("revenue", 2025), 100.0)
check("Yahoo : capex positif (signe Yahoo négatif)", _ycd.value("capex", 2025), 8.0)
check_true("Yahoo : NaN → année absente (pas de 0)", _ycd.value("pretax_income", 2024) is None)
check_true("Yahoo : devise des comptes et tag tracés", _ycd.reporting_currency() == "CHF"
           and _ycd.latest("revenue").tag == "yahoo:Total Revenue")

print("\nDette nette — règles des tags (CompanyData minimal)")
from edgar.xbrl_parser import CompanyData as _CD, DataPoint as _DP
def _cd(series):
    c = _CD(ticker="T", cik=0)
    for name, vals in series.items():
        c.series[name] = {y: _DP(value=v[0] if isinstance(v, tuple) else v, fy=y, end=f"{y}-12-31", accn="a",
                                 tag=v[1] if isinstance(v, tuple) else "Tag") for y, v in vals.items()}
    return c
_base = {"revenue": {2024: 100.0, 2025: 110.0}, "st_debt": {2024: 5.0, 2025: 5.0}, "cash": {2024: 20.0, 2025: 30.0}}
_d1 = metrics.net_debt_detail(_cd({**_base, "lt_debt": {2024: 50.0}}), 2025)
check_true("dette LT publiée avant mais pas en 2025 → dette nette N/D", _d1["net_debt"] is None)
_d2 = metrics.net_debt_detail(_cd({**_base, "lt_debt": {2024: 50.0, 2025: 60.0}, "st_investments": {2024: 7.0}}), 2025)
check("placements CT absents en 2025 → non déduits (60+5−30)", _d2["net_debt"], 35.0)
check_true("placements CT absents → signalés non déduits", _d2["st_investments_deducted"] is False)
_d3 = metrics.net_debt_detail(_cd({**_base, "lt_debt": {2025: (60.0, "de:LongTermDebtAndFinanceLeasesNoncurrent")},
                                   "finance_lease_liab": {2025: 9.0}, "st_investments": {2025: 4.0}}), 2025)
check("tag « …AndFinanceLeases… » : leases pas comptés deux fois (60+5−30−4)", _d3["net_debt"], 31.0)
_d4 = metrics.net_debt_detail(_cd(_base), 2025)
check("dette LT jamais publiée → 0 (5−30)", _d4["net_debt"], -25.0)

print("\nContrôles de cohérence (coherence.py)")
import coherence as _coh
_rep = {"fiscal_year": 2025, "drill_down": {"three_statement_10y": {
    "total_assets": {"2025": 100.0}, "total_liabilities": {"2025": 60.0}, "equity": {"2025": 38.0},
    "revenue": {"2025": 50.0}, "cogs": {"2025": 30.0}, "gross_profit": {"2025": 20.0},
    "net_income": {"2025": 10.0}, "eps_diluted": {"2025": 2.0}, "shares_diluted": {"2025": 4.0},
    "cash": {"2025": 5.0}, "current_assets": {"2025": 40.0},
    "lt_debt": {"2023": 9.0}, "st_debt": {"2025": 1.0}},
    "source_map_per_tag": {"total_liabilities": {"xbrl_tag": "Liabilities"}, "shares_diluted": {"xbrl_tag": "Shares"}},
    "net_debt_detail": {"net_debt": None}}}
_ic = {c["check"]: c for c in _coh.identity_checks(_rep)}
check_true("cohérence : bilan équilibré à 2 % près → ok", _ic["assets = liabilities + equity"]["status"] == "ok")
check_true("cohérence : marge brute exacte → ok", _ic["gross profit = revenue − cost of revenue"]["status"] == "ok")
check_true("cohérence : BPA × actions = 8 ≠ 10 → écart signalé", _ic["net income ≈ diluted EPS × diluted shares"]["status"] == "gap")
_na = {c["component"]: c for c in _coh.net_debt_tag_audit(_rep)}
check_true("audit dette : dette LT publiée en 2023 seulement → trou signalé", _na["lt_debt"]["status"] == "gap")
check_true("audit dette : placements CT jamais publiés", _na["st_investments"]["status"] == "never_filed")
_rep["drill_down"]["esef_overlap"] = {"revenue": {"2025": 51.0}}
check_true("recoupement Yahoo ↔ ESEF : écart 2 % < 3 % → ok", _coh.esef_cross_check(_rep)[0]["status"] == "ok")

print("\nTTM à partir des 10-Q (cumuls depuis le début d'exercice)")
from edgar import ttm as _ttm
_tcd = _cd({"revenue": {2025: 100.0}, "ocf": {2025: 30.0}, "capex": {2025: 10.0}, "sbc": {2025: 2.0}})
for _n in ("revenue", "ocf", "capex", "sbc"):
    for _y in _tcd.series[_n]:
        _tcd.series[_n][_y].unit = "USD"
def _q(cur, prev):
    return {"units": {"USD": [{"start": "2026-01-01", "end": "2026-06-30", "val": cur, "form": "10-Q", "accn": "b"},
                              {"start": "2025-01-01", "end": "2025-06-30", "val": prev, "form": "10-Q", "accn": "b"}]}}
_facts = {"facts": {"us-gaap": {"Revenues": _q(70.0, 50.0), "NetCashProvidedByUsedInOperatingActivities": _q(20.0, 14.0),
          "PaymentsToAcquirePropertyPlantAndEquipment": _q(6.0, 5.0), "ShareBasedCompensation": _q(1.5, 1.0)}}}
_t = _ttm.compute(_facts, _tcd)
check("TTM chiffre d'affaires = 100 + 70 − 50", _t["values"]["revenue"], 120.0)
check("TTM FCF = (30+20−14) − (10+6−5) − (2+1.5−1)", _t["fcf_adj"], 22.5)
check_true("TTM : 2 trimestres après l'exercice", _t["quarters_after_fy"] == 2)
check_true("TTM : aucun 10-Q postérieur → None", _ttm.compute({"facts": {}}, _tcd) is None)

print("\nValorisation")
w = valuation.wacc(cd, price=15.0)
# Ke = 0.042 + 1.0×0.05 = 0.092 ; E=1500, D=345, V=1845
# WACC = 0.092×(1500/1845) + (20/330)×0.8×(345/1845)
exp_wacc = 0.092 * (1500/1845) + (20/330) * 0.8 * (345/1845)
check("Ke (rf+β×ERP)", w["ke"], 0.092, tol=1e-4)
check("WACC complet", w["wacc"], exp_wacc, tol=1e-4)

e = valuation.epv(cd, w["wacc"], 2023)
# EPV_EV = 250×0.8/wacc ; equity = EV-225 ; /100 shares
exp_ev = 200.0 / w["wacc"]
check("EPV enterprise", e["epv_ev"], exp_ev, tol=0.5)
check("EPV per share", e["epv_per_share"], (exp_ev - 225.0) / 100.0, tol=0.05)

r = valuation.reverse_dcf(cd, price=15.0, wacc_value=w["wacc"])
# EV = 15×100+225 = 1725 ; g = (wacc×1725-165)/(1725+165)
exp_g = (w["wacc"] * 1725 - 165.0) / (1725.0 + 165.0)
check("Reverse DCF implied g", r["implied_g"], exp_g, tol=1e-4)

# Holdings in other companies: the same company with 100 of unlisted shares and 50 held by the equity method
import copy
_h = copy.deepcopy(cd)
for _n, _v in (("stake_unlisted", 100.0), ("stake_equity_method", 50.0)):
    _p = copy.deepcopy(_h.series["equity"][2023]); _p.value = _v; _h.series[_n] = {2023: _p}
_eh, _rh = valuation.epv(_h, w["wacc"], 2023), valuation.reverse_dcf(_h, price=15.0, wacc_value=w["wacc"])
check("Holdings: EPV per share + 150 / 100 shares", _eh["epv_per_share"] - e["epv_per_share"], 1.5, tol=1e-9)
check("Holdings: EV of the reverse DCF = 1725 - 100", _rh["inputs"]["ev"], 1625.0, tol=1e-9)
check("Holdings: net debt unchanged", _eh["inputs"]["net_debt"], e["inputs"]["net_debt"], tol=1e-9)
_h.series["ebit"][2023].tag = "derived:pretax+interest"
check("Holdings: equity-method profit already in a derived EBIT, not added twice", metrics.stakes_detail(_h, 2023)["in_epv"], 100.0, tol=1e-9)
del _h.series["stake_unlisted"], _h.series["stake_equity_method"]
check("Holdings: none filed, nothing changes", valuation.epv(_h, w["wacc"], 2023)["epv_per_share"], e["epv_per_share"], tol=1e-9)
_h.series["stake_unlisted"] = {2023: copy.deepcopy(_p)}; _h.series["stake_unlisted"][2023].value = 5000.0
check_true("Holdings above the enterprise value: no implied growth, and a reason", (lambda q: q["implied_g"] is None and "holdings" in q["note"])(valuation.reverse_dcf(_h, price=15.0, wacc_value=w["wacc"])))

# Minority interests: the same company with 80 belonging to the other owners of its subsidiaries
_m = copy.deepcopy(cd); _q0 = copy.deepcopy(_m.series["equity"][2023])
def _mi(name, **years):
    _m.series[name] = {int(y[1:]): copy.deepcopy(_q0) for y in years}
    for y, v in years.items(): _m.series[name][int(y[1:])].value = v
_mi("minority_interest", y2023=80.0)
_em, _rm = valuation.epv(_m, w["wacc"], 2023), valuation.reverse_dcf(_m, price=15.0, wacc_value=w["wacc"])
check("Minority: EPV per share − 80 / 100 shares", _em["epv_per_share"] - e["epv_per_share"], -0.8, tol=1e-9)
check("Minority: EV of the reverse DCF = 1725 + 80", _rm["inputs"]["ev"], 1805.0, tol=1e-9)
check("Minority: implied growth on that EV", _rm["implied_g"], (w["wacc"] * 1805 - 165.0) / (1805.0 + 165.0), tol=1e-9)
check("Minority: net debt unchanged", _em["inputs"]["net_debt"], e["inputs"]["net_debt"], tol=1e-9)
_md = lambda: metrics.minority_detail(_m, 2023)
check_true("Minority: the line of the year is the one used", _md() == {"fy": 2023, "value": 80.0, "source": "filed"})
_mi("total_assets", y2023=2000.0); _mi("total_liabilities", y2023=1270.0); _mi("equity", y2023=700.0); del _m.series["minority_interest"]
check_true("Minority: no line, what the balance sheet leaves (2000 − 1270 − 700)", _md()["value"] == 30.0 and _md()["source"] == "balance")
del _m.series["total_liabilities"]
check_true("Minority: never filed and no balance to do, zero", _md()["value"] == 0.0 and _md()["source"] == "none")
_mi("minority_interest", y2018=5.0)
check_true("Minority: not filed for five years, zero", _md()["value"] == 0.0)
_mi("minority_interest", y2022=5.0)
check_true("Minority: filed last year, gone this year: unknown, never zero", _md()["value"] is None and valuation.epv(_m, w["wacc"], 2023)["epv_per_share"] is None
           and valuation.reverse_dcf(_m, price=15.0, wacc_value=w["wacc"])["implied_g"] is None)

s = valuation.sgr(cd, 2023)
check_true("SGR calculé (non-None)", s["sgr"] is not None)
check_true("SGR : statut publié", s.get("status") in ("ok", "n/m", "N/D"))

print("\nValeurs non significatives (n/m) — seuils config.SGR_NM_* / IC_NM_MIN_SHARE_OF_ASSETS")
check_true("n/m : réinvestissement négatif",
           valuation.sgr_status(-0.03, 500.0, 1000.0) == ("n/m", "negative_net_reinvestment"))
check_true("n/m : réinvestissement > NOPAT",
           valuation.sgr_status(1.6, 500.0, 1000.0) == ("n/m", "reinvestment_exceeds_nopat"))
check_true("n/m : capital investi < 10 % de l'actif",
           valuation.sgr_status(0.3, 42.0, 1000.0) == ("n/m", "invested_capital_near_zero"))
check_true("n/m : capital investi négatif",
           valuation.sgr_status(0.3, -10.0, 1000.0) == ("n/m", "invested_capital_near_zero"))
check_true("ok : cas normal", valuation.sgr_status(0.3, 500.0, 1000.0) == ("ok", None))
check_true("N/D : réinvestissement inconnu", valuation.sgr_status(None, 500.0, 1000.0)[0] == "N/D")

print("\nTaux d'impôt aberrant → médiane des exercices normaux (config.TAX_RATE_*)")
class _TaxStub:
    def __init__(self, d): self.d = d
    def value(self, k, y): return self.d.get(k, {}).get(y)
    def years(self, k): return sorted(self.d.get(k, {}))
_ts = _TaxStub({"tax_expense": {2021: 20.0, 2022: 21.0, 2023: 22.0, 2024: -50.0},
                "pretax_income": {2021: 100.0, 2022: 100.0, 2023: 100.0, 2024: 69.0}})
_t24 = metrics.effective_tax(_ts, 2024)
check("impôt : taux négatif → médiane 3 ans", _t24["rate"], 0.21, tol=1e-9)
check_true("impôt : source = median, brut conservé", _t24["source"] == "median" and _t24["raw"] < 0)
check_true("impôt : exercice normal → taux de l'année", metrics.effective_tax(_ts, 2023)["source"] == "year")
_ts2 = _TaxStub({"tax_expense": {2023: 22.0, 2024: 5.0}, "pretax_income": {2023: 100.0, 2024: -40.0}})
check_true("impôt : perte et 1 seul exercice normal → N/D", metrics.effective_tax(_ts2, 2024)["rate"] is None)

print("\nTaux sans risque par devise (macro.json simulé, sans réseau)")
from compute import market_inputs
_env = os.environ.get("SAINHE_RF_LIVE")
os.environ["SAINHE_RF_LIVE"] = "1"
market_inputs._cache.clear()
market_inputs._cache["macro"] = {"us_10y": {"value": 4.5}, "bund_10y": {"value": 2.6}, "uk_10y": 4.4}
market_inputs._cache["erp"] = {"erp": 0.05, "date": None, "url": None, "source": "test"}   # pas de réseau
market_inputs._cache["imf_TWN"] = (0.02, ["2023", "2024", "2025"])   # inflation réalisée simulée
market_inputs._cache["imf_USA"] = (0.03, ["2023", "2024", "2025"])
eur, twd, usd = (market_inputs.risk_free_info(c) for c in ("EUR", "TWD", "USD"))
xyz = market_inputs.risk_free_info("XYZ")
check("Rf EUR = Bund 10 ans", eur["rf"], 0.026, tol=1e-9)
check_true("Rf EUR non substitué", eur["proxy"] is False and eur["field"] == "bund_10y")
check("Rf TWD = US 10 ans corrigé de l'écart d'inflation (Fisher)", twd["rf"], 1.045 * 1.02 / 1.03 - 1, tol=1e-12)
check_true("Rf TWD signalé comme substitut", twd["proxy"] is True and "PROXY" in twd["source"]
           and twd["proxy_reason"] == "inflation_differential")
check("Rf devise sans inflation FMI = substitut US 10 ans", xyz["rf"], 0.045, tol=1e-9)
check_true("Rf USD non substitué", usd["proxy"] is False)
check_true("WACC EUR : Ke au Bund", abs(valuation.wacc(cd, price=15.0, currency="EUR")["ke"] - (0.026 + 0.05)) < 1e-9)
market_inputs._cache["fred_IRLTLT01CHM156N"] = (0.0051, "2026-10-01")
chf, sar = market_inputs.risk_free_info("CHF"), market_inputs.risk_free_info("SAR")
check("Rf CHF = FRED OCDE (Confédération 10 ans)", chf["rf"], 0.0051, tol=1e-12)
check_true("Rf CHF non substitué, source FRED", chf["proxy"] is False and "FRED" in chf["source"])
_kept = dict(market_inputs._cache)
market_inputs._cache.clear(); market_inputs._cache["macro"] = None   # dashboard unreadable
for _c in ("USD", "SAR"):
    try:
        _got = market_inputs.risk_free_info(_c)["rf"]
    except RuntimeError as _e:
        _got = "stopped" if "macro.json" in str(_e) else str(_e)
    check_true(f"Rf {_c}, tableau de bord illisible : arrêt, jamais un taux par défaut (reçu {_got})", _got == "stopped")
import portfolio_runner
try:
    _got = portfolio_runner.macro_rates()
except RuntimeError:
    _got = "stopped"
check_true(f"Labo, taux courts illisibles : arrêt, jamais un taux par défaut (reçu {_got})", _got == "stopped")
market_inputs._cache.clear(); market_inputs._cache.update(_kept)
check_true("Rf SAR : substitut US justifié par l'ancrage", sar["proxy"] is True and sar.get("proxy_reason") == "usd_peg")
market_inputs._cache.clear()
if _env is None:
    os.environ.pop("SAINHE_RF_LIVE", None)
else:
    os.environ["SAINHE_RF_LIVE"] = _env

re_ = valuation.residual_earnings_static(cd, w["ke"], s["sgr"])
check_true("RE valuation per share > 0", isinstance(re_["re_value_per_share"], float)
           and re_["re_value_per_share"] > 0)

sm = valuation.sensitivity_matrix(cd, w["ke"], s["sgr"])
check_true("Sensitivity matrix 5×5", sm["matrix"] is not None and len(sm["matrix"]) == 5
           and len(sm["matrix"][0]) == 5)
check_true("Sensitivity matrix : axe g non constant (0 → plafond)", len(set(sm["g_axis"])) == 5)

print("\nBuffett")
lt = buffett.lt_debt_payback(cd)
check("LT Debt payback (300/184)", lt["years"], 300.0 / 184.0, tol=1e-3)
gm = buffett.gross_margin_trend(cd)
check_true("GM trend = expansion", gm["direction"] == "expansion")
roe_c = buffett.roe_consistency(cd)
check_true("ROE consistency disponible", roe_c["available"])
re_test = buffett.retained_earnings_dollar_test(
    cd, price_history={2018: 9.0, 2023: 15.0})
check_true("$1 Test calculé avec prix fournis", isinstance(re_test["ratio"], float))

print("\nScores TESTCO (sain — flags minimaux)")
z = scores.altman_z(cd, market_cap=1500.0, fy=2023)
check_true(f"Altman Z = {z['z']:.2f} en zone safe/grey", z["zone"] in ("safe", "grey"))
b = scores.beneish_m(cd, 2023)
check_true(f"Beneish M = {b['m']:.2f} sous le seuil", b["flag"] is False)
flags = scores.all_flags(cd, {"nt_filing": {"triggered": False},
                              "restatement_2y": {"triggered": False}}, 1500.0)
ids = {f["id"] for f in flags}
check_true("TESTCO : pas de flag composite goodwill", "goodwill_roic_composite" not in ids)
check_true("TESTCO : pas de flag SBC", "sbc_15pct_fcf" not in ids)

print("\n" + "=" * 60)
print("BADCO — tous les drapeaux rouges doivent tirer")
print("=" * 60)
bad = parse_companyfacts("BADCO", 999998, badco_companyfacts())
rt = scores.roic_trend(bad)
check_true("ROIC déclinant 3Y+ détecté", rt["declining_3y_plus"])
bflags = scores.all_flags(bad, {"nt_filing": {"triggered": True, "details": []},
                                "restatement_2y": {"triggered": False}}, 1200.0)
bids = {f["id"] for f in bflags}
for expected_flag in ["goodwill_30pct", "goodwill_roic_composite", "sbc_15pct_fcf",
                      "lease_heavy", "goodwill_impairment", "nt_filing"]:
    check_true(f"flag {expected_flag} tiré", expected_flag in bids)
badj = adjust(bad, 2023)
check_true("Impairment dans les ajustements transitoires",
           any(a["item"] == "goodwill_impairment" for a in badj["adjustments"]))
check_true("NI ajusté > NI brut (addback impairment)",
           badj["ni_adj"] > badj["ni_brut"])

print("\nPrix de valorisation : dernière séance terminée (10 déc. 2026)")
import datetime as _dt
import pipeline as _pl
_days = [_dt.date(2026, 12, 7), _dt.date(2026, 12, 8), _dt.date(2026, 12, 9), _dt.date(2026, 12, 10)]
_ts = lambda y, m, d, h: _dt.datetime(y, m, d, h, tzinfo=_dt.timezone.utc).timestamp()
_live = {"marketState": "REGULAR", "regularMarketPrice": 780.5, "currentPrice": 780.5,
         "regularMarketPreviousClose": 789.6, "regularMarketTime": _ts(2026, 12, 10, 13)}
_sc = _pl.session_close(_live, _days)
check_true("séance en cours → clôture de la veille, datée de la veille",
           _sc and _sc["price"] == 789.6 and _dt.datetime.fromtimestamp(_sc["info"]["regularMarketTime"],
                                                                    _dt.timezone.utc).date() == _dt.date(2026, 12, 9))
check_true("le cours en direct reste tracé, jamais utilisé", _sc and _sc["info"]["_intraday_price"] == 780.5)
for _st in ("CLOSED", "PRE", "POST", "POSTPOST", "PREPRE", ""):
    check_true(f"hors séance ({_st or 'inconnu'}) → cours Yahoo inchangé",
               _pl.session_close(dict(_live, marketState=_st), _days) is None)
check_true("pas de séance antérieure connue → inchangé", _pl.session_close(_live, [_dt.date(2026, 12, 10)]) is None)

print("\nESEF : éléments propres à la société (Hermès D&A, 9 déc. 2026)")
from esef.esef_client import custom_facts_from_doc
_C = "hermes:DepreciationOfFixedAssetsRightOfUseAssetsAndImpairmentLosses"
_P = "2025-01-01T00:00:00/2026-01-01T00:00:00"
_doc = {"facts": {
    "a": {"value": "926000000.0", "dimensions": {"concept": _C, "entity": "x", "unit": "iso4217:EUR", "period": _P}},
    "b": {"value": "450000000", "dimensions": {"concept": _C, "entity": "x", "unit": "iso4217:EUR",            # semestre
                                               "period": "2025-01-01T00:00:00/2025-07-01T00:00:00"}},
    "c": {"value": "99", "dimensions": {"concept": _C, "entity": "x", "unit": "iso4217:EUR", "period": _P,
                                        "ifrs-full:SegmentsAxis": "y"}},                                         # dimension
    "d": {"value": "1", "dimensions": {"concept": "hermes:Other", "entity": "x", "unit": "iso4217:EUR", "period": _P}}}}
_cf = custom_facts_from_doc(_doc, {_C}, "ESEF|t")
check_true("ESEF propre : exercice entier gardé, fin au 31 déc.", _cf.get(_C, {}).get("2025-12-31", [None])[0] == 926e6)
check_true("ESEF propre : semestre, fait à dimension et autre élément ignorés", list(_cf) == [_C] and len(_cf[_C]) == 1)
check_true("ESEF propre : unité et dépôt tracés", _cf[_C]["2025-12-31"][1:] == ["EUR", "ESEF|t"])

print("\nESEF : un rapport injoignable n'efface pas les autres (esef_unreachable, Hermès, 26 et 31 déc. 2026)")
import json as _js, tempfile as _tf, pathlib as _pp
from esef.esef_client import EsefClient as _EC
from edgar.xbrl_parser import CompanyData as _CD, DataPoint as _DP
_ACC = lambda y: f"ESEF|{y + 1}-03-24|/h/{y}/viewer.html"
def _esef(down, values, prev=None, listing=True):
    """Hermès' D&A as read on a day when the reports of the years `down` do not answer; prev: the source map of the last published report."""
    tmp = _tf.mkdtemp(); c = _EC(os.path.join(tmp, "c.sqlite")); asked = []
    def fetch(url, api):
        if api:
            if not listing: raise RuntimeError("SSLError")
            return {"data": [{"attributes": {"json_url": f"/h/{y}.json", "fxo_id": f"h-{y}-ESEF-FR-0", "date_added": f"{y + 1}-03-24", "viewer_url": f"/h/{y}/viewer.html"}} for y in values]}
        y = int(url[-9:-5]); asked.append(y)
        if y in down: raise RuntimeError("SSLError")
        return {"facts": {str(k): {"value": str(v), "dimensions": {"concept": _C, "entity": "x", "unit": "iso4217:EUR", "period": f"{k}-01-01T00:00:00/{k + 1}-01-01T00:00:00"}}
                          for k, v in values[y].items()}}
    c._fetch = fetch
    cd = _CD("RMS.PA", "lei"); cd.series["revenue"] = {2025: _DP(16e9, 2025, "2025-12-31", _ACC(2025), "ESEF", "Revenue", "EUR")}
    if prev: _pp.Path(tmp, "RMS.PA_report.json").write_text(_js.dumps({"drill_down": {"source_map_per_tag": {"dep_amort": prev}, "three_statement_10y": {"dep_amort": {str(y): v for y, v in _ALL4.items()}}}}))
    old = _pl.OUT_DIR; _pl.OUT_DIR = tmp
    try: _pl._add_esef_custom(c, "RMS.PA", "lei", cd)
    finally: _pl.OUT_DIR = old
    return cd, asked
_RV = {2020: {}, 2021: {}, 2022: {2022: 730e6}, 2023: {2022: 730e6, 2023: 772e6}, 2024: {2023: 772e6, 2024: 840e6}, 2025: {2024: 844e6, 2025: 926e6}}     # each report carries the year before
_val = lambda cd: {y: p.value for y, p in sorted(cd.series.get("dep_amort", {}).items())}
_ALL4 = {2022: 730e6, 2023: 772e6, 2024: 844e6, 2025: 926e6}
_PREV = {"value": 926e6, "fiscal_year": 2025, "end_date": "2025-12-31", "accession": _ACC(2025), "filing_form": "ESEF", "xbrl_tag": _C, "unit": "EUR"}
check_true("esef_unreachable : tout répond, le rapport le plus récent prime", _val(_esef((), _RV)[0]) == _ALL4)
check_true("esef_unreachable : rapport 2021 muet (31 déc.) → les quatre exercices restent", _val(_esef((2021,), _RV)[0]) == _ALL4)
check_true("esef_unreachable : rapport 2024 muet (26 déc.) → les quatre exercices restent", _val(_esef((2024,), _RV)[0]) == _ALL4)
_c, _ = _esef((2025,), _RV, _PREV)
check_true("esef_unreachable : dernier rapport muet → chiffre déjà lu dans ce même dépôt, avec sa date et sa source",
           _c.value("dep_amort", 2025) == 926e6 and _c.series["dep_amort"][2025].accn == _ACC(2025) and _c.series["dep_amort"][2025].tag == _C and not getattr(_c, "esef_unreachable", None))
check_true("esef_unreachable : l'exercice 2024 garde le chiffre retraité du dépôt muet (844), pas l'ancien (840)", _val(_c) == _ALL4)
_c, _ = _esef((2024, 2025), _RV, _PREV)
check_true("esef_unreachable : deux dépôts muets → toute la ligne déjà publiée reste", _val(_c) == _ALL4)
_RV2 = {**_RV, 2023: {2022: 730e6, 2023: 770e6}}     # 2023 restated from 770 to 772 by the 2024 report, which the 2025 one no longer carries
check_true("esef_unreachable : un rapport du milieu muet → l'exercice qu'il retraitait garde le chiffre publié (772), pas l'ancien (770)", _val(_esef((2024,), _RV2, _PREV)[0]) == _ALL4)
check_true("esef_unreachable : deux rapports du milieu muets → aucun exercice ne disparaît", _val(_esef((2023, 2024), _RV2, _PREV)[0]) == _ALL4)
check_true("esef_unreachable : le dernier rapport, lu, prime sur ce qui était publié", _val(_esef((2023,), {**_RV2, 2025: {2024: 845e6, 2025: 927e6}}, _PREV)[0]) == {**_ALL4, 2024: 845e6, 2025: 927e6})
_c, _ = _esef((2024, 2025), _RV2, dict(_PREV, value=840e6, fiscal_year=2024, end_date="2024-12-31", accession=_ACC(2024)))
check_true("esef_unreachable : nouveau rapport muet, jamais lu → le dernier exercice est N/D et dit injoignable, les autres restent",
           _val(_c) == {2022: 730e6, 2023: 772e6, 2024: 840e6} and _c.esef_unreachable["lines"] == ["dep_amort"])
for _n, _bad in (("d'un autre dépôt", dict(_PREV, accession=_ACC(2019))), ("d'un autre élément", dict(_PREV, xbrl_tag="hermes:Other")), ("venu de Yahoo", dict(_PREV, filing_form="YAHOO"))):
    check_true(f"esef_unreachable : un chiffre {_n} n'est pas repris", _esef((2025,), _RV, _bad)[0].value("dep_amort", 2025) is None)
_c, _ = _esef((2025,), _RV)
check_true("esef_unreachable : rien de gardé → N/D, et la ligne est dite injoignable", _c.value("dep_amort", 2025) is None and _c.esef_unreachable["lines"] == ["dep_amort"])
check_true("esef_unreachable : la liste des rapports muette compte aussi", _esef((), _RV, listing=False)[0].esef_unreachable["lines"] == ["dep_amort"])
check_true("esef_unreachable : dépôt en panne, on n'insiste pas rapport après rapport", _esef(tuple(_RV), _RV)[1] == [2025, 2024])
check_true("esef_unreachable : un rapport lu sans la ligne n'est pas « injoignable »", not getattr(_esef((), {2025: {}})[0], "esef_unreachable", None))
check_true("esef_unreachable : dernier rapport lu sans la ligne, un ancien muet : la ligne est absente, pas injoignable",
           not getattr(_esef((2021,), {2021: {}, 2025: {}})[0], "esef_unreachable", None))
from output import missing as _ms
_r = {"fiscal_year": 2025, "meta": {"source": "ESEF (filings.xbrl.org)", "esef_unreachable": {"on": "2026-12-31", "lines": ["dep_amort"]}}, "drill_down": {"three_statement_10y": {"ebit": {"2025": 1.0}}}}
_w = _ms._lack(_r, "Net debt / EBITDA", "ebit", "dep_amort")
check_true("esef_unreachable : la raison dit la panne, plus « the filed accounts do not carry it »", "2026-12-31" in _w and "did not answer" in _w and "do not carry" not in _w)
import rivals as _rv
_w = _rv._why(_r, ("dep_amort", "capex"), 2025, {})
check_true("esef_unreachable : chez les concurrents aussi, la panne et l'absence sont dites chacune", "did not answer" in _w and "capital expenditure not found in the tagged part" in _w and "depreciation" not in _w.split("not found")[0].split(";")[-1])
check_true("esef_unreachable : une ligne vraiment absente garde sa raison", "do not carry it" in _ms._lack(_r, "Interest coverage", "ebit", "interest_expense"))

print("\nRapport complet end-to-end")
rep = report_builder.build_report(
    cd, price=15.0, yf_info={"targetMeanPrice": 16.0, "targetMedianPrice": 15.5,
                             "targetHighPrice": 18.0, "targetLowPrice": 13.0,
                             "numberOfAnalystOpinions": 8, "beta": 1.1,
                             "sector": "Industrials"},
    edgar_meta={"nt_filing": {"triggered": False}, "restatement_2y": {"triggered": False}},
    price_history={2018: 9.0, 2023: 15.0})
for bloc in ["bloc_A_verdict", "bloc_B_flags", "bloc_C_dupont", "bloc_D_trends",
             "bloc_E_health", "bloc_F_peers", "bloc_G_smart_money",
             "bloc_H_sensitivity", "bloc_I_macro", "drill_down"]:
    check_true(f"bloc présent : {bloc}", bloc in rep)
check_true("aucun score composite publié (règle produit : mesurer, jamais noter)", "score_composite" not in rep)
check_true("consensus dispersion calculée",
           isinstance(rep["bloc_A_verdict"]["consensus"]["dispersion"], float))
vmap = report_builder.build_valuation_map([rep])
check_true("valuation map 1 ligne", len(vmap["rows"]) == 1)
row = vmap["rows"][0]
for k in ("roic_by_year", "roic_nm_years", "wacc", "rf", "rf_currency", "sgr_status", "rdcf", "flags"):
    check_true(f"valuation map : champ {k}", k in row)
check_true("valuation map : entrées du DCF inverse",
           all(k in row["rdcf"] for k in ("ev", "fcf_adj", "market_cap", "net_debt", "fiscal_year")))
check_true("valuation map : aucun champ score", "score" not in row)
check_true("valuation map : price et epv_vs_price_pct (+ alias 1.x)",
           row["price"] == row["prix"] and row["epv_vs_price_pct"] == row["ecart_pct"])
check_true("valuation map : chaque champ d'une ligne a une entrée units",
           all(k in vmap["units"] for k in row))
check_true("valuation map : schéma versionné + journal", vmap["schema_version"] and vmap["changelog"])
# Vue à taux commun : même taux → mêmes valeurs ; taux commun plus haut → EPV plus bas
same = report_builder.common_rate_wacc(rep["drill_down"]["wacc_detail"], rep["drill_down"]["wacc_detail"]["rf"])
check_true("taux commun = taux propre → WACC inchangé", abs(same - rep["drill_down"]["wacc_detail"]["wacc"]) < 1e-12)
wd0 = dict(rep["drill_down"]["wacc_detail"], rf=rep["drill_down"]["wacc_detail"]["rf"] - 0.03)
check_true("taux propre 3 pts sous le commun → WACC commun plus haut, ≤ +3 pts",
           0 < report_builder.common_rate_wacc(wd0, wd0["rf"] + 0.03) - wd0["wacc"] <= 0.03 + 1e-12)
c = row["common_rate"]
check_true("vue à taux commun publiée", isinstance(c, dict) and {"wacc", "epv_per_share", "implied_growth"} <= set(c))
if isinstance(c, dict) and isinstance(c["epv_per_share"], float) and isinstance(row["epv_per_share"], float):
    check_true("EPV recalculé depuis epv_inputs au WACC du rapport = EPV publié",
               abs((row["epv_inputs"]["nopat"] / row["wacc"] - row["epv_inputs"]["net_debt"] - row["epv_inputs"]["minority"]) / row["epv_inputs"]["shares"]
                   - row["epv_per_share"]) < 1e-4 * max(1, abs(row["epv_per_share"])))
gapf = report_builder.currency_rate_gap_flag(0.005, "CHF", 0.0485)
check_true("flag currency_rate_gap : CHF 0,5 % vs USD 4,85 %", gapf and gapf["severity"] == "medium" and "raises EPV" in gapf["message"])
check_true("pas de flag sous le seuil", report_builder.currency_rate_gap_flag(0.045, "EUR", 0.0485) is None)
report_builder.apply_universe_flags([rep], vmap)
check_true("flags d'univers idempotents", sum(f["id"] == "currency_rate_gap" for f in rep["bloc_B_flags"]) <= 1)
check_true("valuation map : compte ROIC > WACC cohérent avec la série",
           row["roic_years_above_wacc"].endswith("/" + str(len([v for v in row["roic_by_year"].values()
                                                                  if isinstance(v, float)]))))

# Échantillon écrit dans tests/out/ (ignoré par git) : un fichier suivi modifié par les tests
# bloquait le « git pull --rebase » du job hebdomadaire (run 44952654312).
os.makedirs(os.path.join(os.path.dirname(__file__), "out"), exist_ok=True)
report_builder.save(rep, os.path.join(os.path.dirname(__file__), "out", "TESTCO_report_sample.json"))
# ── Lectures réparées le 21 déc. 2026 (audit indépendant) ─────────────────────
# 1. FRED refuse puis répond : le taux suisse est lu, pas remplacé par le taux américain
_calls = {"n": 0}
class _R:
    text = "observation_date,IRLTLT01CHM156N\n2026-10-01,0.510\n2026-11-01,0.580\n"
    def raise_for_status(self): pass
def _flaky(url, timeout=15):
    _calls["n"] += 1
    if _calls["n"] < 3: raise RuntimeError("403 Forbidden")
    return _R()
import config
_old_get, _old_pauses = market_inputs.requests.get, config.FRED_RETRY_PAUSES
market_inputs.requests.get, config.FRED_RETRY_PAUSES = _flaky, (0, 0, 0, 0)
market_inputs._cache.pop("fred_TESTSERIES", None)
check("FRED refusé deux fois puis lu : 0,58 %", (market_inputs._fred_rate("TESTSERIES") or (None,))[0], 0.0058, 1e-9)
market_inputs.requests.get, config.FRED_RETRY_PAUSES = _old_get, _old_pauses
# 2. Yahoo sans « Long Term Debt » (Nestlé 2025) : le total avec leasings est lu
_bs = _pd.DataFrame({_pd.Timestamp("2025-12-31"): [46.25e9, 11.61e9]}, index=["Long Term Debt And Capital Lease Obligation", "Current Debt And Capital Lease Obligation"])
_nes = _ys.company_from_frames("NESN.SW", {"balance": _bs}, "CHF")
check("Nestlé : dette LT lue sur la ligne avec leasings", _nes.series["lt_debt"][2025].value, 46.25e9, 1)
check("Nestlé : dette courante lue aussi", _nes.series["st_debt"][2025].value, 11.61e9, 1)
_bs2 = _pd.DataFrame({_pd.Timestamp("2025-12-31"): [1.79e9, 1.92e9]}, index=["Long Term Debt", "Long Term Debt And Capital Lease Obligation"])
check("la ligne sans leasings reste préférée quand elle existe", _ys.company_from_frames("X", {"balance": _bs2}, "EUR").series["lt_debt"][2025].value, 1.79e9, 1)
# 3. IFRS qui ne publie que le total des emprunts (Ferrari 2025)
from edgar import xbrl_parser as _xp
_cdf = _CD(ticker="RACE", cik=0); _cdf.series["_borrowings_total"] = {2025: _DP(value=2.884e9, fy=2025, end="2025-12-31", accn="a", form="20-F", tag="Borrowings")}
_xp._compose_debt(_cdf)
check("Ferrari : le total des emprunts devient la dette", _cdf.series["lt_debt"][2025].value, 2.884e9, 1)
_cdg = _CD(ticker="X", cik=0); _cdg.series["lt_debt"] = {2025: _DP(value=5.0, fy=2025, end="2025-12-31", accn="a", form="20-F", tag="NoncurrentBorrowings")}
_cdg.series["_borrowings_total"] = {2025: _DP(value=9.0, fy=2025, end="2025-12-31", accn="a", form="20-F", tag="Borrowings")}
_xp._compose_debt(_cdg)
check("le détail publié reste préféré au total", _cdg.series["lt_debt"][2025].value, 5.0, 1e-9)

print("\nSociété qui a changé de numéro à la SEC (ExxonMobil, 24 déc. 2026)")
import pipeline as _pl
def _fx(form, *rows):   # (start, end, revenue, ocf, capex, accn, filed)
    tags = {"Revenues": 2, "OperatingIncomeLoss": 3, "NetCashProvidedByUsedInOperatingActivities": 3, "PaymentsToAcquirePropertyPlantAndEquipment": 4}
    return {"us-gaap": {t: {"units": {"USD": [{"start": r[0], "end": r[1], "val": r[i], "accn": r[5], "filed": r[6], "form": form, "fy": int(r[1][:4]), "fp": "FY"} for r in rows]}} for t, i in tags.items()}}
class _Two:
    f = {1: {"facts": _fx("10-K", ("2024-01-01", "2024-12-31", 90., 20., 5., "a", "2025-02-18"), ("2025-01-01", "2025-12-31", 100., 30., 10., "b", "2026-02-18"))},
         2: {"facts": _fx("10-Q", ("2025-01-01", "2025-09-30", 70., 20., 8., "c", "2026-11-02"), ("2026-01-01", "2026-09-30", 90., 28., 9., "c", "2026-11-02"))}}
    def companyfacts(self, cik): return self.f[cik]
    def submissions(self, cik): return {"filings": {"recent": {k: [] for k in ("form", "filingDate", "reportDate", "accessionNumber", "primaryDocument")}}}
_old = dict(_pl.config.CIK_FALLBACK); _pl.config.CIK_FALLBACK["XOM"] = 1
_c, _ = _pl._parse_with_fallback(_Two(), "XOM", 2, ("10-K",))
check("quatre trimestres : exercice de l'ancien numéro + trimestres du nouveau, 30 + 28 − 20", ((getattr(_c, "ttm", None) or {}).get("values") or {}).get("ocf") or 0, 38., 1e-9)
_Two.f[2] = {"facts": _fx("10-K", ("2026-01-01", "2026-12-31", 120., 40., 12., "d", "2027-02-18"))}
_c, _ = _pl._parse_with_fallback(_Two(), "XOM", 2, ("10-K",))
check_true(f"premier rapport annuel du nouveau numéro : l'historique reste ({_c.years('revenue')})", _c.years("revenue") == [2024, 2025, 2026])
_pl.config.CIK_FALLBACK.clear(); _pl.config.CIK_FALLBACK.update(_old)

print("\nTSMC : les obligations sont sur une ligne à part (29 déc. 2026)")
_YE = ("2023-12-31", "2024-12-31", "2025-12-31")
def _tsm(tick, bonds, loans=(4383.0, 31824.4, 39834.5), current=(9293.3, 59857.9, 136925.7), cash=2767856.4):   # millions of TWD, balance sheets of the 20-F for 2023, 2024 and 2025
    node = lambda vals, unit="TWD": {"units": {unit: [{"end": e, "val": v * 1e6, "accn": f"a{e[:4]}", "form": "20-F"} for e, v in zip(_YE, vals) if v is not None]}}
    rev = {"units": {"TWD": [{"start": e[:4] + "-01-01", "end": e, "val": 1e12, "accn": f"a{e[:4]}", "form": "20-F"} for e in _YE]}}
    f = {"Revenue": rev, "LongtermBorrowings": node(loans), "CurrentPortionOfLongtermBorrowings": node(current), "CashAndCashEquivalents": node((cash,) * 3)}
    if bonds: f["NoncurrentPortionOfNoncurrentBondsIssued"] = node(bonds)
    return _xp.parse_companyfacts(tick, 1046179, {"facts": {"ifrs-full": f}}, forms=("20-F",))
_BONDS = (913899.8, 926604.5, 856227.5)
_t = _tsm("TSM", _BONDS)
check("dette LT 2025 = obligations 856 227,5 + emprunts 39 834,5", _t.value("lt_debt", 2025), 896062.0e6, 1)
check("dette LT 2024, même règle", _t.value("lt_debt", 2024), 958428.9e6, 1)
check("part à moins d'un an inchangée (elle contient déjà ses obligations)", _t.value("st_debt", 2025), 136925.7e6, 1)
check("dette nette 2025 = 896 062,0 + 136 925,7 − 2 767 856,4", metrics.net_debt_detail(_t, 2025)["net_debt"], -1734868.7e6, 1)
check_true("la source nomme les deux lignes du dépôt", _t.series["lt_debt"][2025].tag == "NoncurrentPortionOfNoncurrentBondsIssued+LongtermBorrowings" and _t.series["lt_debt"][2025].unit == "TWD")
check("obligations seules : elles sont la dette LT", _tsm("TSM", _BONDS, loans=(None, None, None)).value("lt_debt", 2025), 856227.5e6, 1)
_t = _tsm("TSM", _BONDS[:2] + (None,))
check_true("ligne des obligations absente du dernier exercice : N/D, jamais les emprunts seuls", _t.value("lt_debt", 2025) is None and metrics.net_debt_detail(_t, 2025)["net_debt"] is None)
check("une autre société ne change pas", _tsm("ASML", _BONDS).value("lt_debt", 2025), 39834.5e6, 1)

print("\nAmazon : le passif total n'est pas balisé, il se déduit de deux chiffres publiés (30 déc. 2026)")
def _amz(tick, **more):      # balance sheet of the 10-K 2025, millions of USD
    node = lambda v: {"units": {"USD": [{"end": "2025-12-31", "val": v * 1e6, "accn": "a2025", "form": "10-K"}]}}
    f = {k: node(v) for k, v in {"Assets": 818042, "StockholdersEquity": 411065, "CashAndCashEquivalentsAtCarryingValue": 86810, **more}.items()}
    f["Revenues"] = {"units": {"USD": [{"start": "2025-01-01", "end": "2025-12-31", "val": 716924e6, "accn": "a2025", "form": "10-K"}]}}
    return _xp.parse_companyfacts(tick, 1018724, {"facts": {"us-gaap": f}}, forms=("10-K",))
check("passif total = 818 042 − 411 065 = 218 005 + 87 339 + 65 648 + 35 985", _amz("AMZN").value("total_liabilities", 2025), (218005 + 87339 + 65648 + 35985) * 1e6, 1)
check_true("la source dit que c'est un calcul", _amz("AMZN").series["total_liabilities"][2025].tag.startswith("derived:"))
check("un passif publié prime", _amz("AMZN", Liabilities=406000).value("total_liabilities", 2025), 406000e6, 1)
check_true("des intérêts minoritaires publiés : pas de déduction", _amz("AMZN", MinorityInterest=10).value("total_liabilities", 2025) is None)
check_true("une autre société ne change pas", _amz("KO").value("total_liabilities", 2025) is None)
_DA = {"DepreciationDepletionAndAmortization": 65756, "Depreciation": 41860, "AmortizationOfIntangibleAssets": 817}
def _da(tick):
    c = _xp.parse_companyfacts(tick, 1018724, {"facts": {"us-gaap": {k: {"units": {"USD": [{"start": "2025-01-01", "end": "2025-12-31", "val": v * 1e6, "accn": "a2025", "form": "10-K"}]}}
                                                                     for k, v in {**_DA, "Revenues": 716924}.items()}}}, forms=("10-K",))
    return c.value("dep_amort", 2025)
check("amortissements : 41 860 + 817, sans les locations simples ni les films", _da("AMZN"), 42677e6, 1)
check("une autre société garde le total publié", _da("KO"), 65756e6, 1)

print(f"\n{'='*60}\nRÉSULTAT : {PASS} ✓ / {FAIL} ✗")
sys.exit(1 if FAIL else 0)

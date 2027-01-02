"""Couche 4 — Output normalisé (.txt Couche 4 + contrat JSON du prompt).
Un JSON par ticker, structuré EXACTEMENT selon les blocs front A→I,
plus valuation_map.json agrégé (Niveau 1, les 30 tickers).
Chaque chiffre traçable ; tag manquant → "N/D".
"""
from __future__ import annotations
import json, datetime
import config
from edgar.xbrl_parser import CompanyData
from compute import metrics, valuation, dupont, buffett, scores, external, segments
from compute.adjustments import adjust
from output.traceability import build_source_map, edgar_filings_index_url


def _nd(x):
    """None → 'N/D' pour le front (.txt garde-fous)."""
    if isinstance(x, dict):
        return {k: _nd(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_nd(v) for v in x]
    if isinstance(x, float):
        return round(x, 6)
    return "N/D" if x is None else x


def build_report(cd: CompanyData, price: float | None, yf_info: dict | None,
                 edgar_meta: dict, macro_signals: dict | None = None,
                 gics_sector: str | None = None,
                 price_history: dict[int, float] | None = None,
                 peer_block: dict | None = None, currency: str | None = None) -> dict:
    """currency = devise des COMPTES : fixe le taux sans risque du WACC (Bund pour l'EUR…)."""
    fy = (cd.years("revenue") or cd.years("net_income") or [None])[-1]
    m = metrics.derive(cd, fy)
    adj = adjust(cd, fy)
    shares = cd.value("shares_diluted", fy) or cd.value("shares_outstanding", fy)
    mcap = price * shares if (price and shares) else None
    beta = (yf_info or {}).get("beta")

    w = valuation.wacc(cd, price, beta=beta, currency=currency)
    w["beta_source"] = (yf_info or {}).get("_beta_source") or ("Yahoo Finance" if beta is not None else "N/D → default beta")
    epv_ = valuation.epv(cd, w["wacc"], fy)
    rdcf = valuation.reverse_dcf(cd, price, w["wacc"]) if price else {"implied_g": None}
    sgr_ = valuation.sgr(cd, fy)
    # SGR non significatif (n/m) → aucune croissance démontrée : g terminal = 0 dans le RE
    sgr_ok = sgr_.get("status") == "ok"
    re_ = valuation.residual_earnings_static(cd, w["ke"], sgr_.get("sgr") if sgr_ok else None, rf=w["rf"])
    cons = external.consensus(yf_info)
    wsens = valuation.wacc_sensitivity(cd, w["wacc"])
    flags = scores.all_flags(cd, edgar_meta, mcap)
    if adj["gap_flag"]:
        flags.append({"id": "transitory_items", "severity": "info",
                      "message": f"Écart NI brut vs ajusté = {adj['gap_pct']:.0%} (>10%) — "
                                 "earnings affectés par items one-time",
                      "details": {"adjustments": adj["adjustments"]}})

    impl_g, sgr_v = rdcf.get("implied_g"), sgr_.get("sgr")
    # Comparaison impossible quand le SGR est n/m : None (N/D), pas False
    growth_unfinanceable = ((isinstance(impl_g, float) and isinstance(sgr_v, float) and impl_g > sgr_v)
                            if sgr_ok else None)
    # Règles ajoutées le 21 nov. 2026 : un ratio artefact ne doit pas passer sans signal
    if sgr_.get("nm_reason") == "invested_capital_near_zero":
        flags.append({"id": "invested_capital_near_zero", "severity": "medium",
                      "message": (f"Capital investi = {sgr_.get('invested_capital_share_of_assets', 0):.0%} de "
                                  f"l'actif (< {config.IC_NM_MIN_SHARE_OF_ASSETS:.0%}) : ROIC et SGR non significatifs"),
                      "details": {"invested_capital_share_of_assets": sgr_.get("invested_capital_share_of_assets"),
                                  "roic": sgr_.get("roic"), "sgr": sgr_v}})
    elif sgr_.get("status") == "n/m":
        flags.append({"id": "sgr_not_meaningful", "severity": "info",
                      "message": f"SGR non significatif ({sgr_.get('nm_reason')}) : taux de réinvestissement "
                                 f"{sgr_.get('rr', 0):.0%}",
                      "details": {"reason": sgr_.get("nm_reason"), "rr": sgr_.get("rr"), "sgr": sgr_v}})
    if (rdcf.get("inputs") or {}).get("fcf_basis") == "median_5y":
        flags.append({"id": "fcf_basis_median", "severity": "info",
                      "message": "FCF du dernier exercice ≤ 0 : DCF inverse calculé sur la médiane des derniers exercices",
                      "details": {"years": rdcf["inputs"].get("fcf_years"), "fcf": rdcf["inputs"].get("fcf_adj")}})
    wacc_ = (rdcf.get("inputs") or {}).get("wacc")
    if impl_g is not None and wacc_ is not None and wacc_ - impl_g < 0.01:      # g is then fixed by the discount rate more than by the cash flow
        flags.append({"id": "growth_near_wacc", "severity": "info",
                      "message": "Croissance implicite à moins d'un point du coût du capital : elle suit le taux d'actualisation plus que le flux de trésorerie",
                      "details": {"implied_g": impl_g, "wacc": wacc_, "gap": wacc_ - impl_g}})
    tax_info = metrics.effective_tax(cd, fy)
    if tax_info["source"] != "year":
        flags.append({"id": "tax_rate_abnormal", "severity": "info",
                      "message": ("Taux d'impôt de l'exercice hors de [0 %, 50 %] ou perte avant impôt : "
                                  + ("médiane des exercices normaux retenue" if tax_info["source"] == "median"
                                     else "impôt payé en trésorerie / résultat avant impôt retenu" if tax_info["source"] == "cash"
                                     else "aucun exercice normal → N/D")),
                      "details": tax_info})
    eb = (cd.series.get("ebit") or {}).get(fy)
    if eb is not None and str(eb.tag).startswith("proxy:"):
        flags.append({"id": "ebit_proxy", "severity": "info",
                      "message": "EBIT non balisé cet exercice : résultat avant impôt utilisé (proxy prudent)",
                      "details": {"fy": fy, "tag": eb.tag}})
    for f_, d_ in (getattr(cd, "secondary_fields", None) or {}).items():
        flags.append({"id": "secondary_field", "severity": "info",
                      "message": f"{f_} absent du dépôt : repris de Yahoo Finance, contrôlé contre EBITDA − EBIT",
                      "details": {"field": f_, **d_}})
    if w.get("rf_proxy"):
        peg = w.get("rf_proxy_reason") == "usd_peg"
        fisher = w.get("rf_proxy_reason") == "inflation_differential"
        flags.append({"id": "rf_currency_proxy", "severity": "info" if peg else "medium",
                      "message": (f"{w.get('rf_currency')} ancré au dollar : US 10Y utilisé" if peg else
                                  f"Aucun taux 10 ans {w.get('rf_currency')} publié : US 10Y corrigé de l'écart "
                                  "d'inflation (Fisher, FMI)" if fisher else
                                  f"Aucun taux 10 ans {w.get('rf_currency')} publié : US 10Y utilisé en substitut"),
                      "details": {"currency": w.get("rf_currency"), "rf": w.get("rf"), "reason": w.get("rf_proxy_reason"),
                                  "inflation": w.get("rf_inflation")}})

    report = {
        "ticker": cd.ticker, "cik": cd.cik,
        "as_of": datetime.date.today().isoformat(),
        "fiscal_year": fy,
        "bloc_A_verdict": {
            "prix": price,
            "EPV": epv_, "EPV_wacc_sensitivity": wsens,
            "RE_valuation": re_,
            "consensus": cons,
            "reverse_dcf": rdcf,
            "SGR": sgr_,
            "flag_growth_unfinanceable": growth_unfinanceable,
        },
        "bloc_B_flags": flags,
        "bloc_C_dupont": dupont.advanced_dupont(cd, fy),
        "bloc_D_trends": {
            "roic_10y": scores.roic_trend(cd)["series"],
            # capital investi / actif par exercice : < IC_NM_MIN_SHARE_OF_ASSETS → ROIC n/m cette année-là
            "invested_capital_share_10y": {
                y: valuation.ic_share(metrics.derive(cd, y).get("invested_capital"), cd.value("total_assets", y))
                for y in scores.roic_trend(cd)["series"]},
            "rnoa_10y": dupont.rnoa_trend(cd),
            "gross_margin_10y": buffett.gross_margin_trend(cd)["series"],
            "fcf_adj_10y": {y: metrics.derive(cd, y).get("fcf_adj")
                            for y in cd.years("ocf")[-10:]},
            "roe_10y": buffett.roe_consistency(cd).get("series", {}),
            "owner_earnings_10y": buffett.owner_earnings_series(cd),
            "revenue_10y": cd.history("revenue", 10),
        },
        "bloc_E_health": {
            "net_debt_ebitda": m.get("net_debt_ebitda"),
            "interest_coverage": m.get("interest_coverage"),
            "lt_debt_payback": buffett.lt_debt_payback(cd),
            "current_ratio": m.get("current_ratio"), "quick_ratio": m.get("quick_ratio"),
            "de_ratio": m.get("de_ratio"),
            "ccc": {"dso": m.get("dso"), "dio": m.get("dio"), "dpo": m.get("dpo"),
                    "ccc": m.get("ccc")},
            "ocf_ni": m.get("ocf_ni"), "accruals_pct_rev": m.get("accruals_pct_rev"),
            "retained_earnings_test": buffett.retained_earnings_dollar_test(cd, price_history),
        },
        "bloc_F_peers": peer_block or {
            "note": "Filled in only when the whole list of companies is read together."},
        "bloc_G_smart_money": external.insider_activity(
            edgar_meta.get("_submissions_raw", {})) if "_submissions_raw" in edgar_meta else
            {"note": "The list of filings of this company was not read."},
        "bloc_H_sensitivity": valuation.sensitivity_matrix(cd, w["ke"], sgr_.get("sgr"), rf=w["rf"]),
        "bloc_I_macro": {
            "leading_indicator": external.macro_context(gics_sector, macro_signals,
                pct_revenue_non_us=None),
            "geographic_exposure": segments.geographic_exposure(cd, yf_info),
        },
        "drill_down": {
            "wacc_detail": w,
            "adjustments": adj,
            "reformulation": m.get("reformulation"),
            "net_debt_detail": metrics.net_debt_detail(cd, fy),
            "minority_detail": metrics.minority_detail(cd, fy),
            "stakes_detail": metrics.stakes_detail(cd, fy),
            "tax_detail": metrics.effective_tax(cd, fy),
            "three_statement_10y": {name: cd.history(name, 10) for name in cd.series},
            "source_map_per_tag": build_source_map(cd),
            "edgar_filings_index": edgar_filings_index_url(cd.cik),
        },
    }
    return _nd(report)


# Contrat des champs publiés (équivalent machine de la piste d'audit). Chaque champ d'une ligne y figure.
ROW_UNITS = {
    "ticker": {"unit": "text", "definition": "Ticker of the listing used for the price."},
    "price": {"unit": "per_share", "definition": "Share price used in the valuation, in the currency of the accounts (field currency)."},
    "epv_per_share": {"unit": "per_share", "definition": "Earnings power value per share: NOPAT / WACC minus net debt and minority interests, divided by diluted shares (zero growth)."},
    "re_per_share": {"unit": "per_share", "definition": "Residual earnings value per share (book value plus discounted excess returns)."},
    "epv_vs_price_pct": {"unit": "fraction", "definition": "EPV per share divided by price, minus one.",
                         "sign": "positive = price below the no-growth value"},
    "no_growth_multiple": {"unit": "multiple", "definition": "1 / WACC: what one unit of NOPAT is worth with zero growth (EV / NOPAT behind the EPV)."},
    "implied_growth": {"unit": "fraction", "definition": "Perpetual FCF growth that makes the reverse DCF equal the market enterprise value: (WACC x EV - FCF) / (EV + FCF).",
                       "sign": "higher = the price assumes more growth"},
    "sgr": {"unit": "fraction", "definition": "Sustainable growth rate: ROIC x reinvestment rate (sgr_status says whether it is meaningful)."},
    "implied_minus_sustainable_pts": {"unit": "fraction", "definition": "Implied growth minus sustainable growth, in rate points (0.02 = 2 points).",
                                      "sign": "positive = the price assumes more growth than the company finances itself"},
    "roic_years_above_wacc": {"unit": "text", "definition": "Fiscal years with ROIC above today's WACC / fiscal years counted. Years listed in roic_nm_years are excluded from both numbers."},
    "roic_by_year": {"unit": "fraction", "definition": "Return on invested capital per fiscal year."},
    "roic_nm_years": {"unit": "list", "definition": "Fiscal years whose ROIC is not meaningful (invested capital below thresholds.ic_nm_min_share_of_assets of total assets): excluded from the count."},
    "wacc": {"unit": "fraction", "definition": "Weighted average cost of capital, built on the risk-free rate of the currency of the accounts."},
    "rf": {"unit": "fraction", "definition": "10-year risk-free rate of the currency of the accounts (rf_currency)."},
    "rf_currency": {"unit": "text", "definition": "Currency of the risk-free rate."},
    "rf_proxy": {"unit": "boolean", "definition": "True when the currency has no free 10-year yield and a substitute is used (see flag rf_currency_proxy)."},
    "sgr_status": {"unit": "text", "definition": "ok, n/m (not meaningful, reason in sgr_nm_reason) or N/D (not available)."},
    "sgr_nm_reason": {"unit": "text", "definition": "Why sustainable growth is not meaningful."},
    "sgr_rr": {"unit": "fraction", "definition": "Reinvestment rate used by the sustainable growth rate."},
    "rdcf": {"unit": "object", "definition": "Reverse DCF inputs in the currency of the accounts: ev = market_cap + net_debt + minority (share of the other owners in its subsidiaries, book value) − stakes (shares of unlisted companies), fcf_adj, enough to recompute implied growth at any WACC."},
    "epv_inputs": {"unit": "object", "definition": "EPV inputs in the currency of the accounts: nopat, net_debt and minority (both taken off), stakes (holdings in other companies, added), and diluted shares, enough to recompute EPV at any WACC."},
    "common_rate": {"unit": "object", "definition": "The same company with the risk-free rate of its currency replaced by the common rate (top-level common_rate): wacc, no_growth_multiple, epv_per_share, epv_vs_price_pct, implied_growth, implied_minus_sustainable_pts."},
    "missing_reasons": {"unit": "object", "definition": "Why a field of this row is empty (N/D or null), in a sentence, by field name. Absent when nothing is missing."},
    "flags": {"unit": "list", "definition": "Warnings {id, severity}; severity info < medium < high."},
    "n_flags": {"unit": "count", "definition": "Number of flags."},
    "consensus_median": {"unit": "per_share", "definition": "Median analyst target price (external, Yahoo Finance), in the listing currency."},
    "currency": {"unit": "text", "definition": "Currency of the accounts: prices and per-share values of this row are in it."},
    "source": {"unit": "text", "definition": "Where the financial statements come from."},
    "fiscal_year_end": {"unit": "date", "definition": "End of the last fiscal year used."},
    "stale_financials": {"unit": "boolean", "definition": "True when the last accounts are more than 15 months old."},
    "prix": {"unit": "per_share", "deprecated": True, "replaced_by": "price", "definition": "Deprecated alias of price, removed after schema 2.x."},
    "ecart_pct": {"unit": "fraction", "deprecated": True, "replaced_by": "epv_vs_price_pct", "definition": "Deprecated alias of epv_vs_price_pct, removed after schema 2.x."},
}
SCHEMA_CHANGELOG = [
    {"version": "2.1", "date": "2027-01-02",
     "changes": ["minority interests (book value) taken off epv_per_share and added to rdcf.ev, hence to implied_growth: new field minority in rdcf and epv_inputs"]},
    {"version": "2.0", "date": "2026-11-30",
     "changes": ["prix renamed price (alias kept for 2.x)", "ecart_pct renamed epv_vs_price_pct (alias kept for 2.x)",
                 "score removed (composite score, not a measurement)",
                 "added no_growth_multiple, epv_inputs, implied_minus_sustainable_pts, common_rate, units, schema_version",
                 "flag currency_rate_gap; risk-free rate of currencies without a free yield and without a dollar peg: "
                 "US 10-year adjusted for the inflation gap (Fisher)"]},
]


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def common_rate_wacc(wd: dict, rf_common: float) -> float | None:
    """WACC avec le taux sans risque de la devise des comptes remplacé par rf_common, dans le coût des
    fonds propres ET dans le coût de la dette (avant impôt) : WACC + Δ·E/V + Δ·(1−t)·D/V."""
    w, rf = _num(wd.get("wacc")), _num(wd.get("rf"))
    if w is None or rf is None:
        return None
    delta = rf_common - rf
    e, d, t = _num(wd.get("E")), _num(wd.get("D")) or 0.0, _num(wd.get("tax_rate")) or 0.0
    if wd.get("mode") != "complet" or not e or e + d <= 0:
        return w + delta                                  # all-equity : WACC = Ke
    return w + delta * e / (e + d) + delta * (1 - t) * d / (e + d)


def _common_rf(reports: list[dict]) -> float | None:
    """Taux de la devise de référence de l'ERP, lu dans les rapports (même exécution), sinon relu."""
    for r in reports:
        wd = (r.get("drill_down", {}) or {}).get("wacc_detail", {}) or {}
        if wd.get("rf_currency") == config.COMMON_RF_CURRENCY and not wd.get("rf_proxy") and _num(wd.get("rf")) is not None:
            return wd["rf"]
    try:
        from compute import market_inputs
        return market_inputs.risk_free_info(config.COMMON_RF_CURRENCY)["rf"]
    except Exception:
        return None


def currency_rate_gap_flag(rf, rf_cur, rf_common) -> dict | None:
    """Le taux de la devise des comptes s'écarte d'au moins CURRENCY_RATE_GAP du taux commun."""
    if _num(rf) is None or _num(rf_common) is None or abs(rf - rf_common) < config.CURRENCY_RATE_GAP:
        return None
    low = rf < rf_common
    return {"id": "currency_rate_gap", "severity": "medium",
            "message": (f"Discount rate built on the {rf_cur} risk-free rate ({rf:.2%}) against the common "
                        f"{config.COMMON_RF_CURRENCY} rate ({rf_common:.2%}). A {'lower' if low else 'higher'} rate "
                        f"mechanically {'raises' if low else 'lowers'} EPV and {'lowers' if low else 'raises'} implied "
                        "growth. Compare it with companies in the same currency, or use the common-rate view."),
            "details": {"rf": rf, "rf_currency": rf_cur, "rf_common": rf_common,
                        "common_currency": config.COMMON_RF_CURRENCY, "gap": rf - rf_common,
                        "threshold": config.CURRENCY_RATE_GAP}}


def build_valuation_map(reports: list[dict]) -> dict:
    """Niveau 1 — JSON agrégé pour la Valuation Map (scatter + table triable)."""
    rows = []
    rf_common = _common_rf(reports)
    num = _num
    for r in reports:
        a = r["bloc_A_verdict"]
        epv_blk = a.get("EPV", {}) or {}
        epv_ps = epv_blk.get("epv_per_share")
        price = a.get("prix")
        gap = None
        if num(epv_ps) is not None and num(price):
            gap = round((epv_ps - price) / price, 4)
        meta = r.get("meta", {})
        trends = r.get("bloc_D_trends", {}) or {}
        roic = trends.get("roic_10y", {}) or {}
        ics = trends.get("invested_capital_share_10y", {}) or {}
        wd = r.get("drill_down", {}).get("wacc_detail", {}) or {}
        wacc_v = wd.get("wacc")
        # Exercices où le ROIC est un artefact (capital investi quasi nul) : exclus du compte
        nm_years = sorted(str(y) for y, sh in ics.items()
                          if num(sh) is not None and sh < config.IC_NM_MIN_SHARE_OF_ASSETS)
        valid = {str(y): v for y, v in roic.items() if num(v) is not None and str(y) not in nm_years}
        n_above = (sum(1 for v in valid.values() if v > wacc_v) if num(wacc_v) is not None else None)
        sg = a.get("SGR", {}) or {}
        rd = a.get("reverse_dcf", {}) or {}
        rdi = rd.get("inputs", {}) if isinstance(rd.get("inputs"), dict) else {}
        epi = epv_blk.get("inputs", {}) or {}
        impl = num(rd.get("implied_g"))
        sgr_v = num(sg.get("sgr")) if sg.get("status") == "ok" else None
        # entrées de l'EPV, de quoi le recalculer à n'importe quel WACC
        nopat = (epi["ebit_adj"] * (1 - epi["tax"])
                 if num(epi.get("ebit_adj")) is not None and num(epi.get("tax")) is not None else None)
        shares = (epv_blk["epv_equity"] / epv_ps
                  if num(epv_blk.get("epv_equity")) is not None and num(epv_ps) else None)
        nd, stk = num(epi.get("net_debt")), num(epi.get("stakes")) or 0.0
        mi = num(epi.get("minority")) if nd is not None else None
        # vue à taux commun : même société, taux sans risque de sa devise remplacé par le taux commun
        common = None
        if rf_common is not None:
            wc = common_rate_wacc(wd, rf_common)
            if wc is not None and wc > 0:
                epv_c = (nopat / wc - nd - mi + stk) / shares if None not in (nopat, shares, nd, mi) else None
                ev, fcf = num(rdi.get("ev")), num(rdi.get("fcf_adj"))
                g_c = (wc * ev - fcf) / (ev + fcf) if ev is not None and fcf is not None and fcf > 0 else None
                common = {"wacc": round(wc, 6), "no_growth_multiple": round(1 / wc, 2),
                          "epv_per_share": round(epv_c, 6) if epv_c is not None else "N/D",
                          "epv_vs_price_pct": (round((epv_c - price) / price, 4)
                                               if epv_c is not None and num(price) else "N/D"),
                          "implied_growth": round(g_c, 6) if g_c is not None else "N/D",
                          "implied_minus_sustainable_pts": (round(g_c - sgr_v, 6)
                                                            if g_c is not None and sgr_v is not None else "N/D")}
        flags = [{"id": f.get("id"), "severity": f.get("severity")} for f in r.get("bloc_B_flags", [])]
        rows.append({
            "ticker": r["ticker"], "price": price, "epv_per_share": epv_ps,
            "re_per_share": a.get("RE_valuation", {}).get("re_value_per_share"),
            "epv_vs_price_pct": gap if gap is not None else "N/D",
            "no_growth_multiple": round(1 / wacc_v, 2) if num(wacc_v) else "N/D",
            # Discriminant principal (l'EPV suppose zéro croissance) : ce que le prix exige vs
            # ce que l'entreprise autofinance, et la persistance du ROIC au-dessus du WACC.
            "implied_growth": a.get("reverse_dcf", {}).get("implied_g", "N/D"),
            "sgr": a.get("SGR", {}).get("sgr", "N/D"),
            "implied_minus_sustainable_pts": round(impl - sgr_v, 6) if impl is not None and sgr_v is not None else "N/D",
            "roic_years_above_wacc": (f"{n_above}/{len(valid)}" if n_above is not None and valid else "N/D"),
            # Section 01 (brushing, sparkline, curseur WACC) — tout est recalculable côté client
            "roic_by_year": {str(y): (num(v) if num(v) is not None else "N/D") for y, v in roic.items()},
            "roic_nm_years": nm_years,
            "wacc": num(wacc_v) if num(wacc_v) is not None else "N/D",
            "rf": num(wd.get("rf")) if num(wd.get("rf")) is not None else "N/D",
            "rf_currency": wd.get("rf_currency", "N/D"), "rf_proxy": bool(wd.get("rf_proxy")),
            "sgr_status": sg.get("status", "N/D"), "sgr_nm_reason": sg.get("nm_reason"),
            "sgr_rr": num(sg.get("rr")) if num(sg.get("rr")) is not None else "N/D",
            "rdcf": {"ev": num(rdi.get("ev")), "fcf_adj": num(rdi.get("fcf_adj")),
                     "market_cap": num(wd.get("E")), "net_debt": nd, "minority": num(rdi.get("minority")), "stakes": num(rdi.get("stakes")) or 0.0,
                     "fiscal_year": r.get("fiscal_year"), "fcf_basis": rdi.get("fcf_basis", "last_year")},
            "epv_inputs": {"nopat": nopat, "net_debt": nd, "minority": mi, "stakes": stk, "shares": shares},
            "common_rate": common if common is not None else "N/D",
            "flags": flags,
            "n_flags": len(flags),
            "consensus_median": a.get("consensus", {}).get("target_median", "N/D"),
            "currency": meta.get("reporting_currency", "N/D"),
            "source": meta.get("source", "N/D"),
            "fiscal_year_end": meta.get("fiscal_year_end", "N/D"),
            "stale_financials": meta.get("stale_financials", False),
            # alias dépréciés (schéma 2.x) : les lecteurs de la 1.x continuent de fonctionner
            "prix": price, "ecart_pct": gap if gap is not None else "N/D",
        })
    return {"as_of": datetime.date.today().isoformat(), "schema_version": config.VALUATION_MAP_SCHEMA_VERSION,
            "changelog": SCHEMA_CHANGELOG, "rows": rows,
            "note": "price and per-share values in the currency of the accounts (field currency)",
            "common_rate": {"rf": rf_common, "currency": config.COMMON_RF_CURRENCY,
                            "definition": ("Risk-free rate of the currency in which the equity risk premium is measured "
                                           "(Damodaran implied ERP: S&P 500 against the US 10-year). The common-rate view "
                                           "swaps each company's own risk-free rate for this one, in the cost of equity and "
                                           "in the cost of debt; beta, leverage and tax stay the company's own."),
                            "gap_flag_threshold": config.CURRENCY_RATE_GAP},
            "units": ROW_UNITS,
            # seuils publiés avec les données : la page les affiche, elle ne les recode pas
            "out_of_scope": config.OUT_OF_SCOPE,
            "thresholds": {"sgr_nm_rr_min": config.SGR_NM_RR_MIN, "sgr_nm_rr_max": config.SGR_NM_RR_MAX,
                           "ic_nm_min_share_of_assets": config.IC_NM_MIN_SHARE_OF_ASSETS,
                           "terminal_g_ke_gap": config.TERMINAL_G_KE_GAP,
                           "cross_check_tol": config.CROSS_CHECK_TOL,
                           "tax_rate_valid_range": list(config.TAX_RATE_VALID_RANGE),
                           "currency_rate_gap": config.CURRENCY_RATE_GAP}}


def apply_universe_flags(reports: list[dict], vmap: dict) -> list[dict]:
    """Flags qui dépendent de l'univers (écart de taux de devise) : ajoutés à la ligne de la carte ET au
    rapport de la société, pour que table, fiche et panneau d'audit montrent la même chose."""
    rf_common = (vmap.get("common_rate") or {}).get("rf")
    rows = {row["ticker"]: row for row in vmap["rows"]}
    for r in reports:
        r["bloc_B_flags"] = [f for f in r.get("bloc_B_flags", []) if f.get("id") != "currency_rate_gap"]
        wd = (r.get("drill_down", {}) or {}).get("wacc_detail", {}) or {}
        f = currency_rate_gap_flag(_num(wd.get("rf")), wd.get("rf_currency"), rf_common)
        row = rows.get(r["ticker"])
        if row is not None:
            row["flags"] = [x for x in row["flags"] if x["id"] != "currency_rate_gap"]
        if f:
            r["bloc_B_flags"].append(f)
            if row is not None:
                row["flags"].append({"id": f["id"], "severity": f["severity"]})
        if row is not None:
            row["n_flags"] = len(row["flags"])
    return reports


def save(obj: dict, path: str):
    # encoding explicite : sous Windows le défaut est cp1252 (casse €, ≤, ×…)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, default=str)

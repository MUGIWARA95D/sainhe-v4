"""WACC + Valorisation intrinsèque (.txt Couche 3 : WACC, EPV, Reverse DCF, SGR,
RE Valuation statique, sensibilité WACC, sensitivity matrix).
Aucune prédiction : seuls Reverse DCF (implied), SGR (data-driven) et plages historiques.
"""
from __future__ import annotations
import statistics
import config
from edgar.xbrl_parser import CompanyData
from compute import metrics, market_inputs
from compute.adjustments import adjust


# ------------------------------------------------------------------ WACC (.txt sous-module)
def wacc(cd: CompanyData, price: float | None, beta: float | None = None,
         rf: float | None = None, erp: float | None = None, currency: str | None = "USD") -> dict:
    """Sources : Couche 2 (Kd, T, D) + Yahoo (E = shares × prix) + Macro SAINHE (Rf, ERP, β).
    Rf live (US 10Y du dashboard) ; β ajusté Blume ; Kd N/D avec dette > 0 → WACC = Ke
    (all-equity, PRUDENT : surestime le WACC) au lieu d'un coût de la dette à 0 %."""
    rf_src, rf_proxy, rf_cur, rf_reason = "argument", False, (currency or "USD").upper(), None
    rf_infl = None
    if rf is None:   # taux souverain 10 ans de la devise des COMPTES (flux et taux cohérents)
        info = market_inputs.risk_free_info(currency)
        rf, rf_src, rf_proxy, rf_cur = info["rf"], info["source"], info["proxy"], info["currency"]
        rf_reason = info.get("proxy_reason")
        rf_infl = info.get("inflation")
    erp_meta = {"source": "argument", "date": None, "url": None}
    if erp is None:
        e = market_inputs.erp_info()
        erp, erp_meta = e["erp"], {"source": e["source"], "date": e["date"], "url": e["url"]}
    beta_raw = beta
    beta = config.DEFAULT_BETA if beta is None else market_inputs.blume_beta(beta)

    m = metrics.derive(cd)
    fy = m.get("fy")
    shares = cd.value("shares_diluted", fy) or cd.value("shares_outstanding", fy)
    ke = rf + beta * erp
    kd = m.get("kd")
    t = m.get("effective_tax_rate") or 0.0
    e = (shares * price) if (shares and price) else None
    d = (cd.value("lt_debt", fy) or 0) + (cd.value("st_debt", fy) or 0) \
        + (cd.value("finance_lease_liab", fy) or 0)

    if e is None or (e + d) == 0:
        w = ke  # fallback all-equity, documenté dans l'output
        detail = "all-equity: share price or share count N/D"
    elif kd is None and d > 0:
        # Avant : (kd or 0.0) → dette gratuite → WACC artificiellement bas (KO 5,5 %).
        w = ke
        detail = "all-equity: cost of debt N/D (cautious: the WACC is overstated)"
    else:
        v = e + d
        w = ke * (e / v) + (kd or 0.0) * (1 - t) * (d / v)
        detail = "complet"
    return {"wacc": w, "ke": ke, "kd": kd, "tax_rate": t, "E": e, "D": d,
            "rf": rf, "rf_source": rf_src, "rf_currency": rf_cur, "rf_proxy": rf_proxy, "rf_proxy_reason": rf_reason, "rf_inflation": rf_infl,
            "erp": erp, "erp_source": erp_meta["source"], "erp_date": erp_meta["date"], "erp_url": erp_meta["url"],
            "beta": beta, "beta_raw": beta_raw, "mode": detail}


# ------------------------------------------------------------------ EPV (Greenwald)
def epv(cd: CompanyData, wacc_value: float, fy: int | None = None) -> dict:
    """EPV = Adjusted EBIT × (1−T) / WACC → enterprise ; equity = EPV − Net Debt − minority interests + holdings in other companies ; /shares."""
    adj = adjust(cd, fy)
    fy = adj["fy"]
    t = metrics.derive(cd, fy).get("effective_tax_rate")
    ebit_adj = adj["ebit_adj"]
    if ebit_adj is None or not wacc_value or t is None:   # avant : impôt N/D → 0 %
        return {"epv_ev": None, "epv_equity": None, "epv_per_share": None,
                "note": "EPV needs operating income, a cost of capital and a tax rate: one of them is absent this year."}
    ev = ebit_adj * (1 - t) / wacc_value
    nd = metrics.net_debt(cd, fy)
    if nd is None:   # avant : `or 0.0` → dette nette inconnue traitée comme nulle
        return {"epv_ev": ev, "epv_equity": None, "epv_per_share": None,
                "note": "Net debt is absent from the accounts of this year, so the value left to shareholders cannot be computed.",
                "inputs": {"ebit_adj": ebit_adj, "tax": t, "wacc": wacc_value, "net_debt": None}}
    minority = metrics.minority_detail(cd, fy)["value"]
    if minority is None:
        return {"epv_ev": ev, "epv_equity": None, "epv_per_share": None, "note": metrics.NO_MINORITY,
                "inputs": {"ebit_adj": ebit_adj, "tax": t, "wacc": wacc_value, "net_debt": nd, "minority": None}}
    stakes = metrics.stakes_detail(cd, fy)["in_epv"]
    eq_val = ev - nd - minority + stakes
    shares = cd.value("shares_diluted", fy) or cd.value("shares_outstanding", fy)
    return {"epv_ev": ev, "epv_equity": eq_val,
            "epv_per_share": (eq_val / shares) if shares else None,
            "inputs": {"ebit_adj": ebit_adj, "tax": t, "wacc": wacc_value, "net_debt": nd, "minority": minority, "stakes": stakes}}


# ------------------------------------------------------------------ Reverse DCF
def reverse_dcf(cd: CompanyData, price: float, wacc_value: float) -> dict:
    """Résout g implicite : EV_marché = FCF_adj × (1+g) / (WACC − g)  (Gordon inversé).
    g = (WACC×EV − FCF) / (EV + FCF). Flag si g > 15% (.txt)."""
    m = metrics.derive(cd)
    fy = m.get("fy")
    fcf = m.get("fcf_adj")
    shares = cd.value("shares_diluted", fy) or cd.value("shares_outstanding", fy)
    nd = m.get("net_debt")   # avant : `or 0.0` → N/D traité comme nul
    basis, years = "last_year", [fy]
    if fcf is not None and fcf <= 0:
        # dernier exercice négatif : médiane des derniers exercices (publiés) si elle est positive
        ys = cd.years("ocf")[-config.REVERSE_DCF_MEDIAN_FCF_YEARS:]
        hist = [(y, metrics.derive(cd, y).get("fcf_adj")) for y in ys]
        vals = sorted(v for _, v in hist if v is not None)
        med = (vals[len(vals) // 2] if len(vals) % 2 else (vals[len(vals) // 2 - 1] + vals[len(vals) // 2]) / 2) \
            if len(vals) >= 3 else None
        if med is not None and med > 0:
            fcf, basis, years = med, "median_5y", [y for y, v in hist if v is not None]
    if None in (fcf, shares, nd) or price is None or fcf <= 0:
        return {"implied_g": None, "flag_unrealistic": False,
                "note": "The reverse DCF needs a positive free cash flow (this year or in the median of the last years), a share count and a known net debt."}
    minority = metrics.minority_detail(cd, fy)["value"]
    if minority is None:
        return {"implied_g": None, "flag_unrealistic": False, "note": metrics.NO_MINORITY}
    stakes = metrics.stakes_detail(cd, fy)["in_ev"]
    ev = price * shares + nd + minority - stakes
    if ev <= 0:
        return {"implied_g": None, "flag_unrealistic": False,
                "note": "The market value is below the net cash and the holdings: the price leaves nothing for the business, so no growth can be read from it."}
    g = (wacc_value * ev - fcf) / (ev + fcf)
    return {"implied_g": g, "flag_unrealistic": g > config.REVERSE_DCF_IMPLIED_G_FLAG,
            "inputs": {"ev": ev, "minority": minority, "stakes": stakes, "fcf_adj": fcf, "wacc": wacc_value, "fcf_basis": basis, "fcf_years": years}}


# ------------------------------------------------------------------ SGR
def sgr(cd: CompanyData, fy: int | None = None) -> dict:
    """SGR = ROIC × RR ; RR = (CapEx − D&A + ΔNWC) / NOPAT ; ΔNWC = Δ(AR + Inv − AP) YoY.
    100% XBRL, zéro hypothèse (.txt)."""
    m = metrics.derive(cd, fy)
    fy = m.get("fy")
    # Année précédente prise sur le chiffre d'affaires (avant : sur AR, absent chez LMT/GEV
    # → SGR N/D alors que stocks et fournisseurs étaient publiés)
    years = cd.years("revenue") or cd.years("ar")
    prev = max((y for y in years if y < fy), default=None) if fy else None
    if prev is None:
        return {"sgr": None, "rr": None, "note": "Sustainable growth needs two fiscal years of accounts: only one could be read."}

    def nwc(y):
        ar, inv, ap = cd.value("ar", y), cd.value("inventory", y), cd.value("ap", y)
        if ar is None and inv is None and ap is None:
            return None
        return (ar or 0) + (inv or 0) - (ap or 0)

    nwc_now, nwc_prev = nwc(fy), nwc(prev)
    capex, da, nopat = cd.value("capex", fy), cd.value("dep_amort", fy), m.get("nopat")
    if None in (nwc_now, nwc_prev, capex, da) or nopat in (None, 0):
        gone = [n for n, v in (("receivables, inventory and payables", nwc_now), (f"the same lines for {prev}", nwc_prev),
                               ("capital expenditure", capex), ("total depreciation and amortisation", da),
                               ("after-tax operating profit", nopat or None)) if v is None]
        return {"sgr": None, "rr": None, "roic": m.get("roic"), "note": f"Absent from the accounts of fiscal year {fy}: {'; '.join(gone)}."}
    rr = (capex - da + (nwc_now - nwc_prev)) / nopat
    roic = m.get("roic")
    status, reason = sgr_status(rr, m.get("invested_capital"), cd.value("total_assets", fy))
    return {"sgr": (roic * rr) if roic is not None else None, "rr": rr, "roic": roic,
            "status": status, "nm_reason": reason,
            "invested_capital_share_of_assets": ic_share(m.get("invested_capital"),
                                                         cd.value("total_assets", fy))}


def ic_share(invested: float | None, total_assets: float | None) -> float | None:
    """Capital investi / actif total (None si l'un des deux est N/D)."""
    if invested is None or not total_assets:
        return None
    return invested / total_assets


def roic_meaningful(invested: float | None, total_assets: float | None) -> bool | None:
    """False si le capital investi est ≤ 0 ou < IC_NM_MIN_SHARE_OF_ASSETS de l'actif (ROIC =
    artefact d'un dénominateur quasi nul) ; None si non évaluable (N/D)."""
    sh = ic_share(invested, total_assets)
    if sh is None:
        return None
    return invested > 0 and sh >= config.IC_NM_MIN_SHARE_OF_ASSETS


def sgr_status(rr: float | None, invested: float | None, total_assets: float | None) -> tuple[str, str | None]:
    """(« ok » | « n/m » | « N/D », raison). Seuils : config.SGR_NM_* et IC_NM_MIN_SHARE_OF_ASSETS.
    Raisons : invested_capital_near_zero, negative_net_reinvestment, reinvestment_exceeds_nopat."""
    if rr is None:
        return "N/D", None
    if roic_meaningful(invested, total_assets) is False:
        return "n/m", "invested_capital_near_zero"
    if rr < config.SGR_NM_RR_MIN:
        return "n/m", "negative_net_reinvestment"
    if rr > config.SGR_NM_RR_MAX:
        return "n/m", "reinvestment_exceeds_nopat"
    return "ok", None


# ------------------------------------------------------------------ RE statique
def residual_earnings_static(cd: CompanyData, ke: float, g: float | None,
                             rf: float | None = None) -> dict:
    """V₀ = B₀ + Σ_{t=1..5} RE/(1+ke)^t + CV ; RE = Adjusted NI − ke×B₀ constant (statique).
    CV = RE×(1+g)/(ke−g) actualisé. g = min(SGR, ke−50bps) pour éviter la divergence (.txt)."""
    adj = adjust(cd)
    fy = adj["fy"]
    b0 = cd.value("equity", fy)
    ni_adj = adj["ni_adj"]
    shares = cd.value("shares_diluted", fy) or cd.value("shares_outstanding", fy)
    if None in (b0, ni_adj) or not ke:
        return {"re_value_per_share": None}
    g_sgr = g
    g = 0.0 if g is None else min(g, terminal_g_cap(ke, rf))
    g = max(g, 0.0)
    re = ni_adj - ke * b0
    pv = sum(re / (1 + ke) ** t for t in range(1, config.RE_HORIZON_YEARS + 1))
    cv = (re * (1 + g) / (ke - g)) / (1 + ke) ** config.RE_HORIZON_YEARS
    v0 = b0 + pv + cv
    return {"re_value_equity": v0,
            "re_value_per_share": (v0 / shares) if shares else None,
            "inputs": {"B0": b0, "RE": re, "ke": ke, "g": g, "g_sgr": g_sgr,
                       "g_cap": terminal_g_cap(ke, rf)}}


def terminal_g_cap(ke: float, rf: float | None = None) -> float:
    """Croissance PERPÉTUELLE plafonnée à min(Rf, ke − TERMINAL_G_KE_GAP).
    Avant : min(SGR, ke − 0,5 pt) → jusqu'à 9,5 % à perpétuité, CV multipliée par 200
    (GEV SGR 146 % → RE +195 %, MSFT +251 %, NVDA +277 %). Une entreprise ne peut croître
    durablement plus vite que l'économie nominale (≈ taux sans risque)."""
    if rf is None:
        rf, _ = market_inputs.risk_free()
    return max(0.0, min(rf, ke - config.TERMINAL_G_KE_GAP))


# ------------------------------------------------------------------ Sensibilité au WACC
def wacc_sensitivity(cd: CompanyData, wacc_value: float) -> dict:
    """EPV à WACC ±100bps (.txt Sensibilité WACC)."""
    bp = config.WACC_SENSITIVITY_BPS
    return {"minus_100bps": epv(cd, wacc_value - bp)["epv_per_share"],
            "central": epv(cd, wacc_value)["epv_per_share"],
            "plus_100bps": epv(cd, wacc_value + bp)["epv_per_share"]}


# ------------------------------------------------------------------ Sensitivity matrix
def sensitivity_matrix(cd: CompanyData, ke: float, sgr_value: float | None,
                       rf: float | None = None) -> dict:
    """Grille NOPAT margin (percentiles historiques) × croissance terminale (fractions du
    PLAFOND min(Rf, ke − 2 pts)), valeur par cellule via RE statique (.txt Couche 4).
    Avant : fractions du SGR, toutes écrasées par le plafond → axe g constant (NVDA : 5 × 5,05 %),
    matrice sans information. sgr_value conservé pour la signature (non utilisé)."""
    fy = (cd.years("revenue") or [None])[-1]
    rev = cd.value("revenue", fy)
    b0 = cd.value("equity", fy)
    shares = cd.value("shares_diluted", fy) or cd.value("shares_outstanding", fy)
    margins_hist = [m for m in (metrics.derive(cd, y).get("nopat_margin")
                    for y in cd.years("revenue")[-10:]) if m is not None]
    if None in (rev, b0, shares) or not ke:
        return {"matrix": None, "note": "The table needs revenue, equity and a share count: one of them is absent from the last fiscal year."}
    if len(margins_hist) < 3:
        return {"matrix": None, "note": f"The table needs three fiscal years with an after-tax operating margin: the accounts read give {len(margins_hist)}."}
    qs = statistics.quantiles(margins_hist, n=10)  # déciles
    margin_axis = [qs[0], qs[1], statistics.median(margins_hist), qs[6], qs[8]]  # ~p10..p90
    cap = terminal_g_cap(ke, rf)
    g_axis = [cap * f for f in config.SENSITIVITY_G_SHARES_OF_CAP]

    rows = []
    for m_ in margin_axis:
        row = []
        for g in g_axis:
            ni = rev * m_
            re = ni - ke * b0
            pv = sum(re / (1 + ke) ** t for t in range(1, config.RE_HORIZON_YEARS + 1))
            cv = (re * (1 + max(g, 0)) / (ke - max(g, 0))) / (1 + ke) ** config.RE_HORIZON_YEARS
            row.append(round((b0 + pv + cv) / shares, 2))
        rows.append(row)
    return {"margin_axis": [round(m_, 4) for m_ in margin_axis],
            "g_axis": [round(g, 4) for g in g_axis], "matrix": rows}

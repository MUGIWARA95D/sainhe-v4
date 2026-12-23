"""
box_06_portfolio.py — Scanner watchlist personnelle.
"""

import sqlite3

from boxes._base import day_span, last_two_days, longest_closure

# ════════════════════════════════════════════════════════════
# ── 1. META
# ════════════════════════════════════════════════════════════
META = {
    "id"         : "box_06_portfolio",
    "titre"      : "Portfolio Scanner",
    "description": "Technical scan of your personal watchlist.",
    "icone"      : "🔍",
    "largeur"    : "full",
}

# Tri par défaut de la watchlist
# Modifie pour changer le critère : "ret_3m" | "ret_6m" | "ret_1y" | "chg_pct"
# (Le composite 'score' a été retiré pour des raisons de rigueur.)
TRI_DEFAUT      = "ret_3m"
TRI_DESCENDANT  = True


# ════════════════════════════════════════════════════════════
# ── 2. QUERY
# ════════════════════════════════════════════════════════════

def _fetch_watchlist(con: sqlite3.Connection) -> list[dict]:
    """
    Lit toutes les données de snapshot pour les tickers de type 'watchlist'.
    Modifie les colonnes SELECT pour ajouter/retirer des indicateurs.
    """
    rows = con.execute(
        """
        SELECT
            ti.ticker,
            ti.nom,
            ti.secteur,
            ti.devise,
            s.close,
            s.chg_pct,
            s.ret_1m,
            s.ret_3m,
            s.ret_6m,
            s.ret_1y,
            s.dma_50,
            s.dma_200,
            s.above_dma200,
            s.rvol,
            s.rvol_dir,
            s.mfi,
            s.obv_dir,
            s.sparkline_json,
            s.ts_update
        FROM ticker_info ti
        LEFT JOIN snapshot s ON s.ticker = ti.ticker
        WHERE ti.type  = 'watchlist'
          AND ti.actif = 1
        """,
    ).fetchall()

    # Portfolio surfaces only documented, defensible signals:
    #   - explicit returns (1M/3M/6M/1Y, raw price math)
    #   - DMA200 above/below (classical 200-day MA cross)
    #   - RVOL (volume vs 20-day average — standard liquidity gauge)
    #   - MFI 50d + OBV 90d direction (Quong-Soudack '89, Granville '63)
    # No composite scores — retired entirely from this box.
    cols = [
        "ticker", "nom", "secteur", "devise",
        "close", "chg_pct",
        "ret_1m", "ret_3m", "ret_6m", "ret_1y",
        "dma_50", "dma_200", "above_dma200",
        "rvol", "rvol_dir",
        "mfi", "obv_dir",
        "sparkline_json", "ts_update",
    ]
    # ticker_info keeps tickers removed from config.WATCHLIST (INSERT OR IGNORE): GAZP and SPACEX
    # were still listed with no data at all. The watchlist in config.py is the only authority.
    from config import WATCHLIST
    items = [dict(zip(cols, r)) for r in rows if r[0] in WATCHLIST]
    names = [i["ticker"] for i in items]
    days, shut = last_two_days(con, names), longest_closure(con, names)
    for i in items:
        i["longest_closure_days"] = shut.get(i["ticker"])
        i["previous_price_date"], i["price_date"] = days.get(i["ticker"], (None, None))
    return items


# ════════════════════════════════════════════════════════════
# ── 3. FORMAT
# ════════════════════════════════════════════════════════════

def render(con: sqlite3.Connection, lang: str = "EN", currency: str = "USD") -> dict:
    """
    Retourne :
    {
      "meta": META,
      "data": {
        "currency": str,
        "tickers": [
          {
            ticker, nom, secteur,
            close (converti), chg_pct,
            ret_1m, ret_3m, ret_6m, ret_1y,
            dma_50, dma_200, above_dma200,
            rvol, rvol_dir,
            mfi, obv_dir,
            signal,           ← lecture de tendance : "UPTREND" | "MIXED" | "DOWNTREND"
            sparkline_json,
            ts_update,
          },
          ...  (trié par ret_3m DESC par défaut)
        ],
        "total": int,
      }
    }
    """
    items = _fetch_watchlist(con)

    # Tri
    # stale price: the source stopped publishing (ts_update is the time of the CALCULATION, not of the price)
    from datetime import date
    from config import STALE_PRICE_DAYS
    dates = [i["price_date"] for i in items if i.get("price_date")]
    newest = max(dates) if dates else None

    def _stale(d):
        if not d or not newest:
            return False
        return (date.fromisoformat(newest[:10]) - date.fromisoformat(d[:10])).days > STALE_PRICE_DAYS

    # Tri : rendement décroissant ; un prix figé (Gazprom depuis le 20 nov.) ou sans rendement (Anthropic, cotée
    # depuis 3 semaines) passe en fin de liste — il occupait la tête avec un chiffre qui ne bouge plus (audit 12 déc.).
    ranked = sorted([x for x in items if x[TRI_DEFAUT] is not None and not _stale(x.get("price_date"))],
                    key=lambda x: x[TRI_DEFAUT], reverse=TRI_DESCENDANT)
    rest = sorted([x for x in items if x not in ranked], key=lambda x: (x[TRI_DEFAUT] is None, x["ticker"]))
    items_sorted = ranked + rest

    tickers_out = []
    for item in items_sorted:
        signal = _compute_signal(item)

        tickers_out.append({
            "ticker"         : item["ticker"],
            "nom"            : item["nom"],
            "secteur"        : item["secteur"],
            "native_devise"  : item["devise"] or "USD",  # devise native pour fxFmt côté client
            "close"          : round(item["close"], 2)   if item["close"]   is not None else None,
            "dma_50"         : round(item["dma_50"], 2)  if item["dma_50"]  is not None else None,
            "dma_200"        : round(item["dma_200"], 2) if item["dma_200"] is not None else None,
            "chg_pct"        : item["chg_pct"],
            "ret_1m"         : item["ret_1m"],
            "ret_3m"         : item["ret_3m"],
            "ret_6m"         : item["ret_6m"],
            "ret_1y"         : item["ret_1y"],
            "above_dma200"   : item["above_dma200"],
            "rvol"           : item["rvol"],
            "rvol_dir"       : item["rvol_dir"],
            "mfi"            : item["mfi"],
            "obv_dir"        : item["obv_dir"],
            "signal"         : signal,
            "evidence"       : _build_evidence(item),
            "sparkline"      : item["sparkline_json"],
            "ts_update"      : item["ts_update"],
            "price_date"     : item["price_date"],
            "previous_price_date": item["previous_price_date"],     # chg_pct runs between these two days
            "change_days"    : day_span(item["previous_price_date"], item["price_date"]) if item["previous_price_date"] else None,
            "longest_closure_days": item["longest_closure_days"],   # facts.py: a holiday is not a dead source
            "price_stale"    : _stale(item["price_date"]),
        })

    return {
        "meta": META,
        "data": {
            "currency": currency,
            "tickers" : tickers_out,
            "total"   : len(tickers_out),
        },
    }


def _build_evidence(item: dict) -> str:
    """
    Texte lisible résumant les signaux clés du ticker.
    Only documented signals — no composite score.
    """
    parts = []
    r3 = item.get("ret_3m")
    if r3 is not None:
        parts.append("3M: 0.0%" if round(r3 * 100, 1) == 0 else f"3M: {r3*100:+.1f}%")
    if item.get("above_dma200") is not None:
        parts.append("DMA200: " + ("↑" if item["above_dma200"] else "↓"))
    obv = item.get("obv_dir")
    if obv is not None:
        if obv == 1:    parts.append("OBV: acc")
        elif obv == -1: parts.append("OBV: dist")
    mfi = item.get("mfi")
    if mfi is not None:
        parts.append(f"MFI: {mfi:.0f}")
    rv = item.get("rvol")
    if rv is not None:
        parts.append(f"RVOL: {rv:.2f}")
    return " · ".join(parts) if parts else "—"


def _compute_signal(item: dict) -> str:
    """
    Trend reading UPTREND/MIXED/DOWNTREND built from independent documented signals
    (no composite score). It names the measured state, never an action: the labels were
    Buy/Watch/Avoid until 30 Nov 2026 — the canonical words of a recommendation.

      UPTREND   : 3M return > +5%  AND  DMA200 above  AND  OBV not distributing
      DOWNTREND : 3M return < −5%  OR  (DMA200 below AND OBV distributing)
      MIXED     : otherwise

    3M return is the trader's de-facto medium-term trend (cf. AQR Momentum
    12-1 month signal — same family, shorter horizon).
    """
    r3    = item.get("ret_3m")
    above = item.get("above_dma200")
    obv   = item.get("obv_dir")

    if r3 is None:
        return "N/A"

    distributing = (obv == -1)

    if r3 > 0.05 and above == 1 and not distributing:
        return "UPTREND"
    if r3 < -0.05 or (above == 0 and distributing):
        return "DOWNTREND"
    return "MIXED"

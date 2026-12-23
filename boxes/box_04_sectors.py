"""
box_04_sectors.py — Rotation sectorielle (16 secteurs × 4 régions).
"""

import json
import sqlite3
from collections import defaultdict

from config import SECTOR_TICKERS

# ════════════════════════════════════════════════════════════
# ── 1. META
# ════════════════════════════════════════════════════════════
META = {
    "id"         : "box_04_sectors",
    "titre"      : "Valuation",
    "description": "Price-driven sector view — momentum scores, relative performance and trend across 16 sectors × 4 regions.",
    "icone"      : "💰",
    "largeur"    : "full",
}

# Ordre d'affichage des secteurs (correspond à SECTOR_TICKERS dans config.py)
# Modifie cette liste pour changer l'ordre ou masquer des secteurs
SECTEURS_ORDRE = [
    "Tech & Semis", "Robotics & MedTech", "Healthcare & Pharma",
    "Finance & Transac.", "Strategic Materials", "Energy",
    "Defense & Aerospace", "EV & Clean Energy", "Space",
    "Luxury", "Agriculture", "Infra & Water",
    "Consumer Staples", "Digital Assets", "Industrials", "Chemicals",
]

REGIONS_ORDRE = ["MONDE", "USA", "EU", "ASIE"]


# ════════════════════════════════════════════════════════════
# ── 2. QUERY
# ════════════════════════════════════════════════════════════

def _fetch_multi_sparklines(con: sqlite3.Connection, tickers: list[str]) -> dict[str, dict]:
    """
    Pour chaque ticker, retourne 5 sparklines JSON correspondant aux périodes :
      spark_today (7d) · spark_1m (21d) · spark_3m (63d) · spark_6m (126d) · spark_1y (252d)
    Utilisé pour que le mini-graphe se mette à jour avec le sélecteur de période.
    """
    if not tickers:
        return {}
    ph   = ",".join("?" * len(tickers))
    rows = con.execute(
        f"SELECT ticker, close FROM prices WHERE ticker IN ({ph}) ORDER BY ticker, date DESC",
        tickers,
    ).fetchall()

    by_t: dict[str, list] = defaultdict(list)
    for t, c in rows:
        if c is not None:
            by_t[t].append(c)          # ordre DESC

    result = {}
    for t, cls_desc in by_t.items():
        cls = list(reversed(cls_desc))  # remettre en ASC
        def _sp(n: int) -> str:
            sl = cls[-n:] if len(cls) >= n else cls
            return json.dumps([round(x, 4) for x in sl])
        result[t] = {
            "spark_today": _sp(7),
            "spark_1m"   : _sp(21),
            "spark_3m"   : _sp(63),
            "spark_6m"   : _sp(126),
            "spark_1y"   : _sp(252),
        }
    return result


def _fetch_price_dates(con: sqlite3.Connection, tickers: list[str]) -> dict[str, str]:
    """Day of the last close of each ETF. Beside the rows, not inside: the page embeds the rows, only /data/sectors.json needs the days."""
    ph = ",".join("?" * len(tickers))
    return dict(con.execute(f"SELECT ticker, MAX(date) FROM prices WHERE ticker IN ({ph}) GROUP BY ticker ORDER BY ticker", tickers).fetchall())


def _fetch_etf_snapshots(con: sqlite3.Connection) -> dict[tuple, dict]:
    """
    Lit snapshot + ticker_info pour tous les ETFs sectoriels.
    Retourne un dict {(secteur, region): données}.
    Modifie les colonnes SELECT pour ajouter des indicateurs.

    Le couple (secteur, region) vient de SECTOR_TICKERS (config), PAS de
    ticker_info : ticker est la clé primaire de ticker_info, donc un ETF utilisé
    dans plusieurs cases (IBIT ×4, PPA, UFO, MOO…) n'y a qu'une seule ligne et
    n'apparaissait que dans la première case. Même logique que box_05_rotation.
    """
    rows = con.execute(
        """
        SELECT
            ti.ticker,
            s.close,
            s.chg_pct,
            s.ret_1m,
            s.ret_3m,
            s.ret_6m,
            s.ret_1y,
            s.score,
            s.above_dma200,
            s.sparkline_json
        FROM snapshot s
        JOIN ticker_info ti ON ti.ticker = s.ticker
        WHERE ti.type = 'etf_sector'
          AND ti.actif = 1
        """,
    ).fetchall()

    cols = [
        "ticker", "close", "chg_pct",
        "ret_1m", "ret_3m", "ret_6m", "ret_1y",
        "score", "above_dma200", "sparkline_json",
    ]
    by_ticker = {r[0]: dict(zip(cols, r)) for r in rows}
    result = {}
    for secteur, regions in SECTOR_TICKERS.items():
        for region, ticker in regions.items():
            if ticker and ticker in by_ticker:
                result[(secteur, region)] = {**by_ticker[ticker], "secteur": secteur, "region": region}
    return result


def _fetch_rperf(con: sqlite3.Connection) -> dict[tuple, dict]:
    """
    Lit la dernière R-Perf par (secteur, region).
    Modifie les fenêtres SELECT pour changer les colonnes R-Perf affichées.
    """
    rows = con.execute(
        """
        SELECT secteur, region, rperf_1m, rperf_3m, rperf_6m, rperf_1y
        FROM (
            SELECT *,
                   ROW_NUMBER() OVER (
                       PARTITION BY secteur, region
                       ORDER BY date DESC
                   ) AS rn
            FROM rperf
        )
        WHERE rn = 1
        """,
    ).fetchall()

    result = {}
    for r in rows:
        result[(r[0], r[1])] = {
            "rperf_1m": r[2],
            "rperf_3m": r[3],
            "rperf_6m": r[4],
            "rperf_1y": r[5],
        }
    return result


# ════════════════════════════════════════════════════════════
# ── 3. FORMAT
# ════════════════════════════════════════════════════════════

def render(con: sqlite3.Connection, lang: str = "EN", currency: str = "USD") -> dict:
    """
    Retourne :
    {
      "meta": META,
      "data": {
        "secteurs": [
          {
            "nom": "Tech & Semis",
            "regions": {
              "MONDE": { ticker, close, chg_pct, ret_1m..ret_1y, score, above_dma200, rperf_1m..rperf_1y, sparkline },
              "USA":   { ... },
              "EU":    { ... },
              "ASIE":  { ... },
            }
          },
          ...  (16 secteurs)
        ]
      }
    }
    """
    snaps  = _fetch_etf_snapshots(con)
    rperfs = _fetch_rperf(con)

    # Collecte tous les tickers pour générer les sparklines multi-périodes
    all_tickers = list({d["ticker"] for d in snaps.values() if d.get("ticker")})
    multi_sparks = _fetch_multi_sparklines(con, all_tickers)

    secteurs_out = []
    for secteur in SECTEURS_ORDRE:
        regions_out = {}
        for region in REGIONS_ORDRE:
            snap  = snaps.get((secteur, region), {})
            rperf = rperfs.get((secteur, region), {})

            if not snap:
                regions_out[region] = None   # affiché comme " — " dans le template
                continue

            ticker = snap.get("ticker")
            sparks = multi_sparks.get(ticker, {})

            regions_out[region] = {
                "ticker"      : ticker,
                "close"       : snap.get("close"),
                "chg_pct"     : snap.get("chg_pct"),
                "ret_1m"      : snap.get("ret_1m"),
                "ret_3m"      : snap.get("ret_3m"),
                "ret_6m"      : snap.get("ret_6m"),
                "ret_1y"      : snap.get("ret_1y"),
                "score"       : snap.get("score"),
                "above_dma200": snap.get("above_dma200"),
                # Sparklines par période (remplace sparkline unique)
                "spark_today" : sparks.get("spark_today", snap.get("sparkline_json")),
                "spark_1m"    : sparks.get("spark_1m"),
                "spark_3m"    : sparks.get("spark_3m"),
                "spark_6m"    : sparks.get("spark_6m"),
                "spark_1y"    : sparks.get("spark_1y"),
                # R-Perf vs MONDE (absent pour MONDE lui-même)
                "rperf_1m"    : rperf.get("rperf_1m"),
                "rperf_3m"    : rperf.get("rperf_3m"),
                "rperf_6m"    : rperf.get("rperf_6m"),
                "rperf_1y"    : rperf.get("rperf_1y"),
            }

        secteurs_out.append({
            "nom"    : secteur,
            "regions": regions_out,
        })

    return {
        "meta": META,
        "data": {
            "secteurs"      : secteurs_out,
            "regions_ordre" : REGIONS_ORDRE,
            "price_dates"   : _fetch_price_dates(con, all_tickers),
        },
    }

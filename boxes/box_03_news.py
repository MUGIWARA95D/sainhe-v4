"""
box_03_news.py — Fil d'actualités financières (RSS).
"""

import re
import sqlite3
from datetime import datetime, timedelta, timezone

# ════════════════════════════════════════════════════════════
# ── 1. META
# ════════════════════════════════════════════════════════════
META = {
    "id"         : "box_03_news",
    "titre"      : "Market News",
    "description": "Latest financial news from global sources.",
    "icone"      : "📰",
    "largeur"    : "full",
}

# Nombre d'articles à afficher par région
ARTICLES_PAR_REGION = 5
REGIONS_ORDRE       = ["GLOBAL", "USA", "EU", "ASIE"]


# ════════════════════════════════════════════════════════════
# ── 2. QUERY
# ════════════════════════════════════════════════════════════

def _fetch_news(con: sqlite3.Connection) -> list[dict]:
    """Every headline kept in the database, newest first, with the regions it is about (news_region.py)."""
    from config import RSS_SOURCES
    from news_filter import is_programme_blurb          # rows stored before the filter existed are dropped here too
    from news_region import read
    out = []
    for source_id, titre, lien, resume, ts_pub in con.execute(
            "SELECT source_id, titre, lien, resume, ts_pub FROM news ORDER BY ts_pub DESC NULLS LAST"):
        if is_programme_blurb(titre, resume):
            continue
        source = RSS_SOURCES.get(source_id, {}).get("name", "")
        out.append({"source_id": source_id, "source": source, "titre": titre, "lien": lien, "resume": resume,
                    "ts_pub": ts_pub, **read(titre, resume, source)})
    return out


def _map(articles: list[dict], shown: set, now: datetime | None = None) -> dict:
    """What the map of the page shows: the headlines of the last 24 hours, with those of the tabs when a region has few, and the point of each place."""
    from news_region import PLACES
    since = ((now or datetime.now(timezone.utc)) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = []
    for a in articles:
        fresh = (a["ts_pub"] or "") >= since
        if fresh or (a["lien"] or a["titre"]) in shown:
            text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", a["resume"] or "")).strip()
            out.append({k: a[k] for k in ("source", "titre", "lien", "ts_pub", "regions", "places", "sorted_by")}
                       | {"resume": text if len(text) <= 240 else text[:239].rsplit(" ", 1)[0] + "…", "fresh": fresh})
    return {"headlines": out, "points": {name: point for _, name, point, _ in PLACES if point}}


def _fetch_record(con: sqlite3.Connection) -> list[dict]:
    """What each feed gave in the last fetch (empty until fetch_news has written it)."""
    try:
        rows = con.execute("SELECT source, given, reason FROM news_fetch").fetchall()
    except sqlite3.OperationalError:
        return []
    return [{"source": r[0], "given": r[1], "reason": r[2]} for r in rows]


# ════════════════════════════════════════════════════════════
# ── 3. FORMAT
# ════════════════════════════════════════════════════════════

def render(con: sqlite3.Connection, lang: str = "EN", currency: str = "USD") -> dict:
    """
    Retourne :
    {
      "meta": META,
      "data": {
        "par_region": {
          "GLOBAL": [ {source, titre, lien, resume, ts_pub, regions, sorted_by}, ... ],
          "USA":    [ ... ],
          "EU":     [ ... ],
          "ASIE":   [ ... ],
        },
        "map": {headlines: [ ... ], points: {place: [x, y]}},   # last 24 hours, for the page
        "total": int,
        "fetch": [ {source, given, reason}, ... ],   # last fetch, per feed
      }
    }
    """
    articles = _fetch_news(con)

    par_region = {r: [a for a in articles if r in a["regions"]][:ARTICLES_PAR_REGION] for r in REGIONS_ORDRE}
    shown = {a["lien"] or a["titre"] for rows in par_region.values() for a in rows}      # a headline about two regions is in both tabs

    return {
        "meta": META,
        "data": {
            "par_region": par_region,
            "map"       : _map(articles, shown),
            "total"     : len(shown),
            "fetch"     : _fetch_record(con),
        },
    }

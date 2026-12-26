"""
box_03_news.py — Fil d'actualités financières (RSS).
"""

import re
import sqlite3
from collections import Counter
from datetime import datetime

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

def _fetch_news(con: sqlite3.Connection, now: datetime | None = None) -> list[dict]:
    """Every headline of the day, newest first, with the regions it is about (news_region.py)."""
    from config import RSS_SOURCES
    from news_filter import is_programme_blurb, safe_link, today_from          # rows stored before the filter existed are dropped here too
    from news_region import read
    out = []
    for source_id, titre, lien, resume, ts_pub in con.execute(
            "SELECT source_id, titre, lien, resume, ts_pub FROM news WHERE ts_pub >= ? ORDER BY ts_pub DESC", (today_from(now),)):
        if is_programme_blurb(titre, resume):
            continue
        source = RSS_SOURCES.get(source_id, {}).get("name", "")
        out.append({"source_id": source_id, "source": source, "titre": titre, "lien": safe_link(lien), "resume": resume,
                    "ts_pub": ts_pub, **read(titre, resume, source)})
    return out


def _balanced(rows: list[dict]) -> list[dict]:
    """The rows (newest first) without the oldest ones of a paper that would give more than one headline in NEWS_ONE_IN.
    No word is judged: only the paper and the hour count. With one or two papers the rule cannot hold: one headline each."""
    from config import NEWS_ONE_IN
    given = Counter(a["source"] for a in rows)
    most = next((k for k in range(max(given.values(), default=1), 1, -1) if k * NEWS_ONE_IN <= sum(min(n, k) for n in given.values())), 1)
    seen, out = Counter(), []
    for a in rows:
        seen[a["source"]] += 1
        if seen[a["source"]] <= most:
            out.append(a)
    return out


def _tabs(articles: list[dict]) -> tuple[dict, dict]:
    """The headlines of each region; and, per paper, how many are shown out of how many read."""
    tabs, papers = {}, {}
    for region in REGIONS_ORDRE:
        rows = [a for a in articles if region in a["regions"]]
        tabs[region] = _spread(_balanced(rows))
        shown = Counter(a["source"] for a in tabs[region])
        papers[region] = {s: {"shown": shown[s], "read": n} for s, n in Counter(a["source"] for a in rows).most_common()}
    return tabs, papers


def _spread(rows: list[dict]) -> list[dict]:
    """Newest first, but a paper waits until two others have passed (NEWS_ONE_IN - 1): the share holds from the top of the list,
    where one busy paper would else fill the first screen. When only the same papers are left, the newest goes."""
    from config import NEWS_ONE_IN
    left, out = list(rows), []
    while left:
        near = [a["source"] for a in out[-(NEWS_ONE_IN - 1):]]
        out.append(left.pop(next((i for i, a in enumerate(left) if a["source"] not in near), 0)))
    return out


def _map(articles: list[dict], tabs: dict) -> dict:
    """What the page shows: every headline of the tabs, with its rank in each tab, and the point of each place on the map."""
    from news_region import PLACES
    out = []
    rank = {r: {id(a): i for i, a in enumerate(rows)} for r, rows in tabs.items()}
    for a in articles:
        where = {r: n[id(a)] for r, n in rank.items() if id(a) in n}
        if where:
            text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", a["resume"] or "")).strip()
            out.append({k: a[k] for k in ("source", "titre", "lien", "ts_pub", "regions", "places", "sorted_by")}
                       | {"tabs": where, "resume": text if len(text) <= 240 else text[:239].rsplit(" ", 1)[0] + "…"})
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

def render(con: sqlite3.Connection, lang: str = "EN", currency: str = "USD", now: datetime | None = None) -> dict:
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
        "map": {headlines: [ {..., tabs: {region: rank}}, ... ], points: {place: [x, y]}},   # for the page
        "papers": {region: {paper: {shown, read}}},   # the balance between papers (NEWS_ONE_IN)
        "total": int,
        "fetch": [ {source, given, reason}, ... ],   # last fetch, per feed
      }
    }
    """
    articles = _fetch_news(con, now)
    tabs, papers = _tabs(articles)

    par_region = {r: tabs[r][:ARTICLES_PAR_REGION] for r in REGIONS_ORDRE}
    shown = {a["lien"] or a["titre"] for rows in par_region.values() for a in rows}      # a headline about two regions is in both tabs

    return {
        "meta": META,
        "data": {
            "par_region": par_region,
            "map"       : _map(articles, tabs),
            "papers"    : papers,
            "total"     : len(shown),
            "fetch"     : _fetch_record(con),
        },
    }

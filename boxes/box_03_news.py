"""
box_03_news.py — Fil d'actualités financières (RSS).
"""

import re
import sqlite3
from collections import Counter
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


def _since(now: datetime, hours: int) -> str:
    return (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _tabs(articles: list[dict], now: datetime) -> tuple[dict, dict]:
    """The headlines of each region: the last 24 hours, the day before too when they are fewer than five, everything kept as a last resort;
    and, per paper, how many are shown out of how many read."""
    tabs, papers = {}, {}
    for region in REGIONS_ORDRE:
        mine = [a for a in articles if region in a["regions"]]
        for since in (_since(now, 24), _since(now, 48), ""):
            rows = [a for a in mine if (a["ts_pub"] or "") >= since]
            tabs[region] = _spread(_balanced(rows))
            if len(tabs[region]) >= ARTICLES_PAR_REGION:
                break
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


def _map(articles: list[dict], tabs: dict, now: datetime) -> dict:
    """What the page shows: every headline of the tabs, with its rank in each tab, and the point of each place on the map."""
    from news_region import PLACES
    since, out = _since(now, 24), []
    rank = {r: {id(a): i for i, a in enumerate(rows)} for r, rows in tabs.items()}
    for a in articles:
        fresh, where = (a["ts_pub"] or "") >= since, {r: n[id(a)] for r, n in rank.items() if id(a) in n}
        if where:
            text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", a["resume"] or "")).strip()
            out.append({k: a[k] for k in ("source", "titre", "lien", "ts_pub", "regions", "places", "sorted_by")}
                       | {"tabs": where, "resume": text if len(text) <= 240 else text[:239].rsplit(" ", 1)[0] + "…", "fresh": fresh})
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
        "map": {headlines: [ {..., tabs: {region: rank}, fresh}, ... ], points: {place: [x, y]}},   # for the page
        "papers": {region: {paper: {shown, read}}},   # the balance between papers (NEWS_ONE_IN)
        "total": int,
        "fetch": [ {source, given, reason}, ... ],   # last fetch, per feed
      }
    }
    """
    now = now or datetime.now(timezone.utc)
    articles = _fetch_news(con)
    tabs, papers = _tabs(articles, now)

    par_region = {r: tabs[r][:ARTICLES_PAR_REGION] for r in REGIONS_ORDRE}
    shown = {a["lien"] or a["titre"] for rows in par_region.values() for a in rows}      # a headline about two regions is in both tabs

    return {
        "meta": META,
        "data": {
            "par_region": par_region,
            "map"       : _map(articles, tabs, now),
            "papers"    : papers,
            "total"     : len(shown),
            "fetch"     : _fetch_record(con),
        },
    }

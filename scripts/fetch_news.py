"""
fetch_news.py — Scrape les flux RSS et stocke dans news (dédupliqué par hash MD5).
Toutes les sources actives (RSS_SOURCES) sont fetched à chaque run.
Seuls les titres du jour entrent dans la base ; ceux de la veille en sont effacés à chaque lecture.

Lancement :
    python scripts/fetch_news.py
"""

import hashlib
import re
import sqlite3
import subprocess
import sys
import time
import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import feedparser
import requests

import calendar_feed
import db
from news_filter import is_programme_blurb, safe_link, today_from
from config import (
    RSS_SOURCES,
)

# ============================================================
#  CONFIG
# ============================================================

TIMEOUT      = 15    # secondes par requête RSS
SLEEP_SOURCE = 1.5   # secondes entre sources
MAX_ARTICLES = 30    # articles max par source (limite mémoire)
MAX_RETRIES  = 2

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; SAINHEbot/1.0; +https://sainhe.com)"
    ),
    "Accept": "application/rss+xml, application/xml, text/xml, */*",
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [fetch_news] %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


# ============================================================
#  ROTATION — sources actives à l'heure courante
# ============================================================

def active_sources(hour: int | None = None) -> list[int]:
    """
    Retourne tous les IDs sources — toutes les régions à chaque run.
    La rotation horaire est désactivée : on a besoin de USA/EU/ASIE à tout moment
    pour que les tabs de la dashboard news soient toujours peuplés.
    """
    return sorted(RSS_SOURCES.keys())


# ============================================================
#  PARSING RSS
# ============================================================

def _parse_date(entry) -> str | None:
    """The date of an entry, in universal time. The Korea Herald writes its offset with a colon (+09:00), which Python's mail reader drops without a
    word: 09:32 in Seoul was published as 09:32 universal time (29 Dec 2026). DW writes ISO dates. A time without any offset is not guessed."""
    for field in ("published", "updated", "created"):
        raw = entry.get(field)
        if raw:
            try:
                raw = re.sub(r"([+-]\d\d):(\d\d)$", r"\1\2", raw.strip())
                dt = datetime.fromisoformat(raw) if re.match(r"\d{4}-", raw) else parsedate_to_datetime(raw)
                if dt.tzinfo is None:
                    if not raw.endswith("-0000"):        # universal time, said without a place (RFC 5322): the only case that is known
                        continue
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except Exception:
                pass
    return None


def _md5(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def _public_reason(e: Exception) -> str:
    """Published in news.json: the HTTP status or the kind of failure, never the raw message (it can hold a local path or a proxy)."""
    r = getattr(e, "response", None)
    return f"HTTP {r.status_code}" if r is not None else "no answer in time" if isinstance(e, requests.exceptions.Timeout) else "no connection"


def fetch_feed(source_id: int) -> tuple[list[dict], str | None]:
    """
    Fetch + parse un flux RSS. Retourne (articles normalisés, raison si le flux n'a rien donné).
    """
    src  = RSS_SOURCES[source_id]
    url  = src["url"]
    region = src["region"]
    lang   = src["lang"]
    error  = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
            resp.raise_for_status()
            feed = feedparser.parse(resp.content)
        except requests.exceptions.RequestException as e:
            log.warning("Source %d — réseau : %s (tentative %d)", source_id, e, attempt)
            error = _public_reason(e)
            if attempt < MAX_RETRIES:
                time.sleep(SLEEP_SOURCE)
            continue
        except Exception as e:
            log.warning("Source %d — parse : %s (tentative %d)", source_id, e, attempt)
            error = "the answer could not be read"
            if attempt < MAX_RETRIES:
                time.sleep(SLEEP_SOURCE)
            continue

        articles, blurbs = [], 0
        for entry in feed.entries[:MAX_ARTICLES]:
            titre = (entry.get("title") or "").strip()
            if not titre:
                continue

            lien   = safe_link(entry.get("link"))
            resume = (entry.get("summary") or entry.get("description") or "").strip()
            # Tronque le résumé à 500 chars pour éviter de stocker du HTML long
            if len(resume) > 500:
                resume = resume[:497] + "…"
            if is_programme_blurb(titre, resume):
                blurbs += 1
                continue

            articles.append({
                "hash"      : _md5(titre),
                "source_id" : source_id,
                "region"    : region,
                "lang"      : lang,
                "titre"     : titre,
                "lien"      : lien,
                "resume"    : resume,
                "ts_pub"    : _parse_date(entry),
                "ts_fetch"  : datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            })

        log.info("Source %d (%s) — %d articles parsés", source_id, region, len(articles))
        return articles, None if articles else _why_empty(feed, blurbs)

    log.error("Source %d — abandon après %d tentatives.", source_id, MAX_RETRIES)
    return [], error


def _why_empty(feed, blurbs: int) -> str:
    """Why an answer that came through gave no headline."""
    if blurbs:
        return f"{blurbs} headlines, all rejected by news_filter"
    if feed.entries:
        return f"{len(feed.entries)} entries, none with a title"
    return "the feed holds no entry" if feed.get("version") else "the answer is not a feed (address moved?)"


# ============================================================
#  INSERT + PURGE
# ============================================================

def insert_articles(con: sqlite3.Connection, articles: list[dict], now: datetime | None = None) -> int:
    """INSERT OR IGNORE — dédupliqué par hash MD5. Retourne le nb inséré. A feed still carries the days before: only today's enter.
    A headline dated later than now waits for the next reading: it would sit on top of « Just published » before its time."""
    since, until = today_from(now), (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    articles = [a for a in articles if since <= (a["ts_pub"] or "") <= until]
    if not articles:
        return 0

    cur = con.cursor()
    cur.executemany(
        """
        INSERT OR IGNORE INTO news
            (hash, source_id, region, lang, titre, lien, resume, ts_pub, ts_fetch)
        VALUES
            (:hash, :source_id, :region, :lang, :titre, :lien, :resume, :ts_pub, :ts_fetch)
        """,
        articles,
    )
    con.commit()
    return cur.rowcount


def purge_old_news(con: sqlite3.Connection, now: datetime | None = None):
    """Erases every headline published before today, and its trace in the file: a plain DELETE leaves the text in the free pages."""
    deleted = con.execute("DELETE FROM news WHERE ts_pub IS NULL OR ts_pub < ?", (today_from(now),)).rowcount
    con.commit()
    if deleted:
        con.execute("VACUUM")
        log.info("%d headlines of the days before erased", deleted)


def record_fetch(con: sqlite3.Connection, rows: list[tuple]):
    """What each feed gave in this fetch, published in news.json: the five headlines shown per region cannot tell."""
    con.execute("CREATE TABLE IF NOT EXISTS news_fetch (source TEXT PRIMARY KEY, given INTEGER, reason TEXT)")
    con.execute("DELETE FROM news_fetch")
    con.executemany("INSERT INTO news_fetch VALUES (?, ?, ?)", rows)
    con.commit()


def refresh_dates(con: sqlite3.Connection, run=subprocess.run) -> bool:
    """What comes next, read again with the news: official economic dates and next results, kept in the database (24 Dec 2026).
    A failure leaves the last dates in place and never stops the news."""
    root = Path(__file__).resolve().parent.parent
    try:
        run([sys.executable, str(root / "sainhe_backend/official.py"), "--dates"], check=True, timeout=180, cwd=root / "sainhe_backend")
    except (subprocess.SubprocessError, OSError) as e:
        log.warning("Next dates not read again: %s", type(e).__name__)
        return False
    return all([calendar_feed.keep(con, n, calendar_feed.read(n)) for n in ("calendar.json", "stock/results.json")])


# ============================================================
#  MAIN
# ============================================================

def main():
    hour      = datetime.now(timezone.utc).hour
    src_ids   = active_sources(hour)
    log.info("Heure UTC=%dh — sources actives : %s", hour, src_ids)

    con           = db.connect()
    total_fetched = 0
    total_new     = 0
    given         = []

    for i, src_id in enumerate(src_ids):
        if i > 0:
            time.sleep(SLEEP_SOURCE)

        articles, reason = fetch_feed(src_id)
        name = RSS_SOURCES[src_id]["name"]
        given.append((name, len(articles), reason))
        if reason:
            log.warning("%s gave nothing: %s", name, reason)
        total_fetched += len(articles)

        n = insert_articles(con, articles)
        total_new += n
        log.info("Source %d — %d nouveaux sur %d", src_id, n, len(articles))

    purge_old_news(con)
    record_fetch(con, given)
    refresh_dates(con)
    con.close()

    log.info(
        "Terminé — %d articles fetchés, %d nouveaux insérés.",
        total_fetched, total_new,
    )


if __name__ == "__main__":
    main()

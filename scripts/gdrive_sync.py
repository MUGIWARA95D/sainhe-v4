"""
gdrive_sync.py — Download / upload sainhe.db depuis Google Drive.

Usage:
    python scripts/gdrive_sync.py download
    python scripts/gdrive_sync.py upload      # refuse une base corrompue, ou plus pauvre que celle de Drive
    python scripts/gdrive_sync.py snapshot    # garde pour toujours une version par semaine

Sauvegarde (9 déc. 2026) : `upload` remplace le contenu du même fichier Drive, dont Drive garde les
versions ~30 jours (100 au plus). Une base abîmée par un build aurait fini par écraser toutes les bonnes
copies : `upload` vérifie l'intégrité avant d'envoyer, et `snapshot` marque « à conserver » (keepForever)
la version courante si aucune ne l'a été depuis SNAPSHOT_EVERY_DAYS jours → un instantané daté par
semaine, jamais purgé (Drive accepte 200 versions conservées par fichier, ~4 ans ; 16 Mo chacune).

Variables d'environnement requises:
    GDRIVE_SA_KEY   : contenu JSON du compte de service Google
    GDRIVE_FILE_ID  : ID du fichier sainhe.db sur Drive
    DB_PATH         : chemin local de la DB (défaut: db/sainhe.db)
"""

import io
import json
import logging
import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [gdrive] %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

SCOPES   = ["https://www.googleapis.com/auth/drive"]
DB_PATH  = Path(os.environ.get("DB_PATH", "db/sainhe.db"))
SNAPSHOT_EVERY_DAYS = 7
PURGED = {"news", "fx_rates", "missing_asks"}
KEEP_MIN = 0.95          # share of the price lines an upload must still hold (a repair of dates removes far less)
KEEP_HALF, FROM = 0.5, 20   # and of each history taken alone, once it has FROM lines: one company, one table


def _service():
    file_id = os.environ.get("GDRIVE_FILE_ID", "").strip().lstrip("﻿")
    if not file_id:
        raise RuntimeError("GDRIVE_FILE_ID env var is not set")
    sa_raw = os.environ.get("GDRIVE_SA_KEY", "")
    if not sa_raw:
        raise RuntimeError("GDRIVE_SA_KEY env var is not set")
    sa_info = json.loads(sa_raw.lstrip("﻿"))
    creds   = service_account.Credentials.from_service_account_info(sa_info, scopes=SCOPES)
    svc     = build("drive", "v3", credentials=creds)
    return svc, file_id


def _fetch(svc, file_id: str, to: Path):
    with open(to, "wb") as fh:
        dl = MediaIoBaseDownload(fh, svc.files().get_media(fileId=file_id))
        done = False
        while not done:
            _, done = dl.next_chunk()


def download():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    svc, file_id = _service()
    _fetch(svc, file_id, DB_PATH)
    size_mb = DB_PATH.stat().st_size / 1_048_576
    log.info("DB téléchargée → %s (%.2f MB)", DB_PATH, size_mb)


def integrity_problem(path: Path) -> str | None:
    """None si la base est saine, sinon la raison (fichier absent, illisible, intégrité SQLite)."""
    if not path.exists() or path.stat().st_size == 0:
        return f"{path} absent ou vide"
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            res = [r[0] for r in con.execute("PRAGMA integrity_check").fetchall()]
        finally:
            con.close()
    except sqlite3.DatabaseError as e:
        return f"base illisible : {e}"
    return None if res == ["ok"] else "integrity_check : " + "; ".join(res[:5])


def revision_to_pin(revisions: list[dict], now: datetime, every_days: int = SNAPSHOT_EVERY_DAYS) -> str | None:
    """Id de la version à conserver, ou None si une version conservée a moins de `every_days` jours.
    revisions : [{id, modifiedTime (RFC 3339), keepForever}] tels que les rend l'API Drive v3."""
    if not revisions:
        return None
    ts = lambda r: datetime.fromisoformat(r["modifiedTime"].replace("Z", "+00:00"))
    pinned = [ts(r) for r in revisions if r.get("keepForever")]
    if pinned and now - max(pinned) < timedelta(days=every_days):
        return None
    latest = max(revisions, key=ts)
    return None if latest.get("keepForever") else latest["id"]


def snapshot():
    svc, file_id = _service()
    revs, token = [], None
    while True:
        page = svc.revisions().list(fileId=file_id, pageSize=200, pageToken=token,
                                    fields="nextPageToken, revisions(id, modifiedTime, keepForever)").execute()
        revs += page.get("revisions", [])
        token = page.get("nextPageToken")
        if not token:
            break
    rid = revision_to_pin(revs, datetime.now(timezone.utc))
    if rid is None:
        log.info("Instantané : une version conservée a moins de %d jours, rien à faire (%d versions)",
                 SNAPSHOT_EVERY_DAYS, len(revs))
        return
    svc.revisions().update(fileId=file_id, revisionId=rid, body={"keepForever": True}).execute()
    log.info("Instantané : version %s conservée pour toujours (%d versions, %d conservées)",
             rid, len(revs), 1 + sum(1 for r in revs if r.get("keepForever")))


def row_counts(path: Path) -> dict[str, int]:
    """Lines of each table of a base."""
    with closing(sqlite3.connect(path)) as con:
        names = [n for (n,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {n: con.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0] for n in names}


def last_price(path: Path) -> str:
    with closing(sqlite3.connect(path)) as con:
        return con.execute("SELECT MAX(date) FROM prices").fetchone()[0] or ""


def price_lines(path: Path) -> dict[str, int]:
    """Lines of each company in the prices."""
    with closing(sqlite3.connect(path)) as con:
        return dict(con.execute("SELECT ticker, COUNT(*) FROM prices GROUP BY ticker"))


def loss_problem(new: Path, old: Path) -> str | None:
    """None when `new` may replace `old`. Refused: a table gone or emptied, more than 1 - KEEP_MIN of the price lines lost,
    one company or one table that loses more than half of its history, or a last session older than the one it replaces (23 Dec 2026: a sound but empty base would have passed the integrity check)."""
    if integrity_problem(old):              # the copy on Drive is itself damaged: a sound one may repair it
        return None
    a, b = row_counts(new), row_counts(old)
    for table, n in b.items():
        if table in PURGED and table in a:  # emptied by age when its source is silent: that must not stop the prices
            continue
        if n and not a.get(table):
            return f"table {table}: {n} lines on Drive, none in the new base"
    if a.get("prices", 0) < b.get("prices", 0) * KEEP_MIN:
        return f"table prices: {a.get('prices', 0)} lines against {b['prices']} on Drive"
    for table, n in b.items():
        if table not in PURGED and n >= FROM and a[table] < n * KEEP_HALF:
            return f"table {table}: {a[table]} lines against {n} on Drive"
    if b.get("prices"):
        now, before = price_lines(new), price_lines(old)
        for ticker, n in before.items():
            if n >= FROM and now.get(ticker, 0) < n * KEEP_HALF:
                return f"prices of {ticker}: {now.get(ticker, 0)} lines against {n} on Drive"
    if b.get("prices") and last_price(new) < last_price(old):
        return f"last session {last_price(new)}, older than {last_price(old)} on Drive"
    return None


def upload():
    problem = integrity_problem(DB_PATH)
    if problem:
        # jamais : une base abîmée qui écrase la bonne copie sur Drive
        raise SystemExit(f"Upload refusé — {problem}")
    svc, file_id = _service()
    with tempfile.TemporaryDirectory() as d:
        old = Path(d) / "on-drive.db"
        _fetch(svc, file_id, old)
        problem = loss_problem(DB_PATH, old)
    if problem:
        raise SystemExit(f"Upload refusé — {problem}")
    media = MediaFileUpload(str(DB_PATH), mimetype="application/x-sqlite3", resumable=True)
    svc.files().update(fileId=file_id, media_body=media).execute()
    size_mb = DB_PATH.stat().st_size / 1_048_576
    log.info("DB uploadée → Drive (%.2f MB)", size_mb)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "download":
        download()
    elif cmd == "upload":
        upload()
    elif cmd == "snapshot":
        snapshot()
    else:
        print("Usage: gdrive_sync.py download|upload|snapshot")
        sys.exit(1)

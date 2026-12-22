"""
restore_db.py — take a kept copy of the base back from Google Drive, into a NEW local file.

    python scripts/restore_db.py list
    python scripts/restore_db.py restore NEW_FILE [--id VERSION]     # no --id: the newest kept version that is good

Read only on Drive: nothing is uploaded or changed there, and no local file is ever overwritten. The downloaded copy is
checked (SQLite integrity, price rows present) before it takes the name asked for, then its rows are counted table by
table. To publish from it afterwards is a separate, deliberate step (gdrive_sync.py upload).
Only versions marked « keep forever » are offered (gdrive_sync.py snapshot, one a week): Drive gives back the content of
those only. Same environment variables as gdrive_sync.py. Tried on a fake Drive by tests/test_restore.py.
"""

import argparse
import sqlite3
import sys
import tempfile
from pathlib import Path

from googleapiclient.http import MediaIoBaseDownload

import gdrive_sync


def kept_versions(svc, file_id) -> list[dict]:
    """The kept versions, newest first."""
    revs, token = [], None
    while True:
        page = svc.revisions().list(fileId=file_id, pageSize=200, pageToken=token,
                                    fields="nextPageToken, revisions(id, modifiedTime, keepForever, size)").execute()
        revs += page.get("revisions", [])
        token = page.get("nextPageToken")
        if not token:
            break
    return sorted((r for r in revs if r.get("keepForever")), key=lambda r: r["modifiedTime"], reverse=True)


def fetch(svc, file_id, revision_id, path: Path):
    with open(path, "wb") as fh:
        dl = MediaIoBaseDownload(fh, svc.revisions().get_media(fileId=file_id, revisionId=revision_id))
        done = False
        while not done:
            _, done = dl.next_chunk()


def row_counts(path: Path) -> dict[str, int]:
    con = sqlite3.connect(path)
    try:
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in names}
    finally:
        con.close()


def problem_of(path: Path) -> str | None:
    """None when the copy can be used, otherwise why not."""
    problem = gdrive_sync.integrity_problem(path)
    if problem:
        return problem
    return None if row_counts(path).get("prices") else "no price rows"


def restore(dest: Path, revision_id: str | None = None):
    if dest.exists():
        raise SystemExit(f"{dest} already exists: give a new file name, nothing is overwritten")
    svc, file_id = gdrive_sync._service()
    versions = kept_versions(svc, file_id)
    if revision_id:
        versions = [r for r in versions if r["id"] == revision_id]
    if not versions:
        raise SystemExit("No such kept version (see: restore_db.py list)")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        for r in versions:
            copy = Path(tmp) / f"copy{versions.index(r)}.db"
            fetch(svc, file_id, r["id"], copy)
            problem = problem_of(copy)
            if problem:
                print(f"version {r['id']} of {r['modifiedTime']} refused: {problem}")
                continue
            counts = row_counts(copy)
            copy.rename(dest)
            print(f"restored version {r['id']} of {r['modifiedTime']} into {dest}")
            for table, rows in counts.items():
                print(f"  {table:<20}{rows}")
            return
    raise SystemExit("No good kept version: nothing was written")


def main(argv=None):
    p = argparse.ArgumentParser(description="Restore a kept copy of the base into a new local file (never uploads).")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    r = sub.add_parser("restore")
    r.add_argument("dest", type=Path)
    r.add_argument("--id", help="version to take (default: the newest good one)")
    a = p.parse_args(argv)
    if a.cmd == "restore":
        return restore(a.dest, a.id)
    for v in kept_versions(*gdrive_sync._service()):
        print(f"{v['id']}  {v['modifiedTime']}  {v.get('size', '')}")


if __name__ == "__main__":
    main()

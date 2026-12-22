"""Back up or restore the station database.

The schema migration is forward-only, so the recovery path is a restore from a
snapshot taken immediately before it. Both directions use SQLite's backup API, which
produces a consistent copy even while the API server holds the database open.

    python scripts/backup_db.py backup                # snapshot -> data/backups/
    python scripts/backup_db.py list                  # show snapshots
    python scripts/backup_db.py restore <file>        # roll back to a snapshot
"""
from __future__ import annotations

import argparse
import datetime
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "backend" / "data" / "station.db"
BACKUPS = ROOT / "backend" / "data" / "backups"
TABLES = ("product_profiles", "models", "inspections", "defects")


def _counts(path: Path) -> dict[str, int]:
    out: dict[str, int] = {}
    con = sqlite3.connect(str(path))
    try:
        for t in TABLES:
            try:
                out[t] = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            except sqlite3.Error:
                out[t] = -1
    finally:
        con.close()
    return out


def backup(label: str = "manual") -> Path:
    BACKUPS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = BACKUPS / f"station-{label}-{stamp}.db"
    src_con = sqlite3.connect(str(DB))
    dst_con = sqlite3.connect(str(dst))
    try:
        with dst_con:
            src_con.backup(dst_con)
    finally:
        dst_con.close()
        src_con.close()
    print(f"backup -> {dst}  ({dst.stat().st_size / 1024:.0f} KB)")
    for t, n in _counts(dst).items():
        print(f"   {t:18s} {n}")
    return dst


def restore(path: Path) -> int:
    if not path.exists():
        print(f"no such backup: {path}", file=sys.stderr)
        return 1
    print("Restoring will replace the current database. Contents of the snapshot:")
    for t, n in _counts(path).items():
        print(f"   {t:18s} {n}")

    # Never destroy the current state on the way back: snapshot it first.
    if DB.exists():
        safety = backup("pre-restore")
        print(f"current database preserved at {safety}")
    for suffix in ("-wal", "-shm"):
        side = DB.with_name(DB.name + suffix)
        if side.exists():
            side.unlink()
    shutil.copy2(path, DB)
    print(f"restored {path.name} -> {DB}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["backup", "restore", "list"])
    ap.add_argument("file", nargs="?", type=Path)
    ap.add_argument("--label", default="manual")
    args = ap.parse_args()

    if args.action == "backup":
        backup(args.label)
        return 0
    if args.action == "list":
        BACKUPS.mkdir(parents=True, exist_ok=True)
        files = sorted(BACKUPS.glob("*.db"))
        if not files:
            print("no backups yet")
        for f in files:
            print(f"  {f.name:48s} {f.stat().st_size / 1024:7.0f} KB")
        return 0
    if not args.file:
        print("restore needs a backup file (see: backup_db.py list)", file=sys.stderr)
        return 2
    target = args.file if args.file.exists() else BACKUPS / args.file.name
    return restore(target)


if __name__ == "__main__":
    raise SystemExit(main())

"""The documented recovery procedure must actually work.

The schema migration is forward-only, so "reversible" means: a snapshot taken before
it can be restored afterwards, and restoring never destroys the current state either.
"""
from __future__ import annotations

import importlib.util
import sqlite3
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "backup_db.py"


@pytest.fixture
def backup_mod(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("backup_db", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["backup_db"] = mod
    spec.loader.exec_module(mod)

    db = tmp_path / "station.db"
    con = sqlite3.connect(str(db))
    con.executescript(
        "CREATE TABLE inspections (id INTEGER PRIMARY KEY, verdict TEXT);"
        "CREATE TABLE models (id INTEGER PRIMARY KEY);"
        "CREATE TABLE defects (id INTEGER PRIMARY KEY);"
        "CREATE TABLE product_profiles (id INTEGER PRIMARY KEY);"
        "INSERT INTO inspections (verdict) VALUES ('PASS'), ('FAIL'), ('REVIEW');"
    )
    con.commit()
    con.close()

    monkeypatch.setattr(mod, "DB", db)
    monkeypatch.setattr(mod, "BACKUPS", tmp_path / "backups")
    return mod


def _rows(db: Path) -> int:
    con = sqlite3.connect(str(db))
    try:
        return con.execute("SELECT COUNT(*) FROM inspections").fetchone()[0]
    finally:
        con.close()


def test_backup_captures_current_contents(backup_mod):
    snap = backup_mod.backup("test")
    assert snap.exists()
    assert _rows(snap) == 3


def test_restore_rolls_back_to_the_snapshot(backup_mod):
    snap = backup_mod.backup("before")

    con = sqlite3.connect(str(backup_mod.DB))
    con.execute("INSERT INTO inspections (verdict) VALUES ('FAIL')")
    con.commit()
    con.close()
    assert _rows(backup_mod.DB) == 4

    assert backup_mod.restore(snap) == 0
    assert _rows(backup_mod.DB) == 3, "restore did not roll the database back"


def test_restore_preserves_the_state_it_replaces(backup_mod):
    """Rolling back must itself be recoverable: never a one-way door."""
    snap = backup_mod.backup("before")
    con = sqlite3.connect(str(backup_mod.DB))
    con.execute("INSERT INTO inspections (verdict) VALUES ('FAIL')")
    con.commit()
    con.close()

    backup_mod.restore(snap)

    safety = sorted(backup_mod.BACKUPS.glob("station-pre-restore-*.db"))
    assert safety, "the replaced database was not preserved"
    assert _rows(safety[-1]) == 4, "the safety copy must hold the pre-restore state"


def test_restoring_a_missing_file_is_refused(backup_mod):
    assert backup_mod.restore(backup_mod.BACKUPS / "nope.db") == 1


def test_counts_report_every_tracked_table(backup_mod):
    counts = backup_mod._counts(backup_mod.DB)
    assert set(counts) == {"product_profiles", "models", "inspections", "defects"}
    assert counts["inspections"] == 3

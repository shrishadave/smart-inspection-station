"""Tiny forward-only migrations, run at startup.

SQLite cannot widen a CHECK constraint in place, so the `inspections` table has to be
rebuilt to accept the REVIEW / OUT_OF_SCOPE verdicts. Existing rows are copied across,
because inspection history is the point of the product. New scalar columns are added
with plain ALTER TABLE, which SQLite does support.
"""
from __future__ import annotations

import logging

from sqlalchemy import inspect as sa_inspect, text
from sqlalchemy.engine import Engine

log = logging.getLogger("sis.migrate")

# The profile every pre-existing model and inspection belongs to. Everything in the
# database before multi-product support was MVTec AD bottle.
LEGACY_PROFILE = {
    "slug": "mvtec-bottle",
    "name": "MVTec AD - Bottle",
    "description": (
        "Top-down views of a brown glass bottle opening, square frame, controlled "
        "studio lighting. The original built-in product profile."
    ),
    "source_kind": "mvtec",
    "category": "bottle",
    "backbone": "resnet18",
    "layers": "layer2+layer3",
    "image_size": 256,
    "coreset_ratio": 0.01,
    "min_defect_area": 120,
}

# column name -> SQL type + default, for simple additive migrations
_ADD_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "models": [
        ("profile_id", "INTEGER REFERENCES product_profiles(id)"),
        ("review_low", "FLOAT NOT NULL DEFAULT 0.0"),
        ("review_high", "FLOAT NOT NULL DEFAULT 0.0"),
        ("ood_score_threshold", "FLOAT NOT NULL DEFAULT 1e18"),
        ("ood_area_threshold", "FLOAT NOT NULL DEFAULT 1.01"),
        ("orientation_json", "TEXT NOT NULL DEFAULT '{}'"),
    ],
    "inspections": [
        ("profile_id", "INTEGER REFERENCES product_profiles(id)"),
        ("flags_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("source_w", "INTEGER NOT NULL DEFAULT 0"),
        ("source_h", "INTEGER NOT NULL DEFAULT 0"),
        ("cropped", "BOOLEAN NOT NULL DEFAULT 0"),
    ],
}


def _existing_columns(conn, table: str) -> set[str]:
    rows = conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
    return {r[1] for r in rows}


def _verdict_constraint_is_narrow(conn) -> bool:
    """True when the stored CHECK does not yet permit the new verdicts."""
    row = conn.execute(text(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='inspections'"
    )).fetchone()
    if not row or not row[0]:
        return False
    return "REVIEW" not in row[0]


def _rebuild_inspections(conn) -> None:
    """Recreate `inspections` with the widened CHECK, preserving every row."""
    cols = _existing_columns(conn, "inspections")
    if not cols:
        return
    log.warning("Rebuilding 'inspections' to allow REVIEW / OUT_OF_SCOPE verdicts")

    conn.execute(text("PRAGMA foreign_keys=OFF"))
    # Modern SQLite rewrites references to a renamed table in OTHER tables, which
    # would silently repoint defects.inspection_id at `inspections_legacy` and leave
    # every defect insert failing once we drop it. legacy_alter_table keeps the
    # rename local to this table.
    conn.exec_driver_sql("PRAGMA legacy_alter_table=ON")
    conn.execute(text("ALTER TABLE inspections RENAME TO inspections_legacy"))
    conn.exec_driver_sql("PRAGMA legacy_alter_table=OFF")

    # Recreate from the current ORM metadata.
    from app.db.models import Base
    _drop_indexes_of(conn, "inspections_legacy")
    Base.metadata.tables["inspections"].create(bind=conn)

    new_cols = _existing_columns(conn, "inspections")
    shared = [c for c in cols if c in new_cols]
    col_list = ", ".join(f'"{c}"' for c in shared)
    conn.execute(text(
        f"INSERT INTO inspections ({col_list}) SELECT {col_list} FROM inspections_legacy"
    ))
    moved = conn.execute(text("SELECT COUNT(*) FROM inspections")).scalar()
    conn.execute(text("DROP TABLE inspections_legacy"))
    conn.execute(text("PRAGMA foreign_keys=ON"))
    log.warning("Rebuilt 'inspections'; %s rows preserved", moved)


def _table_exists(conn, name: str) -> bool:
    """Check through the SAME connection: a fresh inspector opens its own
    connection and cannot see uncommitted DDL from this transaction."""
    row = conn.execute(
        text("SELECT 1 FROM sqlite_master WHERE type='table' AND name=:n"),
        {"n": name},
    ).fetchone()
    return row is not None


def _recover_orphaned_legacy(conn) -> None:
    legacy = conn.execute(text("SELECT COUNT(*) FROM inspections_legacy")).scalar() or 0
    current = conn.execute(text("SELECT COUNT(*) FROM inspections")).scalar() or 0
    if legacy and not current:
        cols = _existing_columns(conn, "inspections_legacy") & _existing_columns(
            conn, "inspections")
        col_list = ", ".join(f'"{c}"' for c in sorted(cols))
        conn.execute(text(
            f"INSERT INTO inspections ({col_list}) "
            f"SELECT {col_list} FROM inspections_legacy"
        ))
        log.warning("Recovered %s inspections from an interrupted migration", legacy)
    elif legacy:
        log.warning(
            "Both 'inspections' (%s rows) and 'inspections_legacy' (%s rows) hold data; "
            "keeping the legacy table for manual review", current, legacy,
        )
        return
    conn.execute(text("DROP TABLE inspections_legacy"))


def _drop_indexes_of(conn, table: str) -> None:
    """Drop indexes still attached to a renamed table.

    ALTER TABLE ... RENAME carries the old indexes along, so recreating the table
    fails with "index ... already exists".
    """
    rows = conn.execute(text(
        "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name=:t "
        "AND name NOT LIKE 'sqlite_autoindex%'"
    ), {"t": table}).fetchall()
    for (name,) in rows:
        conn.execute(text(f'DROP INDEX IF EXISTS "{name}"'))


def _repair_defects_fk(conn) -> None:
    """Rebuild `defects` if an earlier rename repointed its FK at the legacy table."""
    row = conn.execute(text(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='defects'"
    )).fetchone()
    if not row or not row[0] or "inspections_legacy" not in row[0]:
        return

    log.warning("Repairing defects.inspection_id foreign key")
    from app.db.models import Base

    conn.exec_driver_sql("PRAGMA legacy_alter_table=ON")
    conn.execute(text("ALTER TABLE defects RENAME TO defects_broken_fk"))
    conn.exec_driver_sql("PRAGMA legacy_alter_table=OFF")
    _drop_indexes_of(conn, "defects_broken_fk")
    Base.metadata.tables["defects"].create(bind=conn)

    cols = _existing_columns(conn, "defects_broken_fk") & _existing_columns(conn, "defects")
    col_list = ", ".join(f'"{c}"' for c in sorted(cols))
    conn.execute(text(
        f"INSERT INTO defects ({col_list}) SELECT {col_list} FROM defects_broken_fk"
    ))
    moved = conn.execute(text("SELECT COUNT(*) FROM defects")).scalar()
    conn.execute(text("DROP TABLE defects_broken_fk"))
    log.warning("Repaired 'defects'; %s rows preserved", moved)


def _ensure_legacy_profile(conn) -> int:
    """Create the built-in bottle profile and return its id (idempotent)."""
    row = conn.execute(
        text("SELECT id FROM product_profiles WHERE slug = :s"),
        {"s": LEGACY_PROFILE["slug"]},
    ).fetchone()
    if row:
        return int(row[0])

    log.warning("Creating built-in profile '%s'", LEGACY_PROFILE["slug"])
    conn.execute(text(
        "INSERT INTO product_profiles "
        "(slug, name, description, source_kind, dataset_root, category, backbone, "
        " layers, image_size, coreset_ratio, min_defect_area, is_builtin, archived, "
        " created_at) "
        "VALUES (:slug, :name, :description, :source_kind, '', :category, :backbone, "
        " :layers, :image_size, :coreset_ratio, :min_defect_area, 1, 0, "
        " CURRENT_TIMESTAMP)"
    ), LEGACY_PROFILE)
    return int(conn.execute(
        text("SELECT id FROM product_profiles WHERE slug = :s"),
        {"s": LEGACY_PROFILE["slug"]},
    ).scalar())


def _backfill_profile_ids(conn, profile_id: int) -> None:
    """Attach every pre-existing model and inspection to the bottle profile.

    Nothing is deleted: history predating multi-product support simply gains the
    product it was always implicitly inspecting.
    """
    for table in ("models", "inspections"):
        if not _table_exists(conn, table):
            continue
        n = conn.execute(
            text(f"UPDATE {table} SET profile_id = :p WHERE profile_id IS NULL"),
            {"p": profile_id},
        ).rowcount
        if n:
            log.warning("Backfilled %s %s row(s) onto profile %s", n, table, profile_id)


def _ensure_active_model_index(conn) -> None:
    """At most one active model per profile, enforced by the database.

    Created here rather than left to create_all, because the table already exists on
    an upgraded database. If duplicates are somehow present the index creation would
    fail, so stand them down first - deactivating is safe, deleting would not be.
    """
    if not _table_exists(conn, "models"):
        return
    dupes = conn.execute(text(
        "SELECT profile_id FROM models WHERE is_active = 1 "
        "GROUP BY profile_id HAVING COUNT(*) > 1"
    )).fetchall()
    for (pid,) in dupes:
        keep = conn.execute(text(
            "SELECT id FROM models WHERE profile_id = :p AND is_active = 1 "
            "ORDER BY trained_at DESC, id DESC LIMIT 1"
        ), {"p": pid}).scalar()
        log.warning("Profile %s had several active models; keeping #%s", pid, keep)
        conn.execute(text(
            "UPDATE models SET is_active = 0 WHERE profile_id = :p AND id != :k"
        ), {"p": pid, "k": keep})

    conn.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_models_active_per_profile "
        "ON models(profile_id) WHERE is_active = 1"
    ))


def run_migrations(engine: Engine) -> None:
    insp = sa_inspect(engine)
    tables = set(insp.get_table_names())
    if not tables:
        return  # fresh database; create_all already made the current schema

    with engine.begin() as conn:
        # 1. additive columns
        for table, additions in _ADD_COLUMNS.items():
            if table not in tables:
                continue
            present = _existing_columns(conn, table)
            for name, ddl in additions:
                if name not in present:
                    log.warning("Adding column %s.%s", table, name)
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))

        # 2. widened verdict constraint
        if "inspections" in tables and _verdict_constraint_is_narrow(conn):
            _rebuild_inspections(conn)

        # 3. recover a half-finished rebuild. Two app processes starting at once can
        #    interleave the rename/create/copy, leaving the new table empty and the
        #    legacy one orphaned. Finish the job rather than stranding the history.
        if _table_exists(conn, "inspections_legacy"):
            _recover_orphaned_legacy(conn)

        # 4. repair a foreign key broken by an earlier rename
        if "defects" in tables:
            _repair_defects_fk(conn)

        # 5. multi-product profiles: create the built-in profile, attach existing
        #    history to it, and enforce one active model per product.
        if _table_exists(conn, "product_profiles"):
            profile_id = _ensure_legacy_profile(conn)
            _backfill_profile_ids(conn, profile_id)
            _ensure_active_model_index(conn)

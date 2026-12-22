"""The forward migration must preserve history, not quietly drop it."""
from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

OLD_SCHEMA = """
CREATE TABLE models (
    id INTEGER NOT NULL PRIMARY KEY,
    name VARCHAR(120) NOT NULL, backbone VARCHAR(60) NOT NULL,
    layers VARCHAR(120) NOT NULL, category VARCHAR(60) NOT NULL,
    image_size INTEGER NOT NULL, coreset_ratio FLOAT NOT NULL,
    trained_at DATETIME NOT NULL, train_image_count INTEGER NOT NULL,
    val_image_count INTEGER NOT NULL, test_image_count INTEGER NOT NULL,
    image_threshold FLOAT NOT NULL, pixel_threshold FLOAT NOT NULL,
    score_min FLOAT NOT NULL, score_max FLOAT NOT NULL,
    metrics_json TEXT NOT NULL, artifact_path TEXT NOT NULL,
    is_active BOOLEAN NOT NULL
);
CREATE TABLE inspections (
    id INTEGER NOT NULL PRIMARY KEY,
    created_at DATETIME NOT NULL, filename VARCHAR(255) NOT NULL,
    original_path TEXT NOT NULL, heatmap_path TEXT NOT NULL,
    overlay_path TEXT NOT NULL, mask_path TEXT NOT NULL,
    anomaly_score FLOAT NOT NULL, normalized_score FLOAT NOT NULL,
    image_threshold FLOAT NOT NULL, normalized_threshold FLOAT NOT NULL,
    pixel_threshold FLOAT NOT NULL, verdict VARCHAR(8) NOT NULL,
    latency_ms INTEGER NOT NULL, image_w INTEGER NOT NULL, image_h INTEGER NOT NULL,
    defect_count INTEGER NOT NULL, defect_area_px INTEGER NOT NULL,
    defect_area_ratio FLOAT NOT NULL, engine VARCHAR(20) NOT NULL,
    model_id INTEGER REFERENCES models (id),
    CONSTRAINT ck_verdict CHECK (verdict IN ('PASS','FAIL'))
);
CREATE TABLE defects (
    id INTEGER NOT NULL PRIMARY KEY,
    inspection_id INTEGER NOT NULL REFERENCES inspections (id) ON DELETE CASCADE,
    x INTEGER NOT NULL, y INTEGER NOT NULL, w INTEGER NOT NULL, h INTEGER NOT NULL,
    area_px INTEGER NOT NULL, confidence FLOAT NOT NULL
);
CREATE TABLE settings (key VARCHAR(80) NOT NULL PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX ix_models_active ON models (is_active);
CREATE INDEX ix_inspections_created ON inspections (created_at);
CREATE INDEX ix_inspections_verdict ON inspections (verdict);
CREATE INDEX ix_defects_inspection_id ON defects (inspection_id);
"""

ROW = """
INSERT INTO inspections (id, created_at, filename, original_path, heatmap_path,
    overlay_path, mask_path, anomaly_score, normalized_score, image_threshold,
    normalized_threshold, pixel_threshold, verdict, latency_ms, image_w, image_h,
    defect_count, defect_area_px, defect_area_ratio, engine)
VALUES (:i, '2026-12-18 12:00:00', :f, 'o.png', 'h.png', 'ov.png', 'm.png',
    12.5, 0.4, 10.3, 0.5, 11.0, :v, 120, 900, 900, 1, 100, 0.01, 'patchcore')
"""


@pytest.fixture
def legacy_db(tmp_path: Path):
    url = f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}"
    eng = create_engine(url, future=True)
    with eng.begin() as c:
        for stmt in OLD_SCHEMA.strip().split(";"):
            if stmt.strip():
                c.execute(text(stmt))
        for i in range(1, 6):
            c.execute(text(ROW), {"i": i, "f": f"p{i}.png",
                                  "v": "PASS" if i % 2 else "FAIL"})
        c.execute(text(
            "INSERT INTO defects (inspection_id, x, y, w, h, area_px, confidence) "
            "VALUES (1, 10, 10, 20, 20, 400, 0.9)"
        ))
    from app.db.models import Base
    Base.metadata.create_all(eng)
    return eng


def test_migration_preserves_every_inspection(legacy_db):
    from app.db.migrate import run_migrations

    with legacy_db.connect() as c:
        before = c.execute(text("SELECT COUNT(*) FROM inspections")).scalar()
    assert before == 5

    run_migrations(legacy_db)

    with legacy_db.connect() as c:
        after = c.execute(text("SELECT COUNT(*) FROM inspections")).scalar()
        names = {r[0] for r in c.execute(text(
            "SELECT name FROM sqlite_master WHERE type='table'"))}
    assert after == 5, "migration dropped inspection history"
    assert "inspections_legacy" not in names, "temporary table left behind"


def test_migration_allows_the_new_verdicts(legacy_db):
    from app.db.migrate import run_migrations

    run_migrations(legacy_db)
    with legacy_db.begin() as c:
        c.execute(text(ROW), {"i": 99, "f": "ood.png", "v": "OUT_OF_SCOPE"})
        c.execute(text(ROW), {"i": 98, "f": "rev.png", "v": "REVIEW"})
        got = {r[0] for r in c.execute(text("SELECT verdict FROM inspections"))}
    assert {"REVIEW", "OUT_OF_SCOPE"} <= got


def test_migration_adds_new_columns_with_usable_defaults(legacy_db):
    from app.db.migrate import run_migrations

    run_migrations(legacy_db)
    with legacy_db.connect() as c:
        cols = {r[1] for r in c.execute(text("PRAGMA table_info(inspections)"))}
        mcols = {r[1] for r in c.execute(text("PRAGMA table_info(models)"))}
        row = c.execute(text(
            "SELECT flags_json, source_w, cropped FROM inspections WHERE id=1")).one()
    assert {"flags_json", "source_w", "source_h", "cropped"} <= cols
    assert {"review_low", "review_high", "ood_score_threshold",
            "ood_area_threshold"} <= mcols
    assert row[0] == "[]", "pre-existing rows need a valid empty flag list"


def test_migration_is_idempotent(legacy_db):
    from app.db.migrate import run_migrations

    run_migrations(legacy_db)
    run_migrations(legacy_db)  # must not explode or duplicate
    with legacy_db.connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM inspections")).scalar() == 5


def test_migration_preserves_defect_rows(legacy_db):
    from app.db.migrate import run_migrations

    run_migrations(legacy_db)
    with legacy_db.connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM defects")).scalar() == 1


def test_defect_inserts_still_work_after_migration(legacy_db):
    """Regression: SQLite rewrites FK references when a table is renamed, which
    repointed defects.inspection_id at the dropped legacy table and broke every
    inspection that found a defect."""
    from app.db.migrate import run_migrations

    run_migrations(legacy_db)

    with legacy_db.connect() as c:
        ddl = c.execute(text(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='defects'"
        )).scalar()
    assert "inspections_legacy" not in (ddl or ""), "defects FK points at a dropped table"

    with legacy_db.begin() as c:
        c.execute(text(
            "INSERT INTO defects (inspection_id, x, y, w, h, area_px, confidence) "
            "VALUES (2, 1, 2, 3, 4, 12, 0.5)"
        ))
        assert c.execute(text("SELECT COUNT(*) FROM defects")).scalar() == 2


# --- multi-product profile migration ---------------------------------------
def test_migration_creates_the_builtin_bottle_profile(legacy_db):
    from app.db.migrate import run_migrations

    run_migrations(legacy_db)
    with legacy_db.connect() as c:
        row = c.execute(text(
            "SELECT slug, name, category, is_builtin FROM product_profiles"
        )).fetchall()
    assert len(row) == 1
    slug, name, category, builtin = row[0]
    assert (slug, category, bool(builtin)) == ("mvtec-bottle", "bottle", True)
    assert "Bottle" in name


def test_migration_backfills_existing_history_onto_the_bottle_profile(legacy_db):
    """Requirement: preserve every existing inspection and model."""
    from app.db.migrate import run_migrations

    run_migrations(legacy_db)
    with legacy_db.connect() as c:
        pid = c.execute(text(
            "SELECT id FROM product_profiles WHERE slug='mvtec-bottle'")).scalar()
        insp = c.execute(text("SELECT COUNT(*) FROM inspections")).scalar()
        orphan_i = c.execute(text(
            "SELECT COUNT(*) FROM inspections WHERE profile_id IS NULL")).scalar()
        orphan_m = c.execute(text(
            "SELECT COUNT(*) FROM models WHERE profile_id IS NULL")).scalar()
        attached = c.execute(text(
            "SELECT COUNT(*) FROM inspections WHERE profile_id = :p"), {"p": pid}
        ).scalar()
    assert insp == 5, "history must survive the migration"
    assert orphan_i == 0 and orphan_m == 0
    assert attached == 5


def test_only_one_active_model_per_profile_is_possible(legacy_db):
    """The database, not just application code, forbids two active models."""
    from sqlalchemy.exc import IntegrityError

    from app.db.migrate import run_migrations

    run_migrations(legacy_db)
    with legacy_db.begin() as c:
        pid = c.execute(text(
            "SELECT id FROM product_profiles WHERE slug='mvtec-bottle'")).scalar()
        for i in (1, 2):
            c.execute(text(
                "INSERT INTO models (id, profile_id, name, backbone, layers, category, "
                "image_size, coreset_ratio, trained_at, train_image_count, "
                "val_image_count, test_image_count, image_threshold, pixel_threshold, "
                "score_min, score_max, metrics_json, artifact_path, is_active) "
                "VALUES (:i, :p, :n, 'resnet18', 'layer2+layer3', 'bottle', 256, 0.01, "
                "CURRENT_TIMESTAMP, 10, 4, 4, 1.0, 1.0, 0.0, 1.0, '{}', 'a.pt', 0)"
            ), {"i": i, "p": pid, "n": f"m{i}"})
        c.execute(text("UPDATE models SET is_active = 1 WHERE id = 1"))

    with pytest.raises(IntegrityError):
        with legacy_db.begin() as c:
            c.execute(text("UPDATE models SET is_active = 1 WHERE id = 2"))


def test_two_profiles_may_each_have_their_own_active_model(legacy_db):
    """The constraint is per profile, not global."""
    from app.db.migrate import run_migrations

    run_migrations(legacy_db)
    with legacy_db.begin() as c:
        c.execute(text(
            "INSERT INTO product_profiles (slug, name, description, source_kind, "
            "dataset_root, category, backbone, layers, image_size, coreset_ratio, "
            "min_defect_area, is_builtin, archived, created_at) "
            "VALUES ('mvtec-toothbrush','Toothbrush','','mvtec','','toothbrush',"
            "'resnet18','layer2+layer3',256,0.01,120,1,0,CURRENT_TIMESTAMP)"
        ))
        ids = [r[0] for r in c.execute(text("SELECT id FROM product_profiles ORDER BY id"))]
        for n, pid in enumerate(ids, start=1):
            c.execute(text(
                "INSERT INTO models (profile_id, name, backbone, layers, category, "
                "image_size, coreset_ratio, trained_at, train_image_count, "
                "val_image_count, test_image_count, image_threshold, pixel_threshold, "
                "score_min, score_max, metrics_json, artifact_path, is_active) "
                "VALUES (:p, :n, 'resnet18', 'layer2+layer3', 'x', 256, 0.01, "
                "CURRENT_TIMESTAMP, 10, 4, 4, 1.0, 1.0, 0.0, 1.0, '{}', 'a.pt', 1)"
            ), {"p": pid, "n": f"active-{n}"})
        active = c.execute(text("SELECT COUNT(*) FROM models WHERE is_active=1")).scalar()
    assert active == 2


def test_profile_migration_is_idempotent(legacy_db):
    from app.db.migrate import run_migrations

    run_migrations(legacy_db)
    run_migrations(legacy_db)
    with legacy_db.connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM product_profiles")).scalar() == 1
        assert c.execute(text("SELECT COUNT(*) FROM inspections")).scalar() == 5

"""Product profiles: the unit of configuration for a multi-product station.

A profile owns its dataset, model configuration, trained models, thresholds and
metrics. Nothing is shared between profiles - that isolation is the point.

Validation status is *derived* rather than stored, so it can never drift from reality:
a deleted dataset folder or a missing model artifact is reflected the moment it is
asked for, instead of leaving a profile claiming to be ready.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import ModelRecord, ProductProfile

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

# Status values, ordered from least to most usable.
DATASET_MISSING = "dataset_missing"
UNTRAINED = "untrained"
TRAINING = "training"
ARTIFACT_MISSING = "artifact_missing"
READY_LIMITED = "ready_limited"
READY = "ready"

INSPECTABLE = (READY, READY_LIMITED)

# Built-in profiles shipped with the station. Seeded at startup, never duplicated.
BUILTIN_PROFILES: list[dict[str, Any]] = [
    {
        "slug": "mvtec-bottle",
        "name": "MVTec AD - Bottle",
        "description": (
            "Top-down views of a brown glass bottle opening, square frame, controlled "
            "studio lighting. Defect types: broken_large, broken_small, contamination."
        ),
        "source_kind": "mvtec",
        "category": "bottle",
        "backbone": "resnet18",
        "layers": "layer2+layer3",
        "image_size": 256,
        "coreset_ratio": 0.01,
        "min_defect_area": 120,
    },
    {
        "slug": "mvtec-toothbrush",
        "name": "MVTec AD - Toothbrush",
        "description": (
            "Top-down views of a toothbrush head on a dark background, square frame. "
            "Smaller category: 60 training images, one 'defective' class."
        ),
        "source_kind": "mvtec",
        "category": "toothbrush",
        "backbone": "resnet18",
        "layers": "layer2+layer3",
        "image_size": 256,
        "coreset_ratio": 0.01,
        "min_defect_area": 120,
    },
]


class ProfileError(RuntimeError):
    """Raised for invalid profile operations (bad slug, archived, built-in delete)."""


def dataset_dir(profile: ProductProfile) -> Path:
    """Where this profile's training data lives."""
    if profile.source_kind == "mvtec":
        return settings.datasets_dir / "MVTecAD" / profile.category
    return Path(profile.dataset_root)


def ensure_builtin_profiles(db: Session) -> None:
    """Create any missing built-in profile. Never overwrites operator edits."""
    existing = {p.slug for p in db.scalars(select(ProductProfile)).all()}
    created = False
    for spec in BUILTIN_PROFILES:
        if spec["slug"] in existing:
            continue
        db.add(ProductProfile(is_builtin=True, dataset_root="", **spec))
        created = True
    if created:
        db.commit()


def active_model(db: Session, profile_id: int) -> ModelRecord | None:
    """The one active model for this profile - never another profile's."""
    return db.scalar(
        select(ModelRecord).where(
            ModelRecord.profile_id == profile_id,
            ModelRecord.is_active.is_(True),
        )
    )


def status_of(db: Session, profile: ProductProfile) -> dict[str, Any]:
    """Derive the profile's validation status and the reason behind it."""
    from app.services import training_state

    # The demo engine ignores trained models entirely - it exists so the UI can be
    # driven without one. Gating it on an active model would make the documented
    # demo workflow impossible. It is always reported as limited, and both the API
    # and the UI label every demo result as "not real AI", so this cannot be
    # mistaken for a validated product.
    if settings.engine_mode == "demo":
        return {
            "status": READY_LIMITED,
            "reason": (
                "Demo engine: results are a classical-CV stand-in, not real anomaly "
                "detection, and no trained model is involved."
            ),
        }

    ts = training_state.snapshot()
    if ts.get("state") == "running" and ts.get("profile_id") == profile.id:
        return {"status": TRAINING, "reason": ts.get("message") or "Training in progress"}

    model = active_model(db, profile.id)
    if model is None:
        if not dataset_dir(profile).is_dir():
            return {
                "status": DATASET_MISSING,
                "reason": (
                    f"No dataset at {dataset_dir(profile)}. Fetch it with "
                    f"scripts/fetch_mvtec.py before training."
                ),
            }
        return {
            "status": UNTRAINED,
            "reason": "No model has been trained for this product yet.",
        }

    if not Path(model.artifact_path).is_file():
        return {
            "status": ARTIFACT_MISSING,
            "reason": (
                f"Model #{model.id} is registered but its artifact is missing from "
                f"disk ({model.artifact_path}). Retrain this product."
            ),
        }

    # A profile calibrated without any defective validation samples cannot have an
    # F1-optimal threshold or a meaningful out-of-scope area gate. Say so.
    try:
        metrics = json.loads(model.metrics_json or "{}")
    except json.JSONDecodeError:
        metrics = {}
    val = metrics.get("validation", {})
    if val.get("image_method") == "normal_percentile":
        return {
            "status": READY_LIMITED,
            "reason": (
                "Calibrated on normal images only: the threshold is a percentile of "
                "good-part scores, not an F1 optimum, and no defect-area evidence "
                "backs the out-of-scope gate."
            ),
        }
    return {"status": READY, "reason": "Trained, calibrated and validated."}


def to_payload(db: Session, profile: ProductProfile) -> dict[str, Any]:
    model = active_model(db, profile.id)
    st = status_of(db, profile)
    ds = dataset_dir(profile)
    try:
        metrics = json.loads(model.metrics_json or "{}") if model else {}
    except json.JSONDecodeError:
        metrics = {}
    test = metrics.get("test", {})

    # `test.auroc` used to be a bare float; since honest reporting it is an object
    # carrying the sample count and confidence interval. Accept both so a profile
    # list never breaks on a model trained under either convention.
    raw_auroc = test.get("auroc")
    auroc = raw_auroc.get("auroc") if isinstance(raw_auroc, dict) else raw_auroc
    auroc_ci = raw_auroc if isinstance(raw_auroc, dict) else None

    return {
        "id": profile.id,
        "slug": profile.slug,
        "name": profile.name,
        "description": profile.description,
        "source_kind": profile.source_kind,
        "category": profile.category,
        "dataset_path": str(ds),
        "dataset_present": ds.is_dir(),
        "backbone": profile.backbone,
        "layers": profile.layers,
        "image_size": profile.image_size,
        "coreset_ratio": profile.coreset_ratio,
        "min_defect_area": profile.min_defect_area,
        "is_builtin": profile.is_builtin,
        "archived": profile.archived,
        "created_at": profile.created_at,
        "status": st["status"],
        "status_reason": st["reason"],
        "inspectable": st["status"] in INSPECTABLE,
        "active_model_id": model.id if model else None,
        "model_count": len(profile.models),
        "test_auroc": auroc,
        "test_auroc_ci": auroc_ci,
        "test_f1": test.get("f1"),
        "test_n": test.get("n"),
        "test_coverage": test.get("coverage"),
        "test_review_rate": test.get("review_rate"),
        "trained_at": model.trained_at if model else None,
    }


def get_or_404(db: Session, profile_id: int) -> ProductProfile:
    profile = db.get(ProductProfile, profile_id)
    if profile is None:
        raise ProfileError(f"No product profile with id {profile_id}")
    return profile


def validate_slug(slug: str) -> str:
    slug = (slug or "").strip().lower()
    if not SLUG_RE.match(slug):
        raise ProfileError(
            "Slug must be lowercase letters, digits and single hyphens, e.g. 'my-part'."
        )
    return slug

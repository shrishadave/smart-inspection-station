"""Lookup/activation helpers for trained models (thin DB layer, no torch import)."""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select, update

from app.db.models import ModelRecord
from app.db.session import SessionLocal


def active_model_payload(profile_id: int) -> dict[str, Any] | None:
    """The active model FOR ONE PROFILE, as a plain dict, or None.

    There is intentionally no way to ask for "the" active model: on a multi-product
    station that question has no answer, and answering it anyway is exactly how one
    product's model ends up judging another.
    """
    with SessionLocal() as db:
        rec = db.scalar(
            select(ModelRecord).where(
                ModelRecord.profile_id == profile_id,
                ModelRecord.is_active.is_(True),
            )
        )
        if rec is None:
            return None
        return record_to_payload(rec)


def _json_or(raw: str | None, default: Any) -> Any:
    try:
        return json.loads(raw or "")
    except (TypeError, ValueError):
        return default


def record_to_payload(rec: ModelRecord) -> dict[str, Any]:
    try:
        metrics = json.loads(rec.metrics_json or "{}")
    except json.JSONDecodeError:
        metrics = {}
    return {
        "id": rec.id,
        "profile_id": rec.profile_id,
        "name": rec.name,
        "backbone": rec.backbone,
        "layers": rec.layers,
        "category": rec.category,
        "image_size": rec.image_size,
        "coreset_ratio": rec.coreset_ratio,
        "trained_at": rec.trained_at,
        "train_image_count": rec.train_image_count,
        "val_image_count": rec.val_image_count,
        "test_image_count": rec.test_image_count,
        "image_threshold": rec.image_threshold,
        "pixel_threshold": rec.pixel_threshold,
        "score_min": rec.score_min,
        "score_max": rec.score_max,
        "review_low": rec.review_low,
        "review_high": rec.review_high,
        "ood_score_threshold": rec.ood_score_threshold,
        "ood_area_threshold": rec.ood_area_threshold,
        "metrics": metrics,
        "orientation": _json_or(rec.orientation_json, {}),
        "artifact_path": rec.artifact_path,
        "is_active": rec.is_active,
    }


def activate(model_id: int) -> bool:
    """Activate a model within ITS OWN profile only."""
    with SessionLocal() as db:
        rec = db.get(ModelRecord, model_id)
        if rec is None:
            return False
        # Scope the deactivation to this profile: activating a bottle model must not
        # disturb which toothbrush model is live.
        db.execute(
            update(ModelRecord)
            .where(ModelRecord.profile_id == rec.profile_id)
            .values(is_active=False)
        )
        rec.is_active = True
        db.commit()
    return True

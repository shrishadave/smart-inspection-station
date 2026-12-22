"""SQLAlchemy 2.0 ORM models for inspection history, defects and trained models."""
from __future__ import annotations

import json

from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, Text, Boolean,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class ProductProfile(Base):
    """A product the station is configured to inspect.

    Each profile owns its dataset, its model configuration, its trained models and
    therefore its thresholds and metrics. Nothing is shared between profiles: that
    isolation is the whole point, so a bottle model can never judge a toothbrush.
    """

    __tablename__ = "product_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")

    # Where the training data comes from. "folder" (custom datasets) is deliberately
    # left in the schema so Phase 2 does not need another migration.
    source_kind: Mapped[str] = mapped_column(String(16), default="mvtec")
    dataset_root: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(64), default="")

    # Per-profile model configuration (requirement 1).
    backbone: Mapped[str] = mapped_column(String(60), default="resnet18")
    layers: Mapped[str] = mapped_column(String(120), default="layer2+layer3")
    image_size: Mapped[int] = mapped_column(Integer, default=256)
    coreset_ratio: Mapped[float] = mapped_column(Float, default=0.01)

    # Per-profile OpenCV post-processing.
    min_defect_area: Mapped[int] = mapped_column(Integer, default=120)

    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    models: Mapped[list["ModelRecord"]] = relationship(back_populates="profile")
    inspections: Mapped[list["Inspection"]] = relationship(back_populates="profile")

    @property
    def layer_list(self) -> list[str]:
        return [x for x in (self.layers or "").split("+") if x]


class ModelRecord(Base):
    """A trained PatchCore model + its independently calibrated thresholds."""
    __tablename__ = "models"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("product_profiles.id"), index=True, server_default="1",
    )
    name: Mapped[str] = mapped_column(String(120))
    backbone: Mapped[str] = mapped_column(String(60))
    layers: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(60))
    image_size: Mapped[int] = mapped_column(Integer)
    coreset_ratio: Mapped[float] = mapped_column(Float)

    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    train_image_count: Mapped[int] = mapped_column(Integer, default=0)
    val_image_count: Mapped[int] = mapped_column(Integer, default=0)
    test_image_count: Mapped[int] = mapped_column(Integer, default=0)

    # Calibrated INDEPENDENTLY on the validation split (never on test).
    image_threshold: Mapped[float] = mapped_column(Float)
    pixel_threshold: Mapped[float] = mapped_column(Float)
    # Raw score range from validation, used to map scores to a 0-1 UI scale.
    score_min: Mapped[float] = mapped_column(Float, default=0.0)
    score_max: Mapped[float] = mapped_column(Float, default=1.0)

    # Four-state decision bounds, all fitted on validation (see services/verdict.py).
    review_low: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    review_high: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    ood_score_threshold: Mapped[float] = mapped_column(Float, default=1e18, server_default="1e18")
    ood_area_threshold: Mapped[float] = mapped_column(Float, default=1.01, server_default="1.01")

    metrics_json: Mapped[str] = mapped_column(Text, default="{}")
    # Supported orientation, measured from training/validation data only.
    orientation_json: Mapped[str] = mapped_column(
        Text, default="{}", server_default="{}",
    )
    artifact_path: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)

    profile: Mapped[ProductProfile] = relationship(back_populates="models")
    inspections: Mapped[list["Inspection"]] = relationship(back_populates="model")

    __table_args__ = (
        Index("ix_models_active", "is_active"),
        # At most one active model per profile - enforced by the database, not by
        # convention, so no code path can ever activate two models for one product.
        Index(
            "ux_models_active_per_profile", "profile_id",
            unique=True, sqlite_where=text("is_active = 1"),
        ),
    )


class Inspection(Base):
    __tablename__ = "inspections"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    filename: Mapped[str] = mapped_column(String(255))

    original_path: Mapped[str] = mapped_column(Text)
    heatmap_path: Mapped[str] = mapped_column(Text)
    overlay_path: Mapped[str] = mapped_column(Text)
    mask_path: Mapped[str] = mapped_column(Text)

    anomaly_score: Mapped[float] = mapped_column(Float)          # raw model score
    normalized_score: Mapped[float] = mapped_column(Float)       # 0-1 for UI
    image_threshold: Mapped[float] = mapped_column(Float)        # raw-units threshold
    normalized_threshold: Mapped[float] = mapped_column(Float, default=0.5)  # 0-1 for UI
    pixel_threshold: Mapped[float] = mapped_column(Float)
    verdict: Mapped[str] = mapped_column(String(16))
    # JSON list of {code, message, severity} explaining REVIEW / OUT_OF_SCOPE.
    flags_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]")
    # Geometry actually inspected (uploads are centre-cropped to a square).
    source_w: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    source_h: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cropped: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")

    latency_ms: Mapped[int] = mapped_column(Integer)
    image_w: Mapped[int] = mapped_column(Integer)
    image_h: Mapped[int] = mapped_column(Integer)
    defect_count: Mapped[int] = mapped_column(Integer, default=0)
    defect_area_px: Mapped[int] = mapped_column(Integer, default=0)
    defect_area_ratio: Mapped[float] = mapped_column(Float, default=0.0)

    engine: Mapped[str] = mapped_column(String(20))  # "patchcore" | "demo"
    profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("product_profiles.id"), index=True, nullable=True,
    )
    model_id: Mapped[int | None] = mapped_column(ForeignKey("models.id"), nullable=True)

    profile: Mapped[ProductProfile | None] = relationship(back_populates="inspections")
    model: Mapped[ModelRecord | None] = relationship(back_populates="inspections")
    defects: Mapped[list["Defect"]] = relationship(
        back_populates="inspection", cascade="all, delete-orphan",
    )

    @property
    def flags(self) -> list[dict]:
        """Parsed view of ``flags_json`` so response models can read it directly."""
        try:
            parsed = json.loads(self.flags_json or "[]")
        except (TypeError, ValueError):
            return []
        return parsed if isinstance(parsed, list) else []

    __table_args__ = (
        CheckConstraint(
            "verdict IN ('PASS','FAIL','REVIEW','OUT_OF_SCOPE')", name="ck_verdict",
        ),
        Index("ix_inspections_created", "created_at"),
        Index("ix_inspections_verdict", "verdict"),
    )


class Defect(Base):
    __tablename__ = "defects"

    id: Mapped[int] = mapped_column(primary_key=True)
    inspection_id: Mapped[int] = mapped_column(
        ForeignKey("inspections.id", ondelete="CASCADE"), index=True,
    )
    x: Mapped[int] = mapped_column(Integer)
    y: Mapped[int] = mapped_column(Integer)
    w: Mapped[int] = mapped_column(Integer)
    h: Mapped[int] = mapped_column(Integer)
    area_px: Mapped[int] = mapped_column(Integer)
    confidence: Mapped[float] = mapped_column(Float)

    inspection: Mapped[Inspection] = relationship(back_populates="defects")


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text)

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.types import UtcDatetime


class ModelOut(BaseModel):
    id: int
    name: str
    backbone: str
    layers: str
    category: str
    image_size: int
    coreset_ratio: float
    trained_at: UtcDatetime
    train_image_count: int
    val_image_count: int
    test_image_count: int
    image_threshold: float
    pixel_threshold: float
    score_min: float
    score_max: float
    review_low: float = 0.0
    review_high: float = 0.0
    ood_score_threshold: float = 0.0
    ood_area_threshold: float = 1.01
    metrics: dict[str, Any] = Field(default_factory=dict)
    orientation: dict[str, Any] = Field(default_factory=dict)
    is_active: bool


class TrainRequest(BaseModel):
    profile_id: int | None = None
    category: str | None = None
    backbone: str | None = None
    image_size: int | None = None
    coreset_sampling_ratio: float | None = None
    coreset_candidates: list[float] | None = Field(
        default=None,
        description='Train one model per ratio and compare on validation',
    )
    activate: bool = Field(
        default=True,
        description='False registers the model without making it live',
    )
    val_normal_fraction: float | None = Field(default=None, ge=0.0, le=0.6)
    min_defect_area: int | None = Field(default=None, ge=0)
    max_train_images: int | None = Field(
        default=None, description="Cap training images (useful on low-RAM machines)",
    )


class TrainStatusOut(BaseModel):
    state: str                 # idle | running | done | error
    stage: str | None = None
    progress: float = 0.0
    message: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    model_id: int | None = None
    profile_id: int | None = None
    log: list[str] = Field(default_factory=list)


class EngineStatusOut(BaseModel):
    mode: str
    ready: bool
    error: str | None = None
    real_ai: bool | None = None
    description: str | None = None
    model_path: str | None = None

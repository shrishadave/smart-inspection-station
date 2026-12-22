from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.types import UtcDatetime


class ProfileOut(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    id: int
    slug: str
    name: str
    description: str
    source_kind: str
    category: str
    dataset_path: str
    dataset_present: bool
    backbone: str
    layers: str
    image_size: int
    coreset_ratio: float
    min_defect_area: int
    is_builtin: bool
    archived: bool
    created_at: UtcDatetime

    status: Literal[
        "dataset_missing", "untrained", "training",
        "artifact_missing", "ready_limited", "ready",
    ]
    status_reason: str
    inspectable: bool

    active_model_id: int | None = None
    model_count: int = 0
    test_auroc: float | None = None
    test_auroc_ci: dict[str, float] | None = None
    test_f1: float | None = None
    test_n: int | None = None
    test_coverage: float | None = None
    test_review_rate: float | None = None
    trained_at: UtcDatetime | None = None


class ProfileCreate(BaseModel):
    """Phase 1 accepts MVTec categories; `folder` is reserved for Phase 2."""

    slug: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    source_kind: Literal["mvtec"] = "mvtec"
    category: str = Field(min_length=1, max_length=64)
    backbone: str = "resnet18"
    layers: str = "layer2+layer3"
    image_size: int = Field(default=256, ge=64, le=1024)
    coreset_ratio: float = Field(default=0.01, gt=0.0, le=1.0)
    min_defect_area: int = Field(default=120, ge=0)


class ProfileUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    backbone: str | None = None
    layers: str | None = None
    image_size: int | None = Field(default=None, ge=64, le=1024)
    coreset_ratio: float | None = Field(default=None, gt=0.0, le=1.0)
    min_defect_area: int | None = Field(default=None, ge=0)
    archived: bool | None = None

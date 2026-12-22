from __future__ import annotations


from pydantic import BaseModel, ConfigDict, Field

from app.schemas.types import UtcDatetime


class DefectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int | None = None
    x: int
    y: int
    w: int
    h: int
    area_px: int
    confidence: float


class FlagOut(BaseModel):
    code: str
    message: str
    severity: str


class InspectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    id: int
    created_at: UtcDatetime
    filename: str
    anomaly_score: float
    normalized_score: float
    image_threshold: float
    normalized_threshold: float
    pixel_threshold: float
    verdict: str
    latency_ms: int
    image_w: int
    image_h: int
    defect_count: int
    defect_area_px: int
    defect_area_ratio: float
    engine: str
    profile_id: int | None = None
    model_id: int | None = None
    source_w: int = 0
    source_h: int = 0
    cropped: bool = False
    flags: list[FlagOut] = Field(default_factory=list)
    defects: list[DefectOut] = Field(default_factory=list)


class InspectionListOut(BaseModel):
    items: list[InspectionOut]
    total: int
    limit: int
    offset: int

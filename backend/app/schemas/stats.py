from __future__ import annotations

from pydantic import BaseModel, Field


class SummaryOut(BaseModel):
    total: int
    passed: int
    failed: int
    review: int = 0
    out_of_scope: int = 0
    inspected: int = 0        # PASS + FAIL: the parts actually judged
    pass_rate: float          # over `inspected`, not over `total`
    avg_score: float
    avg_latency_ms: float
    total_defects: int
    last_inspection_at: str | None = None


class TimeBucket(BaseModel):
    bucket: str
    passed: int
    failed: int
    review: int = 0
    out_of_scope: int = 0
    avg_score: float


class TimeSeriesOut(BaseModel):
    buckets: list[TimeBucket] = Field(default_factory=list)
    interval: str


class HistogramBin(BaseModel):
    lower: float
    upper: float
    passed: int
    failed: int


class DistributionOut(BaseModel):
    bins: list[HistogramBin] = Field(default_factory=list)
    threshold: float

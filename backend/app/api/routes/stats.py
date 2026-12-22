from __future__ import annotations

from datetime import timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Inspection
from app.db.session import get_db
from app.schemas.stats import (
    DistributionOut, HistogramBin, SummaryOut, TimeBucket, TimeSeriesOut,
)

router = APIRouter(tags=["analytics"])

def _iso_utc(v) -> str | None:
    """SQLite hands back naive UTC; emit an explicit offset for the browser."""
    if v is None:
        return None
    if getattr(v, 'tzinfo', None) is None:
        v = v.replace(tzinfo=timezone.utc)
    return v.isoformat()


_STRFTIME = {"hour": "%Y-%m-%d %H:00", "day": "%Y-%m-%d", "minute": "%Y-%m-%d %H:%M"}


@router.get("/stats/summary", response_model=SummaryOut)
def summary(
    db: Session = Depends(get_db),
    profile_id: int | None = Query(None),
) -> SummaryOut:
    scope = [Inspection.profile_id == profile_id] if profile_id is not None else []
    row = db.execute(
        select(
            func.count(Inspection.id),
            func.sum(func.iif(Inspection.verdict == "PASS", 1, 0)),
            func.sum(func.iif(Inspection.verdict == "FAIL", 1, 0)),
            func.sum(func.iif(Inspection.verdict == "REVIEW", 1, 0)),
            func.sum(func.iif(Inspection.verdict == "OUT_OF_SCOPE", 1, 0)),
            func.avg(Inspection.normalized_score),
            func.avg(Inspection.latency_ms),
            func.sum(Inspection.defect_count),
            func.max(Inspection.created_at),
        ).where(*scope)
    ).one()
    total = int(row[0] or 0)
    passed, failed = int(row[1] or 0), int(row[2] or 0)
    review, oos = int(row[3] or 0), int(row[4] or 0)
    # Yield is only meaningful over parts the station actually judged. Counting
    # out-of-scope uploads as failures would understate yield for no good reason.
    inspected = passed + failed
    return SummaryOut(
        total=total,
        passed=passed,
        failed=failed,
        review=review,
        out_of_scope=oos,
        inspected=inspected,
        pass_rate=round(passed / inspected, 4) if inspected else 0.0,
        avg_score=round(float(row[5] or 0.0), 4),
        avg_latency_ms=round(float(row[6] or 0.0), 1),
        total_defects=int(row[7] or 0),
        last_inspection_at=_iso_utc(row[8]),
    )


@router.get("/stats/timeseries", response_model=TimeSeriesOut)
def timeseries(
    db: Session = Depends(get_db),
    interval: str = Query("hour", pattern="^(minute|hour|day)$"),
    limit: int = Query(48, ge=1, le=400),
    profile_id: int | None = Query(None),
) -> TimeSeriesOut:
    scope = [Inspection.profile_id == profile_id] if profile_id is not None else []
    bucket = func.strftime(_STRFTIME[interval], Inspection.created_at).label("bucket")
    rows = db.execute(
        select(
            bucket,
            func.sum(func.iif(Inspection.verdict == "PASS", 1, 0)),
            func.sum(func.iif(Inspection.verdict == "FAIL", 1, 0)),
            func.sum(func.iif(Inspection.verdict == "REVIEW", 1, 0)),
            func.sum(func.iif(Inspection.verdict == "OUT_OF_SCOPE", 1, 0)),
            func.avg(Inspection.normalized_score),
        ).where(*scope).group_by(bucket).order_by(bucket.desc()).limit(limit)
    ).all()
    buckets = [
        TimeBucket(bucket=r[0], passed=int(r[1] or 0), failed=int(r[2] or 0),
                   review=int(r[3] or 0), out_of_scope=int(r[4] or 0),
                   avg_score=round(float(r[5] or 0.0), 4))
        for r in reversed(rows)
    ]
    return TimeSeriesOut(buckets=buckets, interval=interval)


@router.get("/stats/distribution", response_model=DistributionOut)
def distribution(
    db: Session = Depends(get_db), bins: int = Query(20, ge=5, le=60),
    profile_id: int | None = Query(None),
) -> DistributionOut:
    scope = [Inspection.profile_id == profile_id] if profile_id is not None else []
    # Out-of-scope uploads are not on the validated score scale, so plotting them
    # in the yield histogram would be misleading.
    rows = db.execute(
        select(Inspection.normalized_score, Inspection.verdict)
        .where(Inspection.verdict != "OUT_OF_SCOPE", *scope)
    ).all()
    counts = [[0, 0] for _ in range(bins)]
    for score, verdict in rows:
        idx = min(int(float(score) * bins), bins - 1)
        counts[idx][0 if verdict == "PASS" else 1] += 1  # REVIEW groups with FAIL

    # Scores are normalised with the decision threshold pinned at 0.5
    # (see app.services.pipeline._normalize), so the marker is always mid-scale.
    thr = 0.5

    return DistributionOut(
        bins=[
            HistogramBin(lower=round(i / bins, 4), upper=round((i + 1) / bins, 4),
                         passed=c[0], failed=c[1])
            for i, c in enumerate(counts)
        ],
        threshold=round(thr, 4),
    )

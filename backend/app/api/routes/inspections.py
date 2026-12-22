from __future__ import annotations

import os
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Inspection
from app.db.session import get_db
from app.schemas.inspection import InspectionListOut, InspectionOut

router = APIRouter(tags=["inspection"])

ARTIFACT_FIELDS = {
    "original": "original_path",
    "heatmap": "heatmap_path",
    "overlay": "overlay_path",
    "mask": "mask_path",
}


@router.get("/inspections", response_model=InspectionListOut)
def list_inspections(
    db: Session = Depends(get_db),
    limit: int = Query(25, ge=1, le=200),
    offset: int = Query(0, ge=0),
    verdict: str | None = Query(None, pattern="^(PASS|FAIL|REVIEW|OUT_OF_SCOPE)$"),
    profile_id: int | None = Query(None, description="Filter to one product"),
    min_score: float | None = Query(None, ge=0.0),
    since: datetime | None = None,
) -> InspectionListOut:
    conds = []
    if profile_id is not None:
        conds.append(Inspection.profile_id == profile_id)
    if verdict:
        conds.append(Inspection.verdict == verdict)
    if min_score is not None:
        conds.append(Inspection.normalized_score >= min_score)
    if since is not None:
        conds.append(Inspection.created_at >= since)

    total = db.scalar(select(func.count(Inspection.id)).where(*conds)) or 0
    rows = db.scalars(
        select(Inspection)
        .where(*conds)
        .options(selectinload(Inspection.defects))
        .order_by(Inspection.created_at.desc(), Inspection.id.desc())
        .limit(limit).offset(offset)
    ).all()
    return InspectionListOut(
        items=[InspectionOut.model_validate(r) for r in rows],
        total=total, limit=limit, offset=offset,
    )


@router.get("/inspections/{inspection_id}", response_model=InspectionOut)
def get_inspection(inspection_id: int, db: Session = Depends(get_db)) -> InspectionOut:
    rec = db.scalar(
        select(Inspection).where(Inspection.id == inspection_id)
        .options(selectinload(Inspection.defects))
    )
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Inspection not found")
    return InspectionOut.model_validate(rec)


@router.get("/inspections/{inspection_id}/image/{kind}")
def get_artifact(inspection_id: int, kind: str, db: Session = Depends(get_db)) -> Response:
    if kind not in ARTIFACT_FIELDS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"kind must be one of {sorted(ARTIFACT_FIELDS)}")
    rec = db.get(Inspection, inspection_id)
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Inspection not found")
    path = getattr(rec, ARTIFACT_FIELDS[kind])
    if not path or not os.path.exists(path):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Artifact '{kind}' missing on disk")
    with open(path, "rb") as fh:
        data = fh.read()
    return Response(content=data, media_type="image/png",
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.delete("/inspections/{inspection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_inspection(inspection_id: int, db: Session = Depends(get_db)) -> Response:
    rec = db.get(Inspection, inspection_id)
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Inspection not found")
    for field in ARTIFACT_FIELDS.values():
        p = getattr(rec, field)
        if p and os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                pass
    db.delete(rec)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

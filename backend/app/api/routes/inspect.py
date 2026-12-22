from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.inspection import InspectionOut
from app.services import profiles
from app.services.inference import EngineUnavailable
from app.services.pipeline import run_inspection

router = APIRouter(tags=["inspection"])

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}


@router.post("/inspect", response_model=InspectionOut,
             status_code=status.HTTP_201_CREATED)
async def inspect(
    file: UploadFile = File(...),
    profile_id: int = Form(..., description="Which product is being inspected"),
    db: Session = Depends(get_db),
) -> InspectionOut:
    from app.db.models import ProductProfile

    profile = db.get(ProductProfile, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"No product profile with id {profile_id}")
    if profile.archived:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Product '{profile.name}' is archived")

    # Requirement: never inspect with an untrained, unavailable or unvalidated model.
    st = profiles.status_of(db, profile)
    if st["status"] not in profiles.INSPECTABLE:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Product '{profile.name}' is not ready to inspect "
            f"({st['status']}): {st['reason']}",
        )

    name = file.filename or "upload.png"
    if "." in name and f".{name.rsplit('.', 1)[1].lower()}" not in ALLOWED_SUFFIXES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                            f"Unsupported file type: {name}")
    raw = await file.read()
    if not raw:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Empty upload")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            "Image exceeds 20 MB limit")
    try:
        rec = run_inspection(db, raw, name, profile)
    except EngineUnavailable as exc:
        # Never silently fall back to the demo engine.
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return InspectionOut.model_validate(rec)

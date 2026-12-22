from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import ModelRecord, ProductProfile
from app.db.session import get_db
from app.schemas.model import ModelOut, TrainRequest, TrainStatusOut
from app.schemas.profile import ProfileCreate, ProfileOut, ProfileUpdate
from app.services import inference, profiles, training_state
from app.services.model_registry import activate, record_to_payload

router = APIRouter(tags=["products"])


def _profile_or_404(db: Session, profile_id: int) -> ProductProfile:
    profile = db.get(ProductProfile, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"No product profile with id {profile_id}")
    return profile


@router.get("/profiles", response_model=list[ProfileOut])
def list_profiles(
    db: Session = Depends(get_db), include_archived: bool = False,
) -> list[ProfileOut]:
    profiles.ensure_builtin_profiles(db)
    stmt = select(ProductProfile).order_by(
        ProductProfile.is_builtin.desc(), ProductProfile.name,
    )
    if not include_archived:
        stmt = stmt.where(ProductProfile.archived.is_(False))
    return [ProfileOut(**profiles.to_payload(db, p)) for p in db.scalars(stmt).all()]


@router.get("/profiles/{profile_id}", response_model=ProfileOut)
def get_profile(profile_id: int, db: Session = Depends(get_db)) -> ProfileOut:
    return ProfileOut(**profiles.to_payload(db, _profile_or_404(db, profile_id)))


@router.post("/profiles", response_model=ProfileOut,
             status_code=status.HTTP_201_CREATED)
def create_profile(body: ProfileCreate, db: Session = Depends(get_db)) -> ProfileOut:
    try:
        slug = profiles.validate_slug(body.slug)
    except profiles.ProfileError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    profile = ProductProfile(
        **{**body.model_dump(exclude={"slug"}), "slug": slug},
        is_builtin=False, dataset_root="",
    )
    db.add(profile)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"A product with slug '{slug}' already exists") from exc
    db.refresh(profile)
    return ProfileOut(**profiles.to_payload(db, profile))


@router.patch("/profiles/{profile_id}", response_model=ProfileOut)
def update_profile(
    profile_id: int, body: ProfileUpdate, db: Session = Depends(get_db),
) -> ProfileOut:
    profile = _profile_or_404(db, profile_id)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    # Configuration changes must not be served from a stale cached engine.
    inference.reset_engine(profile_id)
    return ProfileOut(**profiles.to_payload(db, profile))


@router.delete("/profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_profile(profile_id: int, db: Session = Depends(get_db)) -> None:
    """Archive, never delete: inspection history and trained models are preserved."""
    profile = _profile_or_404(db, profile_id)
    if profile.is_builtin:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Built-in products cannot be removed")
    profile.archived = True
    db.commit()
    inference.reset_engine(profile_id)


@router.get("/profiles/{profile_id}/models", response_model=list[ModelOut])
def profile_models(profile_id: int, db: Session = Depends(get_db)) -> list[ModelOut]:
    _profile_or_404(db, profile_id)
    rows = db.scalars(
        select(ModelRecord)
        .where(ModelRecord.profile_id == profile_id)
        .order_by(ModelRecord.trained_at.desc())
    ).all()
    return [ModelOut(**record_to_payload(r)) for r in rows]


@router.post("/profiles/{profile_id}/models/{model_id}/activate",
             response_model=ModelOut)
def activate_model(
    profile_id: int, model_id: int, db: Session = Depends(get_db),
) -> ModelOut:
    _profile_or_404(db, profile_id)
    rec = db.get(ModelRecord, model_id)
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Model not found")
    if rec.profile_id != profile_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Model #{model_id} belongs to product {rec.profile_id} and cannot be "
            f"activated for product {profile_id}",
        )
    activate(model_id)
    inference.reset_engine(profile_id)
    db.refresh(rec)
    return ModelOut(**record_to_payload(rec))


@router.post("/profiles/{profile_id}/train", response_model=TrainStatusOut,
             status_code=status.HTTP_202_ACCEPTED)
def train_profile(
    profile_id: int,
    body: TrainRequest | None = None,
    db: Session = Depends(get_db),
) -> TrainStatusOut:
    profile = _profile_or_404(db, profile_id)
    if training_state.is_running():
        snap = training_state.snapshot()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"A training run is already in progress (product {snap.get('profile_id')}). "
            "This station trains one product at a time.",
        )
    if not profiles.dataset_dir(profile).is_dir():
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"No dataset at {profiles.dataset_dir(profile)}. Fetch it first.",
        )
    from app.services.trainer import launch_training

    launch_training(profile.id, body or TrainRequest())
    return TrainStatusOut(**training_state.snapshot())

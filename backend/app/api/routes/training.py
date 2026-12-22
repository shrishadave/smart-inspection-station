from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.schemas.model import TrainRequest, TrainStatusOut
from app.services import training_state

router = APIRouter(tags=["training"])


@router.post("/train", response_model=TrainStatusOut,
             status_code=status.HTTP_202_ACCEPTED)
def start_train(req: TrainRequest) -> TrainStatusOut:
    """Legacy entry point: trains the product named by `profile_id`.

    Prefer POST /api/profiles/{id}/train.
    """
    if training_state.is_running():
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "A training run is already in progress")
    if req.profile_id is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "profile_id is required: this station trains one product at a time.",
        )
    from app.services.trainer import launch_training

    launch_training(req.profile_id, req)
    return TrainStatusOut(**training_state.snapshot())


@router.get("/train/status", response_model=TrainStatusOut)
def train_status() -> TrainStatusOut:
    return TrainStatusOut(**training_state.snapshot())

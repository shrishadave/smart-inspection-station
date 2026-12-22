from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ModelRecord
from app.db.session import get_db
from app.schemas.model import EngineStatusOut, ModelOut
from app.services import inference
from app.services.model_registry import activate, record_to_payload

router = APIRouter(tags=["models"])


@router.get("/models", response_model=list[ModelOut])
def list_models(db: Session = Depends(get_db)) -> list[ModelOut]:
    rows = db.scalars(select(ModelRecord).order_by(ModelRecord.trained_at.desc())).all()
    return [ModelOut(**record_to_payload(r)) for r in rows]


@router.post("/models/{model_id}/activate", response_model=ModelOut)
def activate_model(model_id: int, db: Session = Depends(get_db)) -> ModelOut:
    if not activate(model_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Model not found")
    inference.reset_engine()
    rec = db.get(ModelRecord, model_id)
    db.refresh(rec)
    return ModelOut(**record_to_payload(rec))


@router.get("/engine", response_model=EngineStatusOut)
def engine() -> EngineStatusOut:
    return EngineStatusOut(**inference.engine_status())

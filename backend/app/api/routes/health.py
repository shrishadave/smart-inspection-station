from __future__ import annotations

from fastapi import APIRouter

from app.config import settings
from app.services.inference import engine_status

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "engine": engine_status(),
    }

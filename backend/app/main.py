"""FastAPI application factory for the Smart Inspection Station."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    health, inspect, inspections, models, profiles, stats, training,
)
from app.config import settings
from app.db.session import init_db

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
log = logging.getLogger("sis")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_dirs()
    init_db()

    # Built-in products are seeded on every start, so a new release that ships
    # another product profile does not need a migration.
    from app.db.session import SessionLocal
    from app.services.profiles import ensure_builtin_profiles

    with SessionLocal() as db:
        ensure_builtin_profiles(db)
    from app.services.inference import engine_status
    st = engine_status()
    if st["ready"]:
        log.info("Inference engine ready: %s", st.get("description"))
    else:
        log.warning("Inference engine NOT ready (%s): %s", st["mode"], st.get("error"))
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Industrial visual anomaly detection - Anomalib PatchCore + OpenCV",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for mod in (health, inspect, inspections, stats, training, models, profiles):
        app.include_router(mod.router, prefix=settings.api_prefix)
    return app


app = create_app()

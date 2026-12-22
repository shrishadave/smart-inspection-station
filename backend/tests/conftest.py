"""Test fixtures: isolated DB + artifact dirs, and the deterministic demo engine.

The suite never loads torch or a trained model, so it runs in seconds.

NOTE: the environment is configured at IMPORT time (not in a fixture) because
``app.config`` builds its cached Settings the moment any app module is imported,
which happens during test collection - before fixtures run.
"""
from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

_TEST_DATA_DIR = Path(tempfile.mkdtemp(prefix="sis-test-"))
os.environ["SIS_DATA_DIR"] = str(_TEST_DATA_DIR)
os.environ["SIS_ENGINE_MODE"] = "demo"

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.db.session import engine as db_engine  # noqa: E402
from app.main import create_app  # noqa: E402


def test_data_dir() -> Path:
    return _TEST_DATA_DIR


@pytest.fixture(autouse=True)
def _fresh_db() -> Iterator[None]:
    """Each test starts from an empty schema."""
    settings.ensure_dirs()
    Base.metadata.drop_all(db_engine)
    Base.metadata.create_all(db_engine)
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def profile_id(client: TestClient) -> int:
    """The built-in bottle profile, seeded on app startup."""
    rows = client.get("/api/profiles").json()
    return next(p["id"] for p in rows if p["slug"] == "mvtec-bottle")


@pytest.fixture
def second_profile_id(client: TestClient) -> int:
    """A second product, so isolation can actually be exercised."""
    rows = client.get("/api/profiles").json()
    return next(p["id"] for p in rows if p["slug"] == "mvtec-toothbrush")


def _encode(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", img)
    assert ok, "cv2 failed to encode test fixture"
    return buf.tobytes()


@pytest.fixture
def png_bytes() -> bytes:
    """A small synthetic 'part' image with a bright blemish."""
    img = np.full((240, 240, 3), 40, dtype=np.uint8)
    cv2.circle(img, (120, 120), 70, (90, 90, 90), -1)
    cv2.circle(img, (150, 100), 9, (235, 235, 235), -1)  # the 'defect'
    return _encode(img)


@pytest.fixture
def flat_png_bytes() -> bytes:
    return _encode(np.full((160, 160, 3), 70, dtype=np.uint8))

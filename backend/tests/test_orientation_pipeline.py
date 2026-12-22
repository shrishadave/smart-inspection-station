"""Orientation protection through the real inspection pipeline."""
from __future__ import annotations

import cv2
import numpy as np
import pytest
from sqlalchemy import select

from app.db.models import ProductProfile
from app.db.session import SessionLocal
from app.services import pipeline
from app.services.inference import InferenceResult


class StubEngine:
    """Returns a fixed, unremarkable score so the verdict turns on orientation."""

    name = "patchcore"

    def __init__(self, score: float = 9.0):
        self.score = score

    def predict(self, image_bgr):
        amap = np.zeros((256, 256), dtype=np.float32)
        return InferenceResult(self.score, amap, "patchcore")

    def info(self):
        return {"engine": "patchcore", "real_ai": True}


def _bar(angle_deg: float, size: int = 400) -> bytes:
    img = np.zeros((size, size, 3), dtype=np.uint8)
    cv2.ellipse(img, (size // 2, size // 2), (size // 8, size // 3),
                angle_deg, 0, 360, (210, 210, 210), -1)
    rng = np.random.default_rng(0)
    img = cv2.add(img, rng.integers(0, 28, size=(size, size, 3), dtype=np.uint8))
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


PAYLOAD = {
    "id": None, "profile_id": 1, "artifact_path": "none.pt",
    "image_threshold": 10.0, "pixel_threshold": 0.9,
    "score_min": 8.0, "score_max": 26.0,
    "review_low": 10.0, "review_high": 10.0,
    "ood_score_threshold": 100.0, "ood_area_threshold": 0.95,
    "orientation": {
        "enabled": True, "angle_center": 0.0, "tolerance_deg": 10.0,
        "area_frac_mean": 0.132, "elongation_mean": 2.65,
        "n_reference": 40, "source": "test",
    },
}


@pytest.fixture
def profile(client):  # noqa: ARG001 - client triggers app startup + seeding
    with SessionLocal() as db:
        return db.scalar(select(ProductProfile).where(
            ProductProfile.slug == "mvtec-bottle"))


@pytest.fixture
def model_row(profile):
    """A real model row: inspections carry a foreign key to one."""
    from app.db.models import ModelRecord

    with SessionLocal() as db:
        m = ModelRecord(
            profile_id=profile.id, name="orientation-test", backbone="resnet18",
            layers="layer2+layer3", category="bottle", image_size=256,
            coreset_ratio=0.01, train_image_count=1, val_image_count=1,
            test_image_count=1, image_threshold=10.0, pixel_threshold=0.9,
            metrics_json="{}", artifact_path="none.pt", is_active=False,
        )
        db.add(m)
        db.commit()
        return m.id


@pytest.fixture
def with_orientation(monkeypatch, model_row, profile):
    payload = {**PAYLOAD, "id": model_row, "profile_id": profile.id}
    monkeypatch.setattr(pipeline, "active_model_payload", lambda _pid: payload)


def test_aligned_part_passes(profile, with_orientation):
    with SessionLocal() as db:
        rec = pipeline.run_inspection(db, _bar(0), "aligned.png", profile,
                                      engine=StubEngine(9.0))
        assert rec.verdict == "PASS"
        assert rec.flags == []


def test_misaligned_part_is_review_with_a_reposition_instruction(
    profile, with_orientation,
):
    with SessionLocal() as db:
        rec = pipeline.run_inspection(db, _bar(40), "rotated.png", profile,
                                      engine=StubEngine(9.0))
    assert rec.verdict == "REVIEW", "a good part placed wrong must not read as a defect"
    codes = [f["code"] for f in rec.flags]
    assert "misaligned_product" in codes
    msg = next(f["message"] for f in rec.flags if f["code"] == "misaligned_product")
    assert "reposition" in msg.lower()


def test_misalignment_outranks_a_high_score(profile, with_orientation):
    """A rotated part scores high; the useful answer is still 'reposition'."""
    with SessionLocal() as db:
        rec = pipeline.run_inspection(db, _bar(40), "rotated-hot.png", profile,
                                      engine=StubEngine(24.0))
    assert rec.verdict == "REVIEW"
    assert "misaligned_product" in [f["code"] for f in rec.flags]


def test_orientation_is_not_enforced_when_uncalibrated(profile, monkeypatch, model_row):
    payload = {**PAYLOAD, "id": model_row, "profile_id": profile.id,
               "orientation": {"enabled": False}}
    monkeypatch.setattr(pipeline, "active_model_payload", lambda _pid: payload)
    with SessionLocal() as db:
        rec = pipeline.run_inspection(db, _bar(40), "rotated.png", profile,
                                      engine=StubEngine(9.0))
    assert rec.verdict == "PASS"


def test_demo_mode_does_not_enforce_orientation(client, profile, with_orientation):
    """The demo engine has no validated model, so it has no orientation range either.

    It must still answer, and its results stay labelled as not-real-AI elsewhere in
    the API; what it must not do is invent a misalignment verdict it cannot justify.
    """
    r = client.post("/api/inspect",
                    files={"file": ("rot.png", _bar(40), "image/png")},
                    data={"profile_id": str(profile.id)})
    assert r.status_code == 201
    body = r.json()
    assert body["engine"] == "demo"
    assert "misaligned_product" not in [f["code"] for f in body["flags"]]


def test_flag_payload_reaches_the_api_response(client, profile, png_bytes):
    """Whatever flags the pipeline raises are serialised for the operator."""
    r = client.post("/api/inspect",
                    files={"file": ("p.png", png_bytes, "image/png")},
                    data={"profile_id": str(profile.id)})
    assert r.status_code == 201
    assert isinstance(r.json()["flags"], list)

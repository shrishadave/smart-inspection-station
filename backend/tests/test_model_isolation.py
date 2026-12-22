"""Model isolation: one product's model must never judge another's parts.

These exercise the real registry code with a stubbed PatchCore engine, so the
guarantees are tested rather than assumed.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.services import inference
from app.services.verdict import DomainCalibration, FAIL, PASS, decide


class StubEngine:
    """Stands in for PatchCoreEngine; records which profile it was built for."""

    name = "patchcore"

    def __init__(self, model_path, meta=None, profile_id=None, model_id=None):
        self.model_path = Path(model_path)
        self.meta = meta or {}
        self.profile_id = profile_id
        self.model_id = model_id

    def predict(self, image_bgr):  # pragma: no cover - not exercised here
        raise NotImplementedError

    def info(self):
        return {"engine": "patchcore", "real_ai": True,
                "profile_id": self.profile_id, "model_id": self.model_id}


@pytest.fixture
def patchcore_mode(monkeypatch, tmp_path):
    """Run the registry in real-engine mode with a stubbed engine class."""
    monkeypatch.setattr(settings, "engine_mode", "patchcore")
    monkeypatch.setattr(inference, "PatchCoreEngine", StubEngine)
    inference.reset_engine()
    yield tmp_path
    inference.reset_engine()


def _payload(profile_id: int, model_id: int, path: Path, **over):
    artifact = path / f"m{model_id}.pt"
    artifact.write_bytes(b"stub")
    base = {
        "id": model_id, "profile_id": profile_id, "artifact_path": str(artifact),
        "image_threshold": 10.0, "pixel_threshold": 11.0,
        "score_min": 8.0, "score_max": 26.0,
        "review_low": 10.0, "review_high": 10.0,
        "ood_score_threshold": 32.0, "ood_area_threshold": 0.8,
    }
    base.update(over)
    return base


def test_each_profile_gets_its_own_engine(patchcore_mode, monkeypatch):
    store = {1: _payload(1, 101, patchcore_mode), 2: _payload(2, 202, patchcore_mode)}
    monkeypatch.setattr(inference, "active_model_payload", store.get, raising=False)
    monkeypatch.setattr("app.services.model_registry.active_model_payload", store.get)

    a = inference.get_engine(1)
    b = inference.get_engine(2)
    assert a is not b
    assert (a.profile_id, a.model_id) == (1, 101)
    assert (b.profile_id, b.model_id) == (2, 202)


def test_engine_is_cached_per_profile(patchcore_mode, monkeypatch):
    store = {1: _payload(1, 101, patchcore_mode)}
    monkeypatch.setattr("app.services.model_registry.active_model_payload", store.get)

    first = inference.get_engine(1)
    assert inference.get_engine(1) is first, "engine should not reload every request"
    assert inference.cached_profile_ids() == [1]


def test_a_profile_without_a_model_never_borrows_another(patchcore_mode, monkeypatch):
    """The central guarantee: profile 2 has no model and must get nothing."""
    store = {1: _payload(1, 101, patchcore_mode)}
    monkeypatch.setattr("app.services.model_registry.active_model_payload", store.get)

    assert inference.get_engine(1).model_id == 101
    with pytest.raises(inference.EngineUnavailable) as exc:
        inference.get_engine(2)
    assert "no active trained model" in str(exc.value).lower()


def test_a_model_belonging_to_another_profile_is_refused(patchcore_mode, monkeypatch):
    """Even if the registry hands back a mismatched row, loading must refuse."""
    wrong = {2: _payload(1, 101, patchcore_mode)}  # profile_id 1 returned for key 2
    monkeypatch.setattr("app.services.model_registry.active_model_payload", wrong.get)

    with pytest.raises(inference.EngineUnavailable) as exc:
        inference.get_engine(2)
    msg = str(exc.value)
    assert "belongs to profile 1" in msg and "Refusing" in msg


def test_least_recently_used_engine_is_evicted(patchcore_mode, monkeypatch):
    monkeypatch.setattr(inference, "MAX_CACHED_ENGINES", 2)
    store = {i: _payload(i, 100 + i, patchcore_mode) for i in (1, 2, 3)}
    monkeypatch.setattr("app.services.model_registry.active_model_payload", store.get)

    inference.get_engine(1)
    inference.get_engine(2)
    inference.get_engine(1)       # 1 becomes most recent, so 2 is now the LRU
    inference.get_engine(3)
    assert inference.cached_profile_ids() == [1, 3]

    reloaded = inference.get_engine(2)   # evicted engines reload correctly
    assert reloaded.model_id == 102


def test_resetting_one_profile_leaves_the_others_loaded(patchcore_mode, monkeypatch):
    store = {1: _payload(1, 101, patchcore_mode), 2: _payload(2, 202, patchcore_mode)}
    monkeypatch.setattr("app.services.model_registry.active_model_payload", store.get)

    inference.get_engine(1)
    inference.get_engine(2)
    inference.reset_engine(1)
    assert inference.cached_profile_ids() == [2]


def test_engine_status_is_reported_per_product(patchcore_mode, monkeypatch):
    store = {1: _payload(1, 101, patchcore_mode)}
    monkeypatch.setattr("app.services.model_registry.active_model_payload", store.get)

    assert inference.engine_status(1)["ready"] is True
    bad = inference.engine_status(2)
    assert bad["ready"] is False and bad["error"]


# --- threshold isolation -----------------------------------------------------
def test_each_product_decides_with_its_own_thresholds():
    """The same raw score must be free to mean different things per product."""
    bottle = DomainCalibration(image_threshold=10.32, review_low=10.32,
                               review_high=10.32, ood_score_threshold=32.2,
                               ood_area_threshold=0.80)
    toothbrush = DomainCalibration(image_threshold=18.00, review_low=18.0,
                                   review_high=18.0, ood_score_threshold=40.0,
                                   ood_area_threshold=0.55)

    score, area = 15.0, 0.1
    assert decide(score, area, bottle)[0] == FAIL
    assert decide(score, area, toothbrush)[0] == PASS

    # And an area that is out of scope for one product is a defect for the other.
    assert decide(20.0, 0.60, toothbrush)[0] == "OUT_OF_SCOPE"
    assert decide(20.0, 0.60, bottle)[0] == FAIL


def test_activating_a_model_does_not_disturb_other_products(
    client: TestClient, profile_id: int, second_profile_id: int,
):
    from app.db.models import ModelRecord
    from app.db.session import SessionLocal

    with SessionLocal() as db:
        made = []
        for pid in (profile_id, second_profile_id):
            m = ModelRecord(
                profile_id=pid, name=f"m-{pid}", backbone="resnet18",
                layers="layer2+layer3", category="x", image_size=256,
                coreset_ratio=0.01, train_image_count=1, val_image_count=1,
                test_image_count=1, image_threshold=1.0, pixel_threshold=1.0,
                metrics_json="{}", artifact_path="none.pt", is_active=True,
            )
            db.add(m)
            made.append(m)
        db.commit()
        ids = [m.id for m in made]

    # Re-activating the first product's model must leave the second's alone.
    r = client.post(f"/api/profiles/{profile_id}/models/{ids[0]}/activate")
    assert r.status_code == 200
    with SessionLocal() as db:
        assert db.get(ModelRecord, ids[1]).is_active is True


def test_activating_a_foreign_model_is_refused(
    client: TestClient, profile_id: int, second_profile_id: int,
):
    from app.db.models import ModelRecord
    from app.db.session import SessionLocal

    with SessionLocal() as db:
        m = ModelRecord(
            profile_id=second_profile_id, name="foreign", backbone="resnet18",
            layers="layer2+layer3", category="x", image_size=256, coreset_ratio=0.01,
            train_image_count=1, val_image_count=1, test_image_count=1,
            image_threshold=1.0, pixel_threshold=1.0, metrics_json="{}",
            artifact_path="none.pt", is_active=False,
        )
        db.add(m)
        db.commit()
        mid = m.id

    r = client.post(f"/api/profiles/{profile_id}/models/{mid}/activate")
    assert r.status_code == 409
    assert "cannot be activated" in r.json()["detail"]


def test_profile_models_endpoint_lists_only_that_products_models(
    client: TestClient, profile_id: int, second_profile_id: int,
):
    from app.db.models import ModelRecord
    from app.db.session import SessionLocal

    with SessionLocal() as db:
        for pid, name in ((profile_id, "a"), (second_profile_id, "b")):
            db.add(ModelRecord(
                profile_id=pid, name=name, backbone="resnet18",
                layers="layer2+layer3", category="x", image_size=256,
                coreset_ratio=0.01, train_image_count=1, val_image_count=1,
                test_image_count=1, image_threshold=1.0, pixel_threshold=1.0,
                metrics_json="{}", artifact_path="none.pt", is_active=False,
            ))
        db.commit()

    a = client.get(f"/api/profiles/{profile_id}/models").json()
    b = client.get(f"/api/profiles/{second_profile_id}/models").json()
    assert [m["name"] for m in a] == ["a"]
    assert [m["name"] for m in b] == ["b"]


def test_every_inspection_agrees_with_its_models_product(
    client: TestClient, png_bytes: bytes, profile_id: int, second_profile_id: int,
):
    """Provenance invariant: inspection.profile_id == model.profile_id, always."""
    from app.db.models import Inspection, ModelRecord
    from app.db.session import SessionLocal

    for pid in (profile_id, second_profile_id):
        client.post("/api/inspect",
                    files={"file": ("p.png", png_bytes, "image/png")},
                    data={"profile_id": str(pid)})

    with SessionLocal() as db:
        for insp in db.query(Inspection).all():
            if insp.model_id is None:
                continue
            model = db.get(ModelRecord, insp.model_id)
            assert model.profile_id == insp.profile_id, (
                f"inspection {insp.id} on product {insp.profile_id} used a model "
                f"belonging to product {model.profile_id}"
            )

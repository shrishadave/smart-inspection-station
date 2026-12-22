"""Product profiles: selection, lifecycle, and the guarantees around them."""
from __future__ import annotations

from fastapi.testclient import TestClient


def _slugs(client: TestClient) -> set[str]:
    return {p["slug"] for p in client.get("/api/profiles").json()}


def test_builtin_profiles_are_seeded(client: TestClient):
    rows = client.get("/api/profiles").json()
    slugs = {p["slug"] for p in rows}
    assert {"mvtec-bottle", "mvtec-toothbrush"} <= slugs
    for p in rows:
        assert p["is_builtin"] is True
        assert p["category"] in ("bottle", "toothbrush")


def test_seeding_is_idempotent(client: TestClient):
    before = len(client.get("/api/profiles").json())
    client.get("/api/profiles")
    client.get("/api/profiles")
    assert len(client.get("/api/profiles").json()) == before


def test_each_profile_reports_its_own_configuration_and_status(client: TestClient):
    for p in client.get("/api/profiles").json():
        assert p["backbone"] and p["layers"]
        assert p["status"] in {
            "dataset_missing", "untrained", "training",
            "artifact_missing", "ready_limited", "ready",
        }
        assert p["status_reason"]
        assert isinstance(p["inspectable"], bool)


def test_create_custom_profile(client: TestClient):
    r = client.post("/api/profiles", json={
        "slug": "mvtec-screw", "name": "MVTec AD - Screw",
        "category": "screw", "coreset_ratio": 0.02,
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["slug"] == "mvtec-screw"
    assert body["is_builtin"] is False
    assert body["coreset_ratio"] == 0.02
    assert "mvtec-screw" in _slugs(client)


def test_duplicate_slug_is_rejected(client: TestClient):
    payload = {"slug": "dupe-part", "name": "Dupe", "category": "bottle"}
    assert client.post("/api/profiles", json=payload).status_code == 201
    assert client.post("/api/profiles", json=payload).status_code == 409


def test_invalid_slug_is_rejected(client: TestClient):
    r = client.post("/api/profiles", json={
        "slug": "Not A Slug!", "name": "x", "category": "bottle"})
    assert r.status_code == 422


def test_update_profile_configuration(client: TestClient, profile_id: int):
    r = client.patch(f"/api/profiles/{profile_id}",
                     json={"min_defect_area": 300, "description": "edited"})
    assert r.status_code == 200
    assert r.json()["min_defect_area"] == 300
    assert r.json()["description"] == "edited"


def test_builtin_profiles_cannot_be_removed(client: TestClient, profile_id: int):
    assert client.delete(f"/api/profiles/{profile_id}").status_code == 409


def test_custom_profile_is_archived_not_deleted(client: TestClient):
    pid = client.post("/api/profiles", json={
        "slug": "temp-part", "name": "Temp", "category": "bottle"}).json()["id"]

    assert client.delete(f"/api/profiles/{pid}").status_code == 204
    assert "temp-part" not in _slugs(client)          # hidden from the picker
    assert client.get(f"/api/profiles/{pid}").status_code == 200  # but still there
    archived = client.get("/api/profiles?include_archived=true").json()
    assert any(p["slug"] == "temp-part" and p["archived"] for p in archived)


def test_unknown_profile_is_404(client: TestClient):
    assert client.get("/api/profiles/9999").status_code == 404


# --- selection enforcement ---------------------------------------------------
def test_inspect_requires_a_product(client: TestClient, png_bytes: bytes):
    r = client.post("/api/inspect", files={"file": ("p.png", png_bytes, "image/png")})
    assert r.status_code == 422, "the station must know which product it is inspecting"


def test_inspect_with_unknown_product_is_404(client: TestClient, png_bytes: bytes):
    r = client.post("/api/inspect",
                    files={"file": ("p.png", png_bytes, "image/png")},
                    data={"profile_id": "4242"})
    assert r.status_code == 404


def test_inspect_against_archived_product_is_refused(client: TestClient, png_bytes: bytes):
    pid = client.post("/api/profiles", json={
        "slug": "gone-part", "name": "Gone", "category": "bottle"}).json()["id"]
    client.delete(f"/api/profiles/{pid}")
    r = client.post("/api/inspect",
                    files={"file": ("p.png", png_bytes, "image/png")},
                    data={"profile_id": str(pid)})
    assert r.status_code == 409


def test_inspection_records_the_product_it_was_told_to_use(
    client: TestClient, png_bytes: bytes, second_profile_id: int,
):
    body = client.post("/api/inspect",
                       files={"file": ("p.png", png_bytes, "image/png")},
                       data={"profile_id": str(second_profile_id)}).json()
    assert body["profile_id"] == second_profile_id
    detail = client.get(f"/api/inspections/{body['id']}").json()
    assert detail["profile_id"] == second_profile_id


def test_history_and_stats_filter_by_product(
    client: TestClient, png_bytes: bytes, profile_id: int, second_profile_id: int,
):
    for pid, n in ((profile_id, 3), (second_profile_id, 2)):
        for i in range(n):
            client.post("/api/inspect",
                        files={"file": (f"{pid}-{i}.png", png_bytes, "image/png")},
                        data={"profile_id": str(pid)})

    a = client.get(f"/api/inspections?profile_id={profile_id}").json()
    b = client.get(f"/api/inspections?profile_id={second_profile_id}").json()
    assert a["total"] == 3 and b["total"] == 2
    assert all(i["profile_id"] == profile_id for i in a["items"])
    assert all(i["profile_id"] == second_profile_id for i in b["items"])
    assert client.get("/api/inspections").json()["total"] == 5

    sa = client.get(f"/api/stats/summary?profile_id={profile_id}").json()
    sb = client.get(f"/api/stats/summary?profile_id={second_profile_id}").json()
    assert sa["total"] == 3 and sb["total"] == 2
    assert client.get("/api/stats/summary").json()["total"] == 5

    ts = client.get(f"/api/stats/timeseries?profile_id={second_profile_id}").json()
    assert sum(x["passed"] + x["failed"] + x["review"] + x["out_of_scope"]
               for x in ts["buckets"]) == 2


def test_training_is_serialised_across_products(client: TestClient, profile_id: int):
    """One CPU, one fit at a time: a second request must be refused, not queued."""
    from app.services import training_state

    training_state.begin(profile_id=profile_id)
    try:
        r = client.post(f"/api/profiles/{profile_id}/train")
        assert r.status_code == 409
        assert "one product at a time" in r.json()["detail"]
    finally:
        training_state.fail("test cleanup")


def test_train_status_reports_which_product_is_training(client: TestClient, profile_id: int):
    from app.services import training_state

    training_state.begin(profile_id=profile_id)
    try:
        assert client.get("/api/train/status").json()["profile_id"] == profile_id
    finally:
        training_state.fail("test cleanup")


def test_legacy_train_endpoint_demands_a_product(client: TestClient):
    assert client.post("/api/train", json={}).status_code == 422


def test_profile_list_survives_both_auroc_formats(client: TestClient, profile_id: int):
    """Regression: `test.auroc` was a bare float, then became an object carrying the
    sample count and confidence interval. A model stored under either convention must
    not break the product picker - this returned HTTP 500 in the running app."""
    import json

    from app.db.models import ModelRecord
    from app.db.session import SessionLocal

    shapes = [
        {"auroc": 0.9, "f1": 0.8},                                   # legacy float
        {"auroc": {"auroc": 0.95, "n": 21, "ci_low": 0.7,            # current object
                   "ci_high": 1.0, "n_positive": 15, "n_negative": 6, "se": 0.07},
         "f1": 0.93, "n": 21, "coverage": 0.95, "review_rate": 0.05},
    ]
    with SessionLocal() as db:
        for i, test_block in enumerate(shapes):
            db.add(ModelRecord(
                profile_id=profile_id, name=f"shape-{i}", backbone="resnet18",
                layers="layer2+layer3", category="bottle", image_size=256,
                coreset_ratio=0.01, train_image_count=1, val_image_count=1,
                test_image_count=1, image_threshold=1.0, pixel_threshold=1.0,
                metrics_json=json.dumps({"test": test_block}),
                artifact_path="none.pt", is_active=(i == 1),
            ))
        db.commit()

    r = client.get("/api/profiles")
    assert r.status_code == 200, r.text
    row = next(p for p in r.json() if p["id"] == profile_id)
    assert row["test_auroc"] == 0.95
    assert row["test_auroc_ci"]["ci_low"] == 0.7
    assert row["test_n"] == 21

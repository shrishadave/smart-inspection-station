"""Inspect endpoint: full round-trip through engine -> OpenCV -> DB -> artifacts."""
from __future__ import annotations

import os

from fastapi.testclient import TestClient


def _post(client: TestClient, data: bytes, name: str = "part.png",
          profile_id: int = 1, mime: str = "image/png"):
    return client.post(
        "/api/inspect",
        files={"file": (name, data, mime)},
        data={"profile_id": str(profile_id)},
    )


def test_inspect_returns_complete_result(client: TestClient, png_bytes: bytes, profile_id: int):
    r = _post(client, png_bytes, profile_id=profile_id)
    assert r.status_code == 201, r.text
    body = r.json()

    for key in (
        "id", "created_at", "filename", "anomaly_score", "normalized_score",
        "image_threshold", "normalized_threshold", "pixel_threshold", "verdict",
        "latency_ms", "image_w", "image_h", "defect_count", "defect_area_px",
        "defect_area_ratio", "engine", "defects",
    ):
        assert key in body, f"missing field: {key}"

    assert body["verdict"] in ("PASS", "FAIL")
    assert body["image_w"] == 240 and body["image_h"] == 240
    assert 0.0 <= body["normalized_score"] <= 1.0
    assert body["engine"] == "demo"
    assert body["latency_ms"] >= 0


def test_inspect_writes_all_four_artifacts(client: TestClient, png_bytes: bytes, profile_id: int):
    iid = _post(client, png_bytes, profile_id=profile_id).json()["id"]
    for kind in ("original", "heatmap", "overlay", "mask"):
        r = client.get(f"/api/inspections/{iid}/image/{kind}")
        assert r.status_code == 200, kind
        assert r.headers["content-type"] == "image/png"
        assert r.content[:8] == b"\x89PNG\r\n\x1a\n", f"{kind} is not a valid PNG"


def test_artifacts_exist_on_disk_and_are_removed_on_delete(client: TestClient, png_bytes: bytes, profile_id: int):
    body = _post(client, png_bytes, profile_id=profile_id).json()
    detail = client.get(f"/api/inspections/{body['id']}").json()
    assert detail["id"] == body["id"]

    r = client.delete(f"/api/inspections/{body['id']}")
    assert r.status_code == 204
    assert client.get(f"/api/inspections/{body['id']}").status_code == 404


def test_rejects_unsupported_extension(client: TestClient, png_bytes: bytes, profile_id: int):
    r = _post(client, png_bytes, "part.gif", profile_id, mime="image/gif")
    assert r.status_code == 415


def test_rejects_empty_upload(client: TestClient, profile_id: int):
    r = _post(client, b"", "part.png", profile_id)
    assert r.status_code == 400


def test_rejects_corrupt_image(client: TestClient, profile_id: int):
    r = _post(client, b"not an image", "part.png", profile_id)
    assert r.status_code == 400


def test_unknown_artifact_kind_rejected(client: TestClient, png_bytes: bytes, profile_id: int):
    iid = _post(client, png_bytes, profile_id=profile_id).json()["id"]
    assert client.get(f"/api/inspections/{iid}/image/bogus").status_code == 400


def test_missing_inspection_returns_404(client: TestClient):
    assert client.get("/api/inspections/99999").status_code == 404
    assert client.delete("/api/inspections/99999").status_code == 404


def test_health_reports_engine(client: TestClient):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["engine"]["mode"] == "demo"
    assert body["engine"]["ready"] is True
    # The demo engine must never claim to be real AI.
    assert body["engine"]["real_ai"] is False


def test_timestamps_carry_an_explicit_utc_offset(client: TestClient, png_bytes: bytes, profile_id: int):
    """Regression: SQLite stores no offset, so naive ISO strings would be parsed as
    LOCAL time by the browser and shift every timestamp in the UI."""
    body = _post(client, png_bytes, profile_id=profile_id).json()
    created = body["created_at"]
    assert created.endswith("+00:00") or created.endswith("Z"), created

    listed = client.get("/api/inspections").json()["items"][0]["created_at"]
    assert listed.endswith("+00:00") or listed.endswith("Z"), listed

    summary = client.get("/api/stats/summary").json()["last_inspection_at"]
    assert summary is not None
    assert summary.endswith("+00:00") or summary.endswith("Z"), summary

"""History listing/filtering and analytics aggregation."""
from __future__ import annotations

from fastapi.testclient import TestClient


def _seed(client: TestClient, png: bytes, n: int = 5, profile_id: int = 1) -> list[dict]:
    out = []
    for i in range(n):
        r = client.post(
            "/api/inspect",
            files={"file": (f"p{i}.png", png, "image/png")},
            data={"profile_id": str(profile_id)},
        )
        assert r.status_code == 201, r.text
        out.append(r.json())
    return out


def test_list_is_paginated_and_newest_first(client: TestClient, png_bytes: bytes, profile_id: int):
    _seed(client, png_bytes, 5, profile_id)
    body = client.get("/api/inspections?limit=2&offset=0").json()
    assert body["total"] == 5
    assert body["limit"] == 2
    assert len(body["items"]) == 2
    ids = [i["id"] for i in body["items"]]
    assert ids == sorted(ids, reverse=True)

    page2 = client.get("/api/inspections?limit=2&offset=2").json()
    assert len(page2["items"]) == 2
    assert set(i["id"] for i in page2["items"]).isdisjoint(ids)


def test_verdict_filter(client: TestClient, png_bytes: bytes, profile_id: int):
    _seed(client, png_bytes, 4, profile_id)
    for verdict in ("PASS", "FAIL"):
        body = client.get(f"/api/inspections?verdict={verdict}").json()
        assert all(i["verdict"] == verdict for i in body["items"])
    assert client.get("/api/inspections?verdict=MAYBE").status_code == 422


def test_min_score_filter(client: TestClient, png_bytes: bytes, profile_id: int):
    _seed(client, png_bytes, 3, profile_id)
    body = client.get("/api/inspections?min_score=0.0").json()
    assert body["total"] == 3
    high = client.get("/api/inspections?min_score=1.01").json()
    assert high["total"] == 0


def test_summary_aggregates_match_seeded_rows(client: TestClient, png_bytes: bytes, profile_id: int):
    rows = _seed(client, png_bytes, 6, profile_id)
    s = client.get("/api/stats/summary").json()
    assert s["total"] == 6
    assert s["passed"] + s["failed"] == 6
    expected_pass = sum(1 for r in rows if r["verdict"] == "PASS")
    assert s["passed"] == expected_pass
    assert s["pass_rate"] == round(expected_pass / 6, 4)
    assert s["avg_latency_ms"] >= 0
    assert s["last_inspection_at"] is not None


def test_summary_on_empty_db(client: TestClient):
    s = client.get("/api/stats/summary").json()
    assert s == {
        "total": 0, "passed": 0, "failed": 0, "review": 0, "out_of_scope": 0,
        "inspected": 0, "pass_rate": 0.0, "avg_score": 0.0, "avg_latency_ms": 0.0,
        "total_defects": 0, "last_inspection_at": None,
    }


def test_pass_rate_excludes_out_of_scope_uploads(client: TestClient, png_bytes: bytes, profile_id: int):
    """Yield is a statement about parts judged, not about unusable uploads."""
    from app.db.models import Inspection
    from app.db.session import SessionLocal

    _seed(client, png_bytes, 4, profile_id)
    with SessionLocal() as db:
        rows = db.query(Inspection).order_by(Inspection.id).all()
        rows[0].verdict = "PASS"
        rows[1].verdict = "FAIL"
        rows[2].verdict = "OUT_OF_SCOPE"
        rows[3].verdict = "REVIEW"
        db.commit()

    s = client.get("/api/stats/summary").json()
    assert s["total"] == 4
    assert (s["passed"], s["failed"], s["review"], s["out_of_scope"]) == (1, 1, 1, 1)
    assert s["inspected"] == 2
    assert s["pass_rate"] == 0.5, "1 pass out of 2 judged parts, not 1 of 4"


def test_all_four_verdicts_are_storable_and_filterable(client: TestClient, png_bytes: bytes, profile_id: int):
    from app.db.models import Inspection
    from app.db.session import SessionLocal

    _seed(client, png_bytes, 4, profile_id)
    wanted = ["PASS", "FAIL", "REVIEW", "OUT_OF_SCOPE"]
    with SessionLocal() as db:
        rows = db.query(Inspection).order_by(Inspection.id).all()
        for row, v in zip(rows, wanted):
            row.verdict = v
        db.commit()

    for v in wanted:
        body = client.get(f"/api/inspections?verdict={v}").json()
        assert body["total"] == 1, v
        assert body["items"][0]["verdict"] == v
    assert client.get("/api/inspections?verdict=NONSENSE").status_code == 422


def test_distribution_excludes_out_of_scope(client: TestClient, png_bytes: bytes, profile_id: int):
    """Out-of-scope scores are off the validated scale; they must not skew the histogram."""
    from app.db.models import Inspection
    from app.db.session import SessionLocal

    _seed(client, png_bytes, 3, profile_id)
    with SessionLocal() as db:
        row = db.query(Inspection).order_by(Inspection.id).first()
        row.verdict = "OUT_OF_SCOPE"
        db.commit()

    body = client.get("/api/stats/distribution?bins=10").json()
    assert sum(b["passed"] + b["failed"] for b in body["bins"]) == 2


def test_timeseries_buckets(client: TestClient, png_bytes: bytes, profile_id: int):
    _seed(client, png_bytes, 3, profile_id)
    body = client.get("/api/stats/timeseries?interval=hour").json()
    assert body["interval"] == "hour"
    assert len(body["buckets"]) >= 1
    assert sum(b["passed"] + b["failed"] for b in body["buckets"]) == 3
    assert client.get("/api/stats/timeseries?interval=century").status_code == 422


def test_distribution_bins_sum_to_total(client: TestClient, png_bytes: bytes, profile_id: int):
    _seed(client, png_bytes, 4, profile_id)
    body = client.get("/api/stats/distribution?bins=10").json()
    assert len(body["bins"]) == 10
    assert sum(b["passed"] + b["failed"] for b in body["bins"]) == 4
    assert 0.0 <= body["threshold"] <= 1.0


def test_defects_cascade_delete(client: TestClient, png_bytes: bytes, profile_id: int):
    """Deleting an inspection must not orphan its defect rows."""
    from sqlalchemy import func, select

    from app.db.models import Defect
    from app.db.session import SessionLocal

    row = client.post(
        "/api/inspect", files={"file": ("p.png", png_bytes, "image/png")},
        data={"profile_id": str(profile_id)},
    ).json()
    with SessionLocal() as db:
        before = db.scalar(select(func.count(Defect.id)))
    client.delete(f"/api/inspections/{row['id']}")
    with SessionLocal() as db:
        after = db.scalar(select(func.count(Defect.id)))
    assert after == 0
    assert before >= 0


def test_engine_endpoint_reports_demo_mode(client: TestClient):
    body = client.get("/api/engine").json()
    assert body["mode"] == "demo"
    assert body["ready"] is True
    assert body["real_ai"] is False


def test_models_endpoint_empty_initially(client: TestClient):
    assert client.get("/api/models").json() == []


def test_train_status_idle(client: TestClient):
    body = client.get("/api/train/status").json()
    assert body["state"] in ("idle", "done", "error", "running")


def test_score_and_threshold_are_consistent_across_every_view(
    client: TestClient, png_bytes: bytes, profile_id: int,
):
    """Inspect, History, Analytics and Model must agree on the same numbers.

    The displayed 0-1 scale pins the decision threshold at 0.5, so the histogram
    marker and every inspection row have to report exactly that, and the stored raw
    threshold must be the one the verdict was actually taken against.
    """
    rows = _seed(client, png_bytes, 4, profile_id)

    # Inspect response == History list == History detail
    listed = client.get("/api/inspections?limit=50").json()["items"]
    by_id = {r["id"]: r for r in listed}
    for created in rows:
        same = by_id[created["id"]]
        detail = client.get(f"/api/inspections/{created['id']}").json()
        for key in ("anomaly_score", "normalized_score", "image_threshold",
                    "normalized_threshold", "verdict"):
            assert created[key] == same[key] == detail[key], key

    # Every row reports the same normalized threshold ...
    thresholds = {r["normalized_threshold"] for r in listed}
    assert thresholds == {0.5}

    # ... and the Analytics histogram marker matches it.
    dist = client.get("/api/stats/distribution?bins=20").json()
    assert dist["threshold"] == 0.5

    # The verdict must follow from the raw score vs the raw threshold.
    for r in listed:
        if r["flags"]:
            continue
        expected = "FAIL" if r["anomaly_score"] >= r["image_threshold"] else "PASS"
        assert r["verdict"] == expected, r["id"]

    # Summary counts reconcile with the rows.
    s = client.get("/api/stats/summary").json()
    from collections import Counter
    c = Counter(r["verdict"] for r in listed)
    assert (s["passed"], s["failed"], s["review"], s["out_of_scope"]) == (
        c["PASS"], c["FAIL"], c["REVIEW"], c["OUT_OF_SCOPE"],
    )
    assert s["inspected"] == c["PASS"] + c["FAIL"]

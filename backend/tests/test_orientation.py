"""Orientation protection: a misplaced part is a fixturing problem, not a defect."""
from __future__ import annotations

import cv2
import numpy as np
import pytest

from app.services import orientation as orient


def _bar(angle_deg: float = 0.0, size: int = 400) -> np.ndarray:
    """An elongated bright object on a dark field, at a known angle."""
    img = np.zeros((size, size, 3), dtype=np.uint8)
    cv2.ellipse(img, (size // 2, size // 2), (size // 8, size // 3),
                angle_deg, 0, 360, (210, 210, 210), -1)
    rng = np.random.default_rng(0)
    noise = rng.integers(0, 28, size=(size, size, 3), dtype=np.uint8)
    return cv2.add(img, noise)


def _disc(size: int = 400) -> np.ndarray:
    img = np.zeros((size, size, 3), dtype=np.uint8)
    cv2.circle(img, (size // 2, size // 2), size // 3, (210, 210, 210), -1)
    return img


# area/elongation match the _bar() fixture: the shape guard only lets the angle
# check speak about parts it actually recognises.
BOUNDS = orient.OrientationBounds(
    enabled=True, angle_center=0.0, tolerance_deg=10.0,
    area_frac_mean=0.132, elongation_mean=2.65, n_reference=40, source="test",
)


def test_descriptor_recovers_the_principal_axis():
    d = orient.describe(_bar(0))
    assert d.ok and d.elongation > orient.MIN_ELONGATION
    assert min(d.angle, 180 - d.angle) < 8


def test_descriptor_tracks_rotation():
    d = orient.describe(_bar(30))
    delta = orient._angular_delta(d.angle, orient.describe(_bar(0)).angle)
    assert 20 < delta < 40


def test_symmetric_part_has_no_enforceable_axis():
    """A round part has no orientation, so the check must not invent one."""
    d = orient.describe(_disc())
    assert d.elongation < orient.MIN_ELONGATION
    assert orient.check(_disc(), BOUNDS) is None


def test_aligned_part_is_not_flagged():
    assert orient.check(_bar(0), BOUNDS) is None
    assert orient.check(_bar(6), BOUNDS) is None


def test_rotated_part_is_flagged_for_review_with_a_reposition_hint():
    flag = orient.check(_bar(35), BOUNDS)
    assert flag is not None
    assert flag.code == "misaligned_product"
    assert flag.severity == "review", "misalignment is recoverable, not out of scope"
    assert "reposition" in flag.message.lower()
    assert "recapture" in flag.message.lower() or "capture again" in flag.message.lower()


def test_check_is_disabled_until_calibrated():
    assert orient.check(_bar(90), orient.OrientationBounds()) is None


def test_a_different_shaped_object_is_left_to_the_domain_gates():
    """Orientation only speaks about parts it recognises."""
    tiny = np.zeros((400, 400, 3), dtype=np.uint8)
    cv2.ellipse(tiny, (200, 200), (12, 40), 90, 0, 360, (210, 210, 210), -1)
    assert orient.check(tiny, BOUNDS) is None


def test_angular_delta_wraps_correctly():
    assert orient._angular_delta(1.0, 179.0) == pytest.approx(2.0)
    assert orient._angular_delta(90.0, 0.0) == pytest.approx(90.0)
    assert orient._angular_delta(175.0, 5.0) == pytest.approx(10.0)


def test_summarise_averages_angles_across_the_wrap_point():
    ds = [orient.Descriptor(179.0, 0.26, 2.6, True),
          orient.Descriptor(1.0, 0.26, 2.6, True)]
    s = orient.summarise(ds)
    assert min(s["angle_center"], 180 - s["angle_center"]) < 5


def test_bounds_round_trip_through_json_payload():
    d = BOUNDS.as_dict()
    again = orient.OrientationBounds.from_payload(d)
    assert again.enabled and again.tolerance_deg == 10.0
    assert orient.OrientationBounds.from_payload(None).enabled is False
    assert orient.OrientationBounds.from_payload({"junk": 1}).enabled is False


def test_blank_frame_yields_no_descriptor():
    assert orient.describe(np.zeros((400, 400, 3), dtype=np.uint8)).ok is False

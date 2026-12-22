"""Four-state verdict logic and out-of-scope detection."""
from __future__ import annotations

import numpy as np
import pytest

from app.services.calibration import domain_bounds
from app.services.imaging import Flag
from app.services.verdict import (
    FAIL, OUT_OF_SCOPE, PASS, REVIEW, DomainCalibration, decide, is_actionable_defect,
)

# Bounds resembling the real trained model: threshold 10.3, defects up to ~26% area.
CAL = DomainCalibration(
    image_threshold=10.32,
    review_low=10.10,
    review_high=10.70,
    ood_score_threshold=32.26,
    ood_area_threshold=0.475,
)


def test_normal_product_passes():
    v, flags = decide(score=8.6, area_ratio=0.0, cal=CAL)
    assert v == PASS
    assert flags == []


def test_defective_product_fails():
    v, flags = decide(score=23.6, area_ratio=0.22, cal=CAL)
    assert v == FAIL
    assert flags == []
    assert is_actionable_defect(v)


def test_borderline_score_goes_to_review():
    v, flags = decide(score=10.4, area_ratio=0.01, cal=CAL)
    assert v == REVIEW
    assert [f.code for f in flags] == ["uncertain_score"]
    assert not is_actionable_defect(v)


def test_whole_frame_anomaly_is_out_of_scope_not_fail():
    """The reported Bisleri case: score inside the defect range, but 99.75% area."""
    v, flags = decide(score=25.95, area_ratio=0.9975, cal=CAL)
    assert v == OUT_OF_SCOPE
    assert "anomaly_covers_frame" in [f.code for f in flags]
    assert not is_actionable_defect(v)


def test_score_beyond_validated_range_is_out_of_scope():
    v, flags = decide(score=37.71, area_ratio=0.9975, cal=CAL)
    assert v == OUT_OF_SCOPE
    codes = [f.code for f in flags]
    assert "score_beyond_validated_range" in codes


def test_area_gate_catches_what_the_score_gate_misses():
    """Score 25.95 is a plausible defect score; only the area gate rejects it."""
    assert 25.95 < CAL.ood_score_threshold          # score gate would NOT fire
    v, _ = decide(score=25.95, area_ratio=0.83, cal=CAL)
    assert v == OUT_OF_SCOPE


def test_large_but_plausible_defect_still_fails():
    """A 26% defect is within the validated range and must stay an actionable FAIL."""
    v, flags = decide(score=28.0, area_ratio=0.264, cal=CAL)
    assert v == FAIL
    assert flags == []


def test_blocking_image_flag_forces_out_of_scope():
    bad = [Flag("insufficient_detail", "too little detail", "blocking")]
    v, flags = decide(score=8.0, area_ratio=0.0, cal=CAL, image_flags=bad)
    assert v == OUT_OF_SCOPE
    assert flags[0].code == "insufficient_detail"


def test_all_reasons_are_reported_not_just_the_first():
    """An operator needs every reason the image was rejected."""
    bad = [Flag("insufficient_detail", "too little detail", "blocking")]
    v, flags = decide(score=40.0, area_ratio=0.99, cal=CAL, image_flags=bad)
    assert v == OUT_OF_SCOPE
    codes = {f.code for f in flags}
    assert codes == {"insufficient_detail", "anomaly_covers_frame",
                     "score_beyond_validated_range"}


def test_warning_flag_does_not_block():
    warn = [Flag("aspect_ratio_cropped", "cropped", "warning")]
    v, flags = decide(score=8.0, area_ratio=0.0, cal=CAL, image_flags=warn)
    assert v == PASS
    assert [f.code for f in flags] == ["aspect_ratio_cropped"]


# --- calibration of the bounds themselves -----------------------------------
def test_domain_bounds_derived_from_validation_not_hardcoded():
    rng = np.random.default_rng(0)
    normals = rng.uniform(8.0, 10.2, 10)
    anoms = rng.uniform(11.0, 25.8, 31)
    scores = np.concatenate([normals, anoms])
    labels = np.concatenate([np.zeros(10, int), np.ones(31, int)])
    areas = np.concatenate([np.zeros(10), rng.uniform(0.02, 0.26, 31)])

    b = domain_bounds(scores, labels, areas, image_threshold=10.5)
    assert b.separable is True
    assert b.review_low <= 10.5 <= b.review_high
    # Gate sits above the worst thing validation ever showed.
    assert b.ood_score_threshold > scores.max()
    assert b.ood_area_threshold > areas.max()
    # ... but is not so loose that a 99% frame slips through.
    assert b.ood_area_threshold < 0.9


def test_domain_bounds_handle_overlapping_classes():
    scores = np.array([8.0, 9.0, 11.0, 10.5, 12.0, 9.5])
    labels = np.array([0, 0, 0, 1, 1, 1])
    areas = np.array([0.0, 0.0, 0.0, 0.1, 0.2, 0.05])
    b = domain_bounds(scores, labels, areas, image_threshold=10.2)
    assert b.separable is False
    assert b.review_low <= 10.2 <= b.review_high


def test_review_band_cannot_swallow_the_scale():
    scores = np.concatenate([np.full(5, 1.0), np.full(5, 100.0)])
    labels = np.concatenate([np.zeros(5, int), np.ones(5, int)])
    areas = np.zeros(10)
    b = domain_bounds(scores, labels, areas, image_threshold=50.0)
    assert (b.review_high - b.review_low) <= 0.15 * (100.0 - 1.0) + 1e-6


def test_area_gate_has_a_sane_floor_when_defects_are_tiny():
    scores = np.array([8.0, 9.0, 20.0, 21.0])
    labels = np.array([0, 0, 1, 1])
    areas = np.array([0.0, 0.0, 0.001, 0.002])  # minuscule defects
    b = domain_bounds(scores, labels, areas, image_threshold=10.0)
    assert b.ood_area_threshold >= 0.35, "must not flag a 1% anomaly as out-of-scope"


@pytest.mark.parametrize("verdict,actionable", [
    (PASS, False), (FAIL, True), (REVIEW, False), (OUT_OF_SCOPE, False),
])
def test_only_fail_asserts_a_defect(verdict, actionable):
    assert is_actionable_defect(verdict) is actionable


# --- orientation: misaligned is REVIEW, not OUT_OF_SCOPE --------------------
def test_misaligned_part_is_review_not_out_of_scope():
    """A recognisable part placed wrong is a fixturing problem, not an unknown product."""
    flag = Flag("misaligned_product", "rotated 30 degrees", "review")
    v, flags = decide(score=22.0, area_ratio=0.30, cal=CAL, image_flags=[flag])
    assert v == REVIEW
    assert "misaligned_product" in [f.code for f in flags]


def test_misalignment_outranks_the_whole_frame_gate():
    """Rotation also trips the area gate; the useful answer is 'reposition'."""
    flag = Flag("misaligned_product", "rotated 90 degrees", "review")
    v, flags = decide(score=22.0, area_ratio=0.99, cal=CAL, image_flags=[flag])
    assert v == REVIEW, "a known part placed wrong must not be called unsupported"
    codes = [f.code for f in flags]
    assert "misaligned_product" in codes
    assert "anomaly_covers_frame" in codes, "the other reason is still reported"


def test_unusable_image_still_outranks_misalignment():
    flags_in = [Flag("insufficient_detail", "too dark", "blocking"),
                Flag("misaligned_product", "rotated", "review")]
    v, _ = decide(score=8.0, area_ratio=0.0, cal=CAL, image_flags=flags_in)
    assert v == OUT_OF_SCOPE


def test_misalignment_does_not_mask_a_clean_pass():
    v, flags = decide(score=8.6, area_ratio=0.0, cal=CAL, image_flags=[])
    assert v == PASS and flags == []

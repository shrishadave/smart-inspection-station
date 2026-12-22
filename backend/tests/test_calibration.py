"""Threshold calibration must be correct and must never peek at test data."""
from __future__ import annotations

import numpy as np
import pytest

from app.services import calibration as cal


def test_f1_optimal_threshold_separates_cleanly():
    scores = np.array([0.1, 0.15, 0.2, 0.8, 0.85, 0.9])
    labels = np.array([0, 0, 0, 1, 1, 1])
    fit = cal.f1_optimal_threshold(scores, labels)
    assert fit.method == "f1_optimal"
    assert fit.f1 == pytest.approx(1.0)
    assert 0.2 < fit.threshold <= 0.8
    assert (fit.support_pos, fit.support_neg) == (3, 3)


def test_threshold_lands_between_classes_for_overlapping_scores():
    scores = np.array([0.1, 0.4, 0.45, 0.5, 0.55, 0.9])
    labels = np.array([0, 0, 1, 0, 1, 1])
    fit = cal.f1_optimal_threshold(scores, labels)
    pred = scores >= fit.threshold
    # Must do better than calling everything anomalous.
    assert pred.sum() < len(scores)
    assert fit.f1 > 0.5


def test_normal_only_validation_falls_back_to_percentile():
    """With no anomalous validation samples an F1 sweep is impossible."""
    scores = np.linspace(0.0, 0.2, 50)
    labels = np.zeros(50, dtype=int)
    fit = cal.f1_optimal_threshold(scores, labels)
    assert fit.method == "normal_percentile"
    assert fit.threshold > scores.max() * 0.9
    assert fit.support_pos == 0


def test_pixel_threshold_is_calibrated_from_masks():
    rng = np.random.default_rng(0)
    amaps, masks = [], []
    for _ in range(4):
        amap = rng.uniform(0.0, 0.3, size=(64, 64)).astype(np.float32)
        mask = np.zeros((64, 64), dtype=np.uint8)
        amap[20:40, 20:40] = rng.uniform(0.7, 1.0, size=(20, 20))
        mask[20:40, 20:40] = 255
        amaps.append(amap)
        masks.append(mask)

    fit = cal.pixel_threshold_from_masks(amaps, masks)
    assert fit.method == "f1_optimal"
    assert 0.3 < fit.threshold < 0.75
    assert fit.f1 > 0.9


def test_pixel_calibration_is_independent_of_image_calibration():
    """The two thresholds are fitted separately and need not coincide."""
    img_fit = cal.f1_optimal_threshold(
        np.array([0.2, 0.25, 6.0, 6.5]), np.array([0, 0, 1, 1]),
    )
    amap = np.zeros((32, 32), dtype=np.float32)
    amap[8:16, 8:16] = 0.8
    mask = np.zeros((32, 32), dtype=np.uint8)
    mask[8:16, 8:16] = 255
    px_fit = cal.pixel_threshold_from_masks([amap], [mask])
    assert img_fit.threshold > 1.0       # image scores live on a different scale
    assert px_fit.threshold < 1.0


def test_auroc_matches_known_values():
    assert cal.auroc(np.array([0.1, 0.2, 0.8, 0.9]), np.array([0, 0, 1, 1])) == pytest.approx(1.0)
    assert cal.auroc(np.array([0.9, 0.8, 0.2, 0.1]), np.array([0, 0, 1, 1])) == pytest.approx(0.0)
    assert cal.auroc(np.array([0.5, 0.5, 0.5, 0.5]), np.array([0, 0, 1, 1])) == pytest.approx(0.5)
    assert cal.auroc(np.array([0.1, 0.2]), np.array([0, 0])) == 0.0  # degenerate


def test_metrics_at_fixed_threshold_counts_confusion_matrix():
    scores = np.array([0.1, 0.6, 0.7, 0.2])
    labels = np.array([0, 1, 1, 1])
    m = cal.image_metrics_at(scores, labels, threshold=0.5)
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (2, 0, 1, 1)
    # image_metrics_at intentionally rounds to 4 dp for reporting.
    assert m["precision"] == pytest.approx(1.0)
    assert m["recall"] == pytest.approx(2 / 3, abs=5e-5)
    assert m["f1"] == pytest.approx(0.8, abs=5e-5)


# --- score presentation -----------------------------------------------------
def test_normalize_pins_threshold_to_midpoint():
    from app.services.pipeline import _normalize

    lo, thr, hi = 8.0, 10.0, 26.0
    assert _normalize(thr, thr, lo, hi) == pytest.approx(0.5)
    assert _normalize(lo, thr, lo, hi) == pytest.approx(0.0)
    assert _normalize(hi, thr, lo, hi) == pytest.approx(1.0)
    # Passing parts stay strictly below 0.5; failing parts strictly above.
    assert _normalize(9.0, thr, lo, hi) < 0.5
    assert _normalize(11.0, thr, lo, hi) > 0.5


def test_normalize_is_monotonic_and_clamped():
    from app.services.pipeline import _normalize

    lo, thr, hi = 8.0, 10.0, 26.0
    xs = [0.0, 8.0, 8.5, 9.9, 10.0, 10.1, 20.0, 26.0, 99.0]
    ys = [_normalize(x, thr, lo, hi) for x in xs]
    assert ys == sorted(ys), "normalization must never reorder two parts"
    assert all(0.0 <= y <= 1.0 for y in ys)


def test_normalize_survives_degenerate_ranges():
    from app.services.pipeline import _normalize

    # threshold outside the observed range, and a zero-width range
    assert 0.0 <= _normalize(5.0, 10.0, 12.0, 12.0) <= 1.0
    assert _normalize(10.0, 10.0, 10.0, 10.0) == pytest.approx(0.5)

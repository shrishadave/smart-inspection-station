"""Reported metrics must describe the policy the station actually deploys."""
from __future__ import annotations

import numpy as np
import pytest

from app.services.evaluation import METHODOLOGY, auroc_with_ci, policy_metrics


def test_auroc_reports_sample_counts_and_an_interval():
    r = auroc_with_ci(np.array([1, 2, 3, 8, 9, 10.0]), np.array([0, 0, 0, 1, 1, 1]))
    assert r.auroc == 1.0
    assert (r.n, r.n_positive, r.n_negative) == (6, 3, 3)
    assert r.ci_low <= r.auroc <= r.ci_high


def test_small_samples_get_an_honestly_wide_interval():
    """21 images cannot support a confident AUROC, and the interval must say so."""
    small = auroc_with_ci(np.array([1, 2, 9, 3, 8, 10.0]), np.array([0, 0, 0, 1, 1, 1]))
    rng = np.random.default_rng(0)
    big_s = np.concatenate([rng.normal(0, 1, 300), rng.normal(2, 1, 300)])
    big_l = np.concatenate([np.zeros(300, int), np.ones(300, int)])
    big = auroc_with_ci(big_s, big_l)
    assert (small.ci_high - small.ci_low) > (big.ci_high - big.ci_low)


def test_auroc_interval_stays_inside_zero_one():
    r = auroc_with_ci(np.array([1, 2, 3, 4.0]), np.array([0, 0, 1, 1]))
    assert 0.0 <= r.ci_low <= r.ci_high <= 1.0


def test_degenerate_labels_do_not_explode():
    r = auroc_with_ci(np.array([1, 2, 3.0]), np.array([0, 0, 0]))
    assert r.auroc == 0.0 and r.n_positive == 0


# --- the four-state policy ---------------------------------------------------
SCORES = np.array([1.0, 2.0, 6.0, 7.0, 9.0, 10.0])
LABELS = np.array([0, 0, 0, 1, 1, 1])
VERDICTS = ["PASS", "PASS", "REVIEW", "REVIEW", "FAIL", "FAIL"]


def test_coverage_and_review_rate_are_reported_separately():
    m = policy_metrics(SCORES, LABELS, VERDICTS, image_threshold=5.0)
    assert m.n == 6
    assert m.decided == 4 and m.review == 2
    assert m.coverage == pytest.approx(4 / 6, abs=1e-4)
    assert m.review_rate == pytest.approx(2 / 6, abs=1e-4)


def test_metrics_on_decided_exclude_review():
    m = policy_metrics(SCORES, LABELS, VERDICTS, image_threshold=5.0)
    # decided = 2 PASS (both normal) + 2 FAIL (both defective)
    assert (m.tp, m.fp, m.fn, m.tn) == (2, 0, 0, 2)
    assert m.precision == 1.0 and m.recall == 1.0 and m.f1 == 1.0
    assert m.accuracy_on_decided == 1.0


def test_coverage_adjusted_metrics_count_review_as_an_error():
    """Abstention must not be allowed to flatter the headline number for free."""
    m = policy_metrics(SCORES, LABELS, VERDICTS, image_threshold=5.0)
    assert m.adjusted_f1 < m.f1
    # one abstained normal becomes a false alarm, one abstained defect a miss
    assert m.adjusted_precision == pytest.approx(2 / 3, abs=1e-3)
    assert m.adjusted_recall == pytest.approx(2 / 3, abs=1e-3)


def test_binary_rule_is_reported_but_is_not_the_deployed_one():
    m = policy_metrics(SCORES, LABELS, VERDICTS, image_threshold=5.0)
    # binary at 5.0 calls the 6.0 normal a defect; the deployed rule abstained on it
    assert m.binary_f1 != m.f1
    assert m.binary_accuracy == pytest.approx(5 / 6, abs=1e-4)


def test_out_of_scope_is_excluded_from_coverage_and_adjusted_as_an_error():
    verdicts = ["PASS", "OUT_OF_SCOPE", "REVIEW", "FAIL", "FAIL", "FAIL"]
    m = policy_metrics(SCORES, LABELS, verdicts, image_threshold=5.0)
    assert m.out_of_scope == 1
    assert m.decided == 4
    assert m.coverage == pytest.approx(4 / 6, abs=1e-4)
    assert m.adjusted_f1 <= m.f1


def test_methodology_is_carried_with_the_numbers():
    m = policy_metrics(SCORES, LABELS, VERDICTS, image_threshold=5.0)
    assert m.methodology == METHODOLOGY
    assert "not the deployed policy" in m.methodology
    assert "coverage" in m.methodology


def test_perfect_policy_scores_perfectly():
    v = ["PASS", "PASS", "PASS", "FAIL", "FAIL", "FAIL"]
    m = policy_metrics(SCORES, LABELS, v, image_threshold=5.0)
    assert m.coverage == 1.0 and m.review_rate == 0.0
    assert m.f1 == 1.0 and m.adjusted_f1 == 1.0


def test_empty_input_is_safe():
    m = policy_metrics(np.array([]), np.array([]), [], image_threshold=1.0)
    assert m.n == 0 and m.coverage == 0.0

"""Evaluation that reports the policy the station actually deploys.

Two things go wrong when a four-state system is scored with a two-state metric:

  * The headline F1 describes ``score >= image_threshold``, a binary rule the product
    never runs - the deployed rule abstains inside the REVIEW band and only calls FAIL
    above it. The two can differ.
  * Abstaining always flatters precision and recall, because the hard cases are the
    ones removed. Reporting them without the coverage they were bought with is
    misleading.

So every figure here is reported alongside **coverage** and the **REVIEW rate**, and a
coverage-adjusted variant counts every abstention as an error - the pessimistic floor.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

Z_95 = 1.959963984540054

METHODOLOGY = (
    "Scores are raw PatchCore distances. The deployed rule is: OUT_OF_SCOPE if an "
    "image-condition or domain gate fires; REVIEW if review_low <= score <= "
    "review_high; FAIL if score > review_high; PASS otherwise. "
    "'decided' = PASS + FAIL only. Precision/recall/F1 on decided treat a defect as "
    "the positive class and exclude REVIEW, so they must be read together with "
    "coverage. Coverage-adjusted figures count every REVIEW as an error (a missed "
    "defect or a false alarm), giving a worst-case floor. 'Binary at threshold' is "
    "the legacy two-state rule (score >= image_threshold), kept only for comparison "
    "with published PatchCore numbers; it is not the deployed policy. AUROC is "
    "threshold-free, computed on all scored images, with a Hanley-McNeil 95% "
    "confidence interval."
)


@dataclass
class AurocResult:
    auroc: float
    n: int
    n_positive: int
    n_negative: int
    se: float
    ci_low: float
    ci_high: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def auroc_with_ci(scores: np.ndarray, labels: np.ndarray) -> AurocResult:
    """Rank-based AUROC with a Hanley-McNeil standard error.

    The interval matters here: on 21 images a point estimate alone invites far more
    confidence than the data supports.
    """
    from app.services.calibration import auroc as _auroc

    scores = np.asarray(scores, dtype=np.float64).reshape(-1)
    labels = np.asarray(labels, dtype=np.int32).reshape(-1)
    n_pos = int((labels == 1).sum())
    n_neg = int((labels == 0).sum())
    a = float(_auroc(scores, labels))

    if n_pos == 0 or n_neg == 0:
        return AurocResult(a, len(scores), n_pos, n_neg, 0.0, 0.0, 0.0)

    q1 = a / (2.0 - a) if a < 1.0 else 1.0
    q2 = (2.0 * a * a) / (1.0 + a) if a > 0.0 else 0.0
    var = (a * (1 - a) + (n_pos - 1) * (q1 - a * a) + (n_neg - 1) * (q2 - a * a)) / (
        n_pos * n_neg
    )
    se = math.sqrt(max(var, 0.0))
    return AurocResult(
        auroc=round(a, 4), n=len(scores), n_positive=n_pos, n_negative=n_neg,
        se=round(se, 4),
        ci_low=round(max(0.0, a - Z_95 * se), 4),
        ci_high=round(min(1.0, a + Z_95 * se), 4),
    )


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return round(p, 4), round(r, 4), round(f, 4)


@dataclass
class PolicyMetrics:
    """Everything needed to judge the deployed policy honestly."""

    n: int = 0
    decided: int = 0
    review: int = 0
    out_of_scope: int = 0
    coverage: float = 0.0
    review_rate: float = 0.0
    out_of_scope_rate: float = 0.0

    tp: int = 0
    fp: int = 0
    fn: int = 0
    tn: int = 0
    accuracy_on_decided: float = 0.0
    precision: float = 0.0
    recall: float = 0.0
    f1: float = 0.0

    # REVIEW counted as an error: an abstained defect is a miss, an abstained
    # normal is a false alarm.
    adjusted_precision: float = 0.0
    adjusted_recall: float = 0.0
    adjusted_f1: float = 0.0

    # Legacy two-state rule, for comparison only.
    binary_precision: float = 0.0
    binary_recall: float = 0.0
    binary_f1: float = 0.0
    binary_accuracy: float = 0.0

    auroc: dict[str, Any] = field(default_factory=dict)
    methodology: str = METHODOLOGY

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def policy_metrics(
    scores: np.ndarray,
    labels: np.ndarray,
    verdicts: list[str],
    image_threshold: float,
) -> PolicyMetrics:
    """Score a split under the deployed four-state policy.

    ``verdicts`` are the verdicts the station actually produced for these images, so
    the metric cannot drift away from the shipped decision logic.
    """
    scores = np.asarray(scores, dtype=np.float64).reshape(-1)
    labels = np.asarray(labels, dtype=np.int32).reshape(-1)
    n = len(scores)
    if n == 0:
        return PolicyMetrics()

    m = PolicyMetrics(n=n)
    m.review = sum(1 for v in verdicts if v == "REVIEW")
    m.out_of_scope = sum(1 for v in verdicts if v == "OUT_OF_SCOPE")
    m.decided = sum(1 for v in verdicts if v in ("PASS", "FAIL"))
    m.coverage = round(m.decided / n, 4)
    m.review_rate = round(m.review / n, 4)
    m.out_of_scope_rate = round(m.out_of_scope / n, 4)

    for y, v in zip(labels, verdicts, strict=False):
        if v == "FAIL":
            m.tp += int(y == 1)
            m.fp += int(y == 0)
        elif v == "PASS":
            m.fn += int(y == 1)
            m.tn += int(y == 0)
    m.accuracy_on_decided = round((m.tp + m.tn) / m.decided, 4) if m.decided else 0.0
    m.precision, m.recall, m.f1 = _prf(m.tp, m.fp, m.fn)

    abstained_pos = sum(1 for y, v in zip(labels, verdicts, strict=False)
                        if v in ("REVIEW", "OUT_OF_SCOPE") and y == 1)
    abstained_neg = sum(1 for y, v in zip(labels, verdicts, strict=False)
                        if v in ("REVIEW", "OUT_OF_SCOPE") and y == 0)
    m.adjusted_precision, m.adjusted_recall, m.adjusted_f1 = _prf(
        m.tp, m.fp + abstained_neg, m.fn + abstained_pos,
    )

    pred = scores >= float(image_threshold)
    btp = int(((pred) & (labels == 1)).sum())
    bfp = int(((pred) & (labels == 0)).sum())
    bfn = int(((~pred) & (labels == 1)).sum())
    btn = int(((~pred) & (labels == 0)).sum())
    m.binary_precision, m.binary_recall, m.binary_f1 = _prf(btp, bfp, bfn)
    m.binary_accuracy = round((btp + btn) / n, 4)

    m.auroc = auroc_with_ci(scores, labels).as_dict()
    return m

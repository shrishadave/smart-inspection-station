"""Threshold calibration.

Image-level and pixel-level thresholds are calibrated INDEPENDENTLY, and only ever
from the VALIDATION split. The test split is never touched here - it exists purely
to produce the honest metrics reported on the Model screen.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class ThresholdFit:
    threshold: float
    f1: float
    precision: float
    recall: float
    method: str  # "f1_optimal" | "normal_percentile"
    support_pos: int
    support_neg: int


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return precision, recall, f1


def f1_optimal_threshold(scores: np.ndarray, labels: np.ndarray) -> ThresholdFit:
    """Sweep candidate thresholds and keep the one maximising F1.

    ``labels``: 1 = anomalous, 0 = normal.
    """
    scores = np.asarray(scores, dtype=np.float64).reshape(-1)
    labels = np.asarray(labels, dtype=np.int32).reshape(-1)
    pos, neg = int((labels == 1).sum()), int((labels == 0).sum())

    if pos == 0:
        # No anomalous validation samples: fall back to a margin above normal scores.
        thr = float(np.percentile(scores, 99.0)) * 1.1 if scores.size else 0.5
        return ThresholdFit(thr, 0.0, 0.0, 0.0, "normal_percentile", pos, neg)

    order = np.argsort(-scores)
    s_sorted, l_sorted = scores[order], labels[order]
    tp = np.cumsum(l_sorted == 1)
    fp = np.cumsum(l_sorted == 0)
    fn = pos - tp
    precision = np.divide(tp, tp + fp, out=np.zeros_like(tp, dtype=float), where=(tp + fp) > 0)
    recall = tp / pos
    denom = precision + recall
    f1 = np.divide(2 * precision * recall, denom,
                   out=np.zeros_like(denom, dtype=float), where=denom > 0)
    best = int(np.argmax(f1))

    # Place the threshold midway between this score and the next distinct one.
    thr = float(s_sorted[best])
    if best + 1 < s_sorted.size and s_sorted[best + 1] < thr:
        thr = (thr + float(s_sorted[best + 1])) / 2.0

    return ThresholdFit(
        threshold=thr,
        f1=round(float(f1[best]), 4),
        precision=round(float(precision[best]), 4),
        recall=round(float(recall[best]), 4),
        method="f1_optimal",
        support_pos=pos,
        support_neg=neg,
    )


def pixel_threshold_from_masks(
    amaps: list[np.ndarray], masks: list[np.ndarray], max_pixels: int = 2_000_000,
    rng_seed: int = 42,
) -> ThresholdFit:
    """Calibrate the PIXEL threshold from validation anomaly maps + ground-truth masks.

    Pixels are subsampled (memory is tight: 8 GB box) with a fixed seed so the result
    is reproducible.
    """
    flat_scores: list[np.ndarray] = []
    flat_labels: list[np.ndarray] = []
    for amap, mask in zip(amaps, masks, strict=False):
        a = np.asarray(amap, dtype=np.float32).reshape(-1)
        m = (np.asarray(mask) > 0).astype(np.int32).reshape(-1)
        if a.size != m.size:
            continue
        flat_scores.append(a)
        flat_labels.append(m)
    if not flat_scores:
        return ThresholdFit(0.5, 0.0, 0.0, 0.0, "normal_percentile", 0, 0)

    s = np.concatenate(flat_scores)
    l = np.concatenate(flat_labels)
    if s.size > max_pixels:
        rng = np.random.default_rng(rng_seed)
        idx = rng.choice(s.size, size=max_pixels, replace=False)
        s, l = s[idx], l[idx]
    return f1_optimal_threshold(s, l)


def image_metrics_at(scores: np.ndarray, labels: np.ndarray, threshold: float) -> dict[str, float]:
    """Report metrics for a FIXED threshold (used for honest test-split reporting)."""
    scores = np.asarray(scores, dtype=np.float64).reshape(-1)
    labels = np.asarray(labels, dtype=np.int32).reshape(-1)
    pred = (scores >= threshold).astype(np.int32)
    tp = int(((pred == 1) & (labels == 1)).sum())
    fp = int(((pred == 1) & (labels == 0)).sum())
    fn = int(((pred == 0) & (labels == 1)).sum())
    tn = int(((pred == 0) & (labels == 0)).sum())
    precision, recall, f1 = _prf(tp, fp, fn)
    total = tp + fp + fn + tn
    return {
        "threshold": round(float(threshold), 6),
        "accuracy": round((tp + tn) / total, 4) if total else 0.0,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "auroc": round(auroc(scores, labels), 4),
    }


def auroc(scores: np.ndarray, labels: np.ndarray) -> float:
    """Rank-based AUROC (ties averaged). Returns 0.0 if a class is missing."""
    scores = np.asarray(scores, dtype=np.float64).reshape(-1)
    labels = np.asarray(labels, dtype=np.int32).reshape(-1)
    pos, neg = int((labels == 1).sum()), int((labels == 0).sum())
    if pos == 0 or neg == 0:
        return 0.0
    order = np.argsort(scores)
    ranks = np.empty(scores.size, dtype=np.float64)
    ranks[order] = np.arange(1, scores.size + 1)
    # average ranks across ties
    s_sorted = scores[order]
    i = 0
    while i < s_sorted.size:
        j = i
        while j + 1 < s_sorted.size and s_sorted[j + 1] == s_sorted[i]:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = (i + 1 + j + 1) / 2.0
        i = j + 1
    return float((ranks[labels == 1].sum() - pos * (pos + 1) / 2.0) / (pos * neg))


# ---------------------------------------------------------------------------
# Domain bounds (REVIEW band + out-of-scope gates)
# ---------------------------------------------------------------------------
@dataclass
class DomainBounds:
    review_low: float
    review_high: float
    ood_score_threshold: float
    ood_area_threshold: float
    max_normal_score: float
    min_anomalous_score: float
    max_anomalous_area: float
    separable: bool


# Multipliers applied to what validation actually showed. They are margins over
# measured data, not tuned to make any particular image pass or fail.
OOD_SCORE_MARGIN = 1.25   # beyond the worst validation score by 25%
OOD_AREA_MARGIN = 1.8     # beyond the largest validation defect by 80%
OOD_AREA_FLOOR = 0.35     # never call <35% of a frame "whole-frame anomalous"
OOD_AREA_CEILING = 0.80
REVIEW_BAND_MAX_FRACTION = 0.15  # band never swallows >15% of the score range


def domain_bounds(
    scores: np.ndarray, labels: np.ndarray, area_ratios: np.ndarray,
    image_threshold: float,
) -> DomainBounds:
    """Derive the REVIEW band and the out-of-scope gates from VALIDATION data only.

    REVIEW band
        The score interval where validation gives no clean answer. If the classes
        separate, that is the empty gap between the highest normal and the lowest
        anomalous score; if they overlap, it is the overlap itself. Either way it is
        measured, and it always contains the decision threshold.

    Out-of-scope gates
        A margin beyond the most extreme thing validation ever showed - the largest
        genuine defect area and the highest genuine score.
    """
    scores = np.asarray(scores, dtype=np.float64).reshape(-1)
    labels = np.asarray(labels, dtype=np.int32).reshape(-1)
    areas = np.asarray(area_ratios, dtype=np.float64).reshape(-1)

    norm = scores[labels == 0]
    anom = scores[labels == 1]
    max_norm = float(norm.max()) if norm.size else float(image_threshold)
    min_anom = float(anom.min()) if anom.size else float(image_threshold)

    separable = min_anom > max_norm
    low, high = (max_norm, min_anom) if separable else (min_anom, max_norm)
    # The band must bracket the threshold, and must not swallow the whole scale.
    low = min(low, image_threshold)
    high = max(high, image_threshold)
    span = float(scores.max() - scores.min()) if scores.size else 1.0
    cap = max(span * REVIEW_BAND_MAX_FRACTION, 1e-6)
    if high - low > cap:
        half = cap / 2.0
        low, high = image_threshold - half, image_threshold + half

    anom_areas = areas[labels == 1] if areas.size == labels.size else areas
    max_anom_area = float(anom_areas.max()) if anom_areas.size else 0.0
    ood_area = float(np.clip(max_anom_area * OOD_AREA_MARGIN,
                             OOD_AREA_FLOOR, OOD_AREA_CEILING))
    ood_score = float(scores.max() * OOD_SCORE_MARGIN) if scores.size else float("inf")

    return DomainBounds(
        review_low=round(low, 6),
        review_high=round(high, 6),
        ood_score_threshold=round(ood_score, 6),
        ood_area_threshold=round(ood_area, 6),
        max_normal_score=round(max_norm, 6),
        min_anomalous_score=round(min_anom, 6),
        max_anomalous_area=round(max_anom_area, 6),
        separable=bool(separable),
    )

"""Four-state inspection outcome.

    PASS          normal product
    FAIL          defect detected
    REVIEW        uncertain: the score falls where validation cannot separate the
                  classes, or the part is recognisable but misaligned
    OUT_OF_SCOPE  the image is not something this model is validated to judge

Why OUT_OF_SCOPE exists
-----------------------
PatchCore answers exactly one question: "how far is this from the normal images I
memorised?". A photo of a different product is enormously far away, so the honest
model output is a huge score - but reporting that as "FAIL: 99.75% defective" is the
wrong answer to the operator's question. It implies a defective bottle of the kind we
inspect, when the truth is we were shown something else entirely.

The discriminator is **how much of the frame is anomalous**, not the score. Measured on
this model: genuine MVTec defects cover at most ~26% of the frame, while out-of-domain
photographs came back at 83-100%. Score alone is not enough - one external bottle
scored 25.95, inside the genuine-defect range (10.6-28.3) - but its anomaly covered
83% of the frame, which no real defect does. A defect is local; a domain mismatch is
global.

Every threshold here is derived from the validation split at training time
(``DomainCalibration``), never hand-picked, and never used to force a PASS.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.imaging import Flag

PASS = "PASS"
FAIL = "FAIL"
REVIEW = "REVIEW"
OUT_OF_SCOPE = "OUT_OF_SCOPE"
VERDICTS = (PASS, FAIL, REVIEW, OUT_OF_SCOPE)


@dataclass(frozen=True)
class DomainCalibration:
    """Decision bounds, all fitted on the validation split during training."""

    image_threshold: float
    review_low: float
    review_high: float
    ood_score_threshold: float
    ood_area_threshold: float

    @classmethod
    def from_payload(cls, p: dict[str, Any]) -> "DomainCalibration":
        thr = float(p["image_threshold"])
        return cls(
            image_threshold=thr,
            review_low=float(p.get("review_low") or thr),
            review_high=float(p.get("review_high") or thr),
            ood_score_threshold=float(p.get("ood_score_threshold") or float("inf")),
            ood_area_threshold=float(p.get("ood_area_threshold") or 1.01),
        )


def decide(
    score: float,
    area_ratio: float,
    cal: DomainCalibration,
    image_flags: list[Flag] | None = None,
) -> tuple[str, list[Flag]]:
    """Return (verdict, flags). Flags explain anything other than a plain PASS/FAIL.

    Every applicable reason is collected - an operator acting on a rejected image
    wants the whole picture - but the verdict follows a fixed precedence:

        1. the image itself is unusable            -> OUT_OF_SCOPE
        2. a recognisable part is misaligned       -> REVIEW   (recoverable)
        3. the image is outside the validated domain -> OUT_OF_SCOPE
        4. the score is in the uncertainty band    -> REVIEW
        5. otherwise                               -> PASS / FAIL

    Misalignment outranks the domain gates deliberately: a rotated part also lights
    up the whole-frame anomaly gate, and "reposition the part" is a far more useful
    answer to the operator than "unsupported image".
    """
    flags: list[Flag] = list(image_flags or [])
    unusable = any(f.severity == "blocking" for f in flags)
    misaligned = any(f.severity == "review" for f in flags)

    ood: list[Flag] = []
    if area_ratio >= cal.ood_area_threshold:
        ood.append(Flag(
            "anomaly_covers_frame",
            f"{area_ratio * 100:.1f}% of the frame reads as anomalous (validated "
            f"defects stay below {cal.ood_area_threshold * 100:.0f}%). A defect is "
            "localised; a whole-frame anomaly means this is not the product this "
            "model was trained on, or it was imaged very differently.",
            "blocking",
        ))
    if score >= cal.ood_score_threshold:
        ood.append(Flag(
            "score_beyond_validated_range",
            f"Anomaly score {score:.2f} exceeds the validated range "
            f"(>= {cal.ood_score_threshold:.2f}). Nothing seen during calibration "
            "scored this high, so the result cannot be trusted as a defect call.",
            "blocking",
        ))
    flags.extend(ood)

    if unusable:
        return OUT_OF_SCOPE, flags
    if misaligned:
        return REVIEW, flags
    if ood:
        return OUT_OF_SCOPE, flags

    if cal.review_low <= score <= cal.review_high and cal.review_high > cal.review_low:
        flags.append(Flag(
            "uncertain_score",
            f"Score {score:.2f} sits in the uncertainty band "
            f"({cal.review_low:.2f}-{cal.review_high:.2f}) where validation data could "
            "not cleanly separate normal from defective. Operator review required.",
            "warning",
        ))
        return REVIEW, flags

    # The threshold is never relaxed to manufacture a PASS.
    return (FAIL if score >= cal.image_threshold else PASS), flags


def is_actionable_defect(verdict: str) -> bool:
    """Only FAIL asserts a real defect; REVIEW and OUT_OF_SCOPE do not."""
    return verdict == FAIL

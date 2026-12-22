"""Orientation protection: catch a correctly-identified part that is badly placed.

Measured on the trained models, a good part rotated past roughly 10-15 degrees is
reported as a confident FAIL. That is the worst possible answer: the part is fine, the
*fixture* is wrong, and telling an operator "defect" sends them hunting for damage
that does not exist.

So orientation is checked before anomaly classification. A part whose silhouette still
matches the profile (same relative size, same elongation) but whose principal axis is
rotated beyond the supported range is returned as **REVIEW / misaligned_product**, with
an instruction to reposition and recapture. OUT OF SCOPE stays reserved for a different
product or a different imaging domain - a misplaced part is not an unsupported one.

Rotationally symmetric parts have no meaningful principal axis, so the check disables
itself when the silhouette is close to circular rather than inventing an angle.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import cv2
import numpy as np

from app.services.imaging import Flag

# Below this elongation the principal axis is noise, so no angle is enforced.
MIN_ELONGATION = 1.15
# Fallback half-width when sensitivity probing is unavailable.
DEFAULT_TOLERANCE_DEG = 12.0
# How far the silhouette may differ before this stops looking like the same product
# at all (at which point the domain gates, not this check, should speak).
AREA_TOLERANCE = 0.45
ELONGATION_TOLERANCE = 0.45

REPOSITION_HINT = (
    "Reposition the part to the station's standard orientation and capture again."
)


@dataclass(frozen=True)
class Descriptor:
    angle: float          # principal-axis angle, degrees in [0, 180)
    area_frac: float      # silhouette area as a fraction of the frame
    elongation: float     # major / minor axis
    ok: bool              # a silhouette was found at all

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OrientationBounds:
    """Supported orientation, derived from training/validation data only."""

    enabled: bool = False
    angle_center: float = 0.0
    # What is enforced. Never tighter than the floor, because the angle estimate
    # itself carries a degree or two of noise and flagging that would be useless.
    tolerance_deg: float = DEFAULT_TOLERANCE_DEG
    # What the model actually tolerated during the probe. When this is below the
    # enforced value the gate is deliberately permissive, and the gap is reported
    # rather than hidden - inside it, a correctly placed part can still misbehave.
    measured_tolerance_deg: float = DEFAULT_TOLERANCE_DEG
    area_frac_mean: float = 0.0
    elongation_mean: float = 1.0
    n_reference: int = 0
    source: str = "unmeasured"

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_payload(cls, p: dict[str, Any] | None) -> "OrientationBounds":
        if not p:
            return cls()
        known = {f for f in cls().as_dict()}
        return cls(**{k: v for k, v in p.items() if k in known})


def describe(image_bgr: np.ndarray) -> Descriptor:
    """Principal axis and silhouette shape of the dominant foreground object."""
    img = cv2.resize(image_bgr, (256, 256), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    thr = max(40, int(gray.mean() * 0.45))
    _, mask = cv2.threshold(gray, thr, 255, cv2.THRESH_BINARY)
    mask = cv2.morphologyEx(
        mask, cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)), iterations=2,
    )
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return Descriptor(0.0, 0.0, 1.0, False)

    c = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(c)
    if area < 256 * 256 * 0.01:
        return Descriptor(0.0, 0.0, 1.0, False)

    (_cx, _cy), (w, h), ang = cv2.minAreaRect(c)
    minor, major = (w, h) if w <= h else (h, w)
    # cv2 reports the angle of the first side; normalise to the MAJOR axis.
    angle = ang if h >= w else ang + 90.0
    return Descriptor(
        angle=float(angle % 180.0),
        area_frac=float(area / (256.0 * 256.0)),
        elongation=float(major / minor) if minor > 1e-6 else 1.0,
        ok=True,
    )


def _angular_delta(a: float, b: float) -> float:
    """Smallest difference between two axis angles (180-degree periodic)."""
    d = abs((a - b) % 180.0)
    return min(d, 180.0 - d)


def summarise(descriptors: list[Descriptor]) -> dict[str, float]:
    good = [d for d in descriptors if d.ok]
    if not good:
        return {"angle_center": 0.0, "area_frac_mean": 0.0,
                "elongation_mean": 1.0, "n": 0}
    angles = np.array([d.angle for d in good])
    # Circular mean on a 180-degree period.
    rad = np.deg2rad(angles * 2.0)
    center = (np.rad2deg(np.arctan2(np.sin(rad).mean(), np.cos(rad).mean())) / 2.0) % 180.0
    return {
        "angle_center": float(center),
        "area_frac_mean": float(np.mean([d.area_frac for d in good])),
        "elongation_mean": float(np.mean([d.elongation for d in good])),
        "n": len(good),
    }


def check(image_bgr: np.ndarray, bounds: OrientationBounds) -> Flag | None:
    """Return a REVIEW flag when a recognisable part is rotated out of range."""
    if not bounds.enabled:
        return None
    d = describe(image_bgr)
    if not d.ok or d.elongation < MIN_ELONGATION:
        return None  # no reliable axis to judge

    # Does this still look like the same kind of object? If the silhouette is a
    # different size or shape entirely, this is a domain question, not a pose one.
    if bounds.area_frac_mean > 0:
        if abs(d.area_frac - bounds.area_frac_mean) / bounds.area_frac_mean > AREA_TOLERANCE:
            return None
    if bounds.elongation_mean > 0:
        if abs(d.elongation - bounds.elongation_mean) / bounds.elongation_mean > ELONGATION_TOLERANCE:
            return None

    delta = _angular_delta(d.angle, bounds.angle_center)
    if delta <= bounds.tolerance_deg:
        return None

    return Flag(
        "misaligned_product",
        f"The part looks correct for this product but is rotated {delta:.0f} degrees "
        f"from the station's orientation (supported: +/-{bounds.tolerance_deg:.0f} "
        f"degrees). Beyond this the model reports good parts as defective. "
        f"{REPOSITION_HINT}",
        "review",
    )

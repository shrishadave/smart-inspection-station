"""Upload preparation and image-condition checks.

Two jobs, both done before the model ever sees the image:

  * **Geometry.** MVTec AD bottle images are square (900x900) and the model's
    transform resizes straight to 256x256. Feeding a 497x1279 phone photo through
    that stretches the object 2.6x horizontally, so the features the model compares
    against its memory bank are geometrically wrong before anomaly detection even
    begins. We centre-crop to the largest centred square first, which preserves the
    object's proportions. For an already-square image this is a no-op.

  * **Condition.** Blur, exposure and near-empty frames are reported as flags so the
    operator is told the image is unusable, instead of being handed a confident
    verdict derived from an unusable image.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import cv2
import numpy as np

# An image whose aspect is beyond this has a lot of content discarded by the
# square crop, which is worth telling the operator about.
ASPECT_WARN = 1.45
MIN_SIDE = 96
# Variance of Laplacian on the 256px working image. Measured across the whole
# MVTec AD bottle category, the least detailed image scores 85.9, so 45 sits a
# comfortable ~2x below anything the model was validated on. An external product
# render measured 26.2 and is correctly rejected.
BLUR_VAR_MIN = 45.0
FLAT_STD_MIN = 6.0           # near-uniform frame => nothing to inspect
CLIPPED_FRACTION_MAX = 0.55  # fraction of pixels at the very top/bottom of range


@dataclass(frozen=True)
class Flag:
    code: str
    message: str
    # info     - context only
    # warning  - caveat, does not change the verdict
    # review   - forces REVIEW (recoverable: the operator can act on it)
    # blocking - forces OUT_OF_SCOPE (the image cannot be judged at all)
    severity: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PreparedImage:
    image_bgr: np.ndarray          # square, ready for inference
    original_w: int
    original_h: int
    cropped: bool
    crop_box: tuple[int, int, int, int] | None   # x, y, w, h in original coords
    flags: list[Flag] = field(default_factory=list)


def centre_square_crop(image_bgr: np.ndarray) -> tuple[np.ndarray, tuple[int, int, int, int] | None]:
    """Crop the largest centred square. Returns (image, crop_box) or (image, None)."""
    h, w = image_bgr.shape[:2]
    if h == w:
        return image_bgr, None
    side = min(h, w)
    x = (w - side) // 2
    y = (h - side) // 2
    return image_bgr[y:y + side, x:x + side].copy(), (x, y, side, side)


def inspect_condition(image_bgr: np.ndarray) -> list[Flag]:
    """Cheap classical checks for images the model cannot sensibly judge."""
    flags: list[Flag] = []
    h, w = image_bgr.shape[:2]

    if min(h, w) < MIN_SIDE:
        flags.append(Flag(
            "resolution_too_low",
            f"Image is {w}x{h}; at least {MIN_SIDE}px on the short side is required.",
            "blocking",
        ))
        return flags  # the checks below are meaningless at this size

    work = cv2.resize(image_bgr, (256, 256), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)

    std = float(gray.std())
    if std < FLAT_STD_MIN:
        flags.append(Flag(
            "frame_is_flat",
            f"The frame is almost uniform (contrast sigma {std:.1f}); no object detected.",
            "blocking",
        ))
        return flags

    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    if blur < BLUR_VAR_MIN:
        flags.append(Flag(
            "insufficient_detail",
            f"Too little surface detail to inspect (sharpness {blur:.0f}, validated "
            f"images measure >= {BLUR_VAR_MIN:.0f}). Typically an out-of-focus photo, a "
            "heavily compressed image, or a smooth synthetic product render.",
            "blocking",
        ))

    dark = float((gray <= 4).mean())
    bright = float((gray >= 251).mean())
    if dark > CLIPPED_FRACTION_MAX:
        flags.append(Flag(
            "underexposed",
            f"{dark * 100:.0f}% of the frame is black; detail is lost.",
            "blocking",
        ))
    elif bright > CLIPPED_FRACTION_MAX:
        flags.append(Flag(
            "overexposed",
            f"{bright * 100:.0f}% of the frame is blown out; detail is lost.",
            "blocking",
        ))
    return flags


def prepare(image_bgr: np.ndarray) -> PreparedImage:
    h, w = image_bgr.shape[:2]
    aspect = max(w / h, h / w) if h and w else 1.0

    square, box = centre_square_crop(image_bgr)
    flags: list[Flag] = []

    if box is not None and aspect >= ASPECT_WARN:
        kept = (min(w, h) ** 2) / float(w * h)
        flags.append(Flag(
            "aspect_ratio_cropped",
            f"Source was {w}x{h} (aspect {aspect:.2f}:1). The station inspects square "
            f"frames, so a centre crop kept {kept * 100:.0f}% of the image. Anything "
            "outside the crop was not inspected.",
            "warning",
        ))

    flags.extend(inspect_condition(square))
    return PreparedImage(
        image_bgr=square,
        original_w=w,
        original_h=h,
        cropped=box is not None,
        crop_box=box,
        flags=flags,
    )

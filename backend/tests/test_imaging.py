"""Upload preparation: geometry and image-condition checks."""
from __future__ import annotations

import cv2
import numpy as np
import pytest

from app.services import imaging


def _textured(h: int, w: int) -> np.ndarray:
    """A sharp, well-exposed image with real detail."""
    rng = np.random.default_rng(3)
    img = rng.integers(40, 200, size=(h, w, 3), dtype=np.uint8)
    cv2.circle(img, (w // 2, h // 2), min(h, w) // 4, (230, 230, 230), -1)
    return img


def test_square_image_is_untouched():
    """MVTec images are already square; preparation must be a no-op for them."""
    img = _textured(900, 900)
    out = imaging.prepare(img)
    assert out.cropped is False
    assert out.crop_box is None
    assert out.image_bgr.shape == img.shape
    assert [f.code for f in out.flags] == []


def test_portrait_photo_is_centre_cropped_to_square():
    """The reported case: a 663x997 phone photo would otherwise be stretched."""
    img = _textured(997, 663)
    out = imaging.prepare(img)
    assert out.cropped is True
    assert out.image_bgr.shape[0] == out.image_bgr.shape[1] == 663
    assert out.original_w == 663 and out.original_h == 997
    x, y, w, h = out.crop_box
    assert (w, h) == (663, 663)
    assert y == (997 - 663) // 2, "crop must be centred"


def test_extreme_aspect_warns_about_discarded_content():
    img = _textured(1279, 497)  # aspect 2.57:1
    out = imaging.prepare(img)
    codes = [f.code for f in out.flags]
    assert "aspect_ratio_cropped" in codes
    flag = next(f for f in out.flags if f.code == "aspect_ratio_cropped")
    assert flag.severity == "warning", "a crop is a caveat, not a blocker"


def test_mild_aspect_does_not_warn():
    out = imaging.prepare(_textured(1000, 900))  # 1.11:1
    assert "aspect_ratio_cropped" not in [f.code for f in out.flags]
    assert out.cropped is True


def test_tiny_image_is_blocked():
    out = imaging.prepare(_textured(40, 40))
    codes = [f.code for f in out.flags]
    assert "resolution_too_low" in codes
    assert any(f.severity == "blocking" for f in out.flags)


def test_blank_frame_is_blocked():
    img = np.full((400, 400, 3), 128, dtype=np.uint8)
    out = imaging.prepare(img)
    assert "frame_is_flat" in [f.code for f in out.flags]


def test_low_detail_image_is_blocked():
    img = cv2.GaussianBlur(_textured(400, 400), (0, 0), sigmaX=12)
    out = imaging.prepare(img)
    assert "insufficient_detail" in [f.code for f in out.flags]


def test_sharp_image_is_not_flagged():
    out = imaging.prepare(_textured(400, 400))
    assert "insufficient_detail" not in [f.code for f in out.flags]


def test_detail_threshold_clears_real_mvtec_images():
    """The gate must sit well below anything the model was validated on."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "data/datasets/MVTecAD/bottle"
    files = sorted(root.glob("test/*/*.png"))[:12]
    if not files:
        pytest.skip("MVTec bottle dataset not present")
    for f in files:
        img = cv2.imread(str(f), cv2.IMREAD_COLOR)
        out = imaging.prepare(img)
        assert [fl.code for fl in out.flags] == [], f"{f.name} was flagged"


def test_blown_out_image_is_blocked():
    img = _textured(400, 400)
    img[:, :300] = 255  # 75% of the frame clipped white
    out = imaging.prepare(img)
    assert "overexposed" in [f.code for f in out.flags]


def test_black_image_is_blocked():
    img = _textured(400, 400)
    img[:, :300] = 0
    out = imaging.prepare(img)
    codes = [f.code for f in out.flags]
    assert "underexposed" in codes or "frame_is_flat" in codes


def test_centre_square_crop_geometry():
    img = np.zeros((100, 300, 3), dtype=np.uint8)
    cropped, box = imaging.centre_square_crop(img)
    assert cropped.shape == (100, 100, 3)
    assert box == (100, 0, 100, 100)

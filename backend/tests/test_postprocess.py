"""OpenCV post-processing: the geometry must be exact, not merely plausible."""
from __future__ import annotations

import numpy as np
import pytest

from app.services import postprocess as pp


def _image(h=200, w=200):
    return np.full((h, w, 3), 60, dtype=np.uint8)


def _map_with_blobs(h=200, w=200, blobs=((40, 40, 30), (140, 130, 24))):
    """Anomaly map with square hot blobs: (y, x, size)."""
    amap = np.zeros((h, w), dtype=np.float32)
    for y, x, s in blobs:
        amap[y:y + s, x:x + s] = 0.9
    return amap


def test_two_blobs_yield_two_boxes_at_expected_positions():
    amap = _map_with_blobs()
    res = pp.process(_image(), amap, pixel_threshold=0.5,
                     score_min=0.0, score_max=1.0, min_area=50)

    assert len(res.defects) == 2
    boxes = sorted(((d.x, d.y, d.w, d.h) for d in res.defects), key=lambda b: b[1])
    # Morphological close can dilate edges slightly; allow a 4 px tolerance.
    assert boxes[0][0] == pytest.approx(40, abs=4)
    assert boxes[0][1] == pytest.approx(40, abs=4)
    assert boxes[0][2] == pytest.approx(30, abs=5)
    assert boxes[1][0] == pytest.approx(130, abs=4)
    assert boxes[1][1] == pytest.approx(140, abs=4)


def test_speckle_below_min_area_is_dropped():
    amap = np.zeros((200, 200), dtype=np.float32)
    amap[10:13, 10:13] = 0.95          # 9 px of speckle
    amap[100:140, 100:140] = 0.95      # 1600 px real defect
    res = pp.process(_image(), amap, pixel_threshold=0.5,
                     score_min=0.0, score_max=1.0, min_area=200)
    assert len(res.defects) == 1
    assert res.defects[0].area_px >= 200


def test_clean_map_produces_no_defects():
    amap = np.zeros((200, 200), dtype=np.float32)
    res = pp.process(_image(), amap, pixel_threshold=0.5, score_min=0.0, score_max=1.0)
    assert res.defects == []
    assert res.defect_area_px == 0
    assert res.defect_area_ratio == 0.0
    assert int(res.mask_gray.max()) == 0


def test_outputs_match_input_resolution_even_when_map_is_smaller():
    """PatchCore emits a 256x256 map; artifacts must come back at full image size."""
    image = _image(480, 640)
    amap = np.zeros((256, 256), dtype=np.float32)
    amap[100:150, 100:150] = 0.99
    res = pp.process(image, amap, pixel_threshold=0.5, score_min=0.0, score_max=1.0)

    assert res.heatmap_bgr.shape == (480, 640, 3)
    assert res.overlay_bgr.shape == (480, 640, 3)
    assert res.mask_gray.shape == (480, 640)
    assert len(res.defects) == 1


def test_colorize_uses_fixed_range_not_per_image_minmax():
    """A cold map must stay cold; per-image normalization would wrongly light it up."""
    cold = np.full((64, 64), 0.01, dtype=np.float32)
    hot = np.full((64, 64), 0.99, dtype=np.float32)
    c = pp.colorize(cold, 0.0, 1.0).mean()
    h = pp.colorize(hot, 0.0, 1.0).mean()
    assert c < h
    # INFERNO is near-black at the low end.
    assert pp.colorize(cold, 0.0, 1.0).max() < 90


def test_defect_confidence_tracks_peak_intensity():
    amap = np.zeros((200, 200), dtype=np.float32)
    amap[50:90, 50:90] = 0.6
    amap[120:160, 120:160] = 1.0
    res = pp.process(_image(), amap, pixel_threshold=0.5,
                     score_min=0.0, score_max=1.0, min_area=100)
    by_conf = sorted(res.defects, key=lambda d: d.confidence)
    assert len(by_conf) == 2
    assert by_conf[0].confidence < by_conf[1].confidence
    assert by_conf[1].confidence == pytest.approx(1.0, abs=0.02)


def test_mask_is_strictly_binary():
    amap = _map_with_blobs()
    res = pp.process(_image(), amap, pixel_threshold=0.5, score_min=0.0, score_max=1.0)
    assert set(np.unique(res.mask_gray)).issubset({0, 255})


def test_rejects_non_2d_anomaly_map():
    with pytest.raises(ValueError, match="2-D"):
        pp.resize_map_to(np.zeros((4, 8, 8), dtype=np.float32), 8, 8)


def test_overlay_leaves_clean_regions_close_to_the_original():
    """A flat blend tints the whole part; weighting by intensity must not."""
    image = _image(200, 200)
    amap = np.zeros((200, 200), dtype=np.float32)
    amap[120:160, 120:160] = 1.0  # one hot square, rest cold

    res = pp.process(image, amap, pixel_threshold=0.5, score_min=0.0, score_max=1.0,
                     overlay_alpha=0.45)

    cold = res.overlay_bgr[0:60, 0:60].astype(int)
    hot = res.overlay_bgr[130:150, 130:150].astype(int)
    original_cold = image[0:60, 0:60].astype(int)

    # Cold region is essentially untouched ...
    assert np.abs(cold - original_cold).max() <= 2
    # ... while the hot region is visibly recoloured.
    assert np.abs(hot - image[130:150, 130:150].astype(int)).max() > 30

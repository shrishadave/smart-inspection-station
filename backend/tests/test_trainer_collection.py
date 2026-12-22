"""Collection must yield one anomaly map per scored image, masks or not.

Regression: the test split was collected without masks, which also skipped the
anomaly maps, so replaying the deployed verdict produced an empty list and every
reported test figure came out silently zero.
"""
from __future__ import annotations

import cv2
import numpy as np
import pytest

from app.services.splits import SplitRecord


class StubPrediction:
    def __init__(self, score, amap):
        self.pred_score = np.array([score], dtype=np.float32)
        self.anomaly_map = amap[None, ...]


class StubInferencer:
    def __init__(self):
        self.calls = 0

    def predict(self, image):
        self.calls += 1
        amap = np.zeros((256, 256), dtype=np.float32)
        amap[100:140, 100:140] = 0.9
        return StubPrediction(10.0 + self.calls, amap)


@pytest.fixture
def records(tmp_path):
    out = []
    for i in range(4):
        p = tmp_path / f"img{i}.png"
        img = np.full((300, 300, 3), 80, dtype=np.uint8)
        cv2.imwrite(str(p), img)
        mask_path = None
        if i >= 2:
            mp = tmp_path / f"mask{i}.png"
            m = np.zeros((300, 300), dtype=np.uint8)
            m[120:160, 120:160] = 255
            cv2.imwrite(str(mp), m)
            mask_path = str(mp)
        out.append(SplitRecord(path=str(p), label=0 if i < 2 else 1,
                               mask_path=mask_path))
    return out


def test_maps_are_collected_even_without_masks(records):
    from app.services.trainer import _collect_via_inferencer

    got = _collect_via_inferencer(StubInferencer(), records, "evaluate", want_masks=False)
    assert len(got["scores"]) == 4
    assert len(got["amaps"]) == 4, "a verdict cannot be replayed without the map"
    assert len(got["shapes"]) == 4
    assert got["gt_masks"] == []


def test_mask_collection_still_pairs_up(records):
    from app.services.trainer import _collect_via_inferencer

    got = _collect_via_inferencer(StubInferencer(), records, "calibrate", want_masks=True)
    assert len(got["amaps"]) == 4
    assert len(got["cal_amaps"]) == len(got["gt_masks"]) == 4
    for a, m in zip(got["cal_amaps"], got["gt_masks"], strict=True):
        assert a.shape == m.shape, "map and mask must be aligned for pixel calibration"


def test_verdicts_are_produced_for_every_image(records):
    from app.services.evaluation import policy_metrics
    from app.services.trainer import _collect_via_inferencer, _verdicts_for
    from app.services.verdict import DomainCalibration

    got = _collect_via_inferencer(StubInferencer(), records, "evaluate", want_masks=False)
    cal = DomainCalibration(image_threshold=12.0, review_low=12.0, review_high=12.0,
                            ood_score_threshold=100.0, ood_area_threshold=0.95)
    verdicts, areas = _verdicts_for(got, cal, 0.5, 0.0, 1.0, 50)

    assert len(verdicts) == 4 and len(areas) == 4
    assert all(v in ("PASS", "FAIL", "REVIEW", "OUT_OF_SCOPE") for v in verdicts)

    m = policy_metrics(got["scores"], got["labels"], verdicts, cal.image_threshold)
    assert m.n == 4
    assert m.coverage > 0.0, "coverage of zero means nothing was actually decided"

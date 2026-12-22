"""Split construction: the three sets must be genuinely disjoint.

Calibrating on an image the memory bank was fitted on makes the normal score range
look far tighter than it is, which is exactly how two good toothbrushes became FAILs.
"""
from __future__ import annotations

import pytest

from app.services.splits import (
    DataSplits, SplitError, SplitRecord, build_splits, verify_disjoint,
)


class FakeDataset:
    """Minimal stand-in for an anomalib dataset's `samples` table."""

    def __init__(self, rows):
        import pandas as pd
        self.samples = pd.DataFrame(rows)


class FakeDM:
    def __init__(self, n_train=60, n_val_norm=6, n_val_anom=15, n_test=21):
        self.train_data = FakeDataset([
            {"image_path": f"/d/train/good/{i:03d}.png", "mask_path": "",
             "label_index": 0} for i in range(n_train)
        ])
        self.val_data = FakeDataset(
            [{"image_path": f"/d/test/good/v{i:03d}.png", "mask_path": "",
              "label_index": 0} for i in range(n_val_norm)]
            + [{"image_path": f"/d/test/defective/v{i:03d}.png",
                "mask_path": f"/d/gt/v{i:03d}_mask.png", "label_index": 1}
               for i in range(n_val_anom)]
        )
        self.test_data = FakeDataset([
            {"image_path": f"/d/test/good/t{i:03d}.png", "mask_path": "",
             "label_index": 0 if i < 6 else 1} for i in range(n_test)
        ])


def test_validation_normals_are_held_out_of_the_fit_set():
    sp = build_splits(FakeDM(), val_normal_fraction=0.25, seed=42)
    c = sp.counts()
    assert c["fit"] == 45
    assert c["val_normals_from_train"] == 15
    assert c["val_normal"] == 21, "15 held out of training + 6 from the test folder"
    assert c["val_anomalous"] == 15


def test_no_image_appears_in_two_splits():
    sp = build_splits(FakeDM(), val_normal_fraction=0.25, seed=42)
    fit = {r.key for r in sp.fit}
    val = {r.key for r in sp.val}
    test = {r.key for r in sp.test}
    assert fit & val == set()
    assert fit & test == set()
    assert val & test == set()
    verify_disjoint(sp)


def test_a_fitted_image_is_never_used_for_calibration():
    """The central guarantee, stated directly."""
    sp = build_splits(FakeDM(), val_normal_fraction=0.3, seed=7)
    fitted = {r.key for r in sp.fit}
    for rec in sp.val:
        assert rec.key not in fitted


def test_overlap_is_detected_and_refused():
    dup = SplitRecord("/d/a.png", 0)
    bad = DataSplits(fit=[dup], val=[dup], test=[SplitRecord("/d/b.png", 1)])
    with pytest.raises(SplitError, match="both 'fit' and 'val'"):
        verify_disjoint(bad)


def test_test_split_overlap_is_detected():
    shared = SplitRecord("/d/t.png", 1)
    bad = DataSplits(fit=[SplitRecord("/d/a.png", 0)], val=[shared], test=[shared])
    with pytest.raises(SplitError, match="both 'val' and 'test'"):
        verify_disjoint(bad)


def test_empty_split_is_refused():
    with pytest.raises(SplitError, match="empty"):
        verify_disjoint(DataSplits(fit=[SplitRecord("/a.png", 0)], val=[], test=[]))


def test_the_fit_set_is_never_starved():
    """A tiny category must not lose its memory bank to the validation split."""
    sp = build_splits(FakeDM(n_train=25), val_normal_fraction=0.5, seed=42,
                      min_fit_images=20)
    assert sp.counts()["fit"] >= 20


def test_split_is_reproducible_for_a_given_seed():
    a = build_splits(FakeDM(), val_normal_fraction=0.25, seed=42)
    b = build_splits(FakeDM(), val_normal_fraction=0.25, seed=42)
    assert [r.path for r in a.fit] == [r.path for r in b.fit]
    c = build_splits(FakeDM(), val_normal_fraction=0.25, seed=99)
    assert [r.path for r in a.fit] != [r.path for r in c.fit]


def test_masks_are_carried_through_for_anomalous_validation_records():
    sp = build_splits(FakeDM(), seed=42)
    anom = [r for r in sp.val if r.label == 1]
    assert anom and all(r.mask_path for r in anom)
    assert all(r.mask_path is None for r in sp.val if r.label == 0)


def test_test_split_is_untouched_by_the_holdout():
    base = FakeDM()
    expected = set(base.test_data.samples["image_path"])
    sp = build_splits(base, val_normal_fraction=0.4, seed=1)
    assert {r.path for r in sp.test} == expected

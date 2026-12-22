"""Three strictly disjoint data splits.

The problem this solves
-----------------------
Anomalib's ``ValSplitMode.FROM_TEST`` carves validation out of the *test folder*, so
for a small category the calibration set is tiny: toothbrush had **6 normal images**
to estimate the normal score range from. The range it produced (max 13.33) badly
under-covered reality - held-out normals reached 15.77 - and that gap is what turned
two good parts into FAILs.

The fix is to take validation normals from the *training* normals instead, which are
plentiful. The images held out this way are removed from the memory-bank fit, so a
validation normal is never an image PatchCore has memorised. Scoring an image the
model was fitted on would make the normal range look far tighter than it is.

Resulting splits, guaranteed pairwise disjoint by ``verify_disjoint``:

    fit   normals used to build the memory bank
    val   held-out training normals + the validation half of the test folder
    test  the other half of the test folder - never touched until decisions are locked
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_VAL_NORMAL_FRACTION = 0.25


class SplitError(RuntimeError):
    """Raised when the splits are not disjoint, or a split is unusably small."""


@dataclass(frozen=True)
class SplitRecord:
    path: str
    label: int                    # 0 = normal, 1 = anomalous
    mask_path: str | None = None

    @property
    def key(self) -> str:
        return str(Path(self.path).resolve()).lower()


@dataclass
class DataSplits:
    fit: list[SplitRecord] = field(default_factory=list)
    val: list[SplitRecord] = field(default_factory=list)
    test: list[SplitRecord] = field(default_factory=list)
    val_normals_from_train: int = 0

    def counts(self) -> dict[str, Any]:
        def n(rs: list[SplitRecord], lab: int | None = None) -> int:
            return len([r for r in rs if lab is None or r.label == lab])
        return {
            "fit": n(self.fit),
            "val": n(self.val),
            "val_normal": n(self.val, 0),
            "val_anomalous": n(self.val, 1),
            "test": n(self.test),
            "test_normal": n(self.test, 0),
            "test_anomalous": n(self.test, 1),
            "val_normals_from_train": self.val_normals_from_train,
        }


def _rows(dataset: Any) -> list[SplitRecord]:
    """Read an anomalib dataset's sample table into plain records."""
    df = dataset.samples
    out: list[SplitRecord] = []
    for row in df.itertuples(index=False):
        mask = getattr(row, "mask_path", None)
        mask = str(mask) if mask and str(mask) not in ("", "nan", "None") else None
        label = int(getattr(row, "label_index", 0))
        out.append(SplitRecord(path=str(row.image_path), label=label, mask_path=mask))
    return out


def verify_disjoint(splits: DataSplits) -> None:
    """No image may appear in two splits. This is the whole point of the exercise."""
    sets = {
        "fit": {r.key for r in splits.fit},
        "val": {r.key for r in splits.val},
        "test": {r.key for r in splits.test},
    }
    for a, b in (("fit", "val"), ("fit", "test"), ("val", "test")):
        overlap = sets[a] & sets[b]
        if overlap:
            sample = sorted(overlap)[:3]
            raise SplitError(
                f"{len(overlap)} image(s) appear in both '{a}' and '{b}', e.g. {sample}. "
                "Calibrating on an image the model was fitted on, or on a test image, "
                "invalidates the numbers."
            )
    for name, rs in (("fit", splits.fit), ("val", splits.val), ("test", splits.test)):
        if not rs:
            raise SplitError(f"split '{name}' is empty")
    if len({r.key for r in splits.fit}) != len(splits.fit):
        raise SplitError("duplicate images inside the fit split")


def build_splits(
    datamodule: Any,
    val_normal_fraction: float = DEFAULT_VAL_NORMAL_FRACTION,
    seed: int = 42,
    min_fit_images: int = 20,
) -> DataSplits:
    """Carve validation normals out of the training normals, then verify disjointness."""
    train_rows = _rows(datamodule.train_data)
    val_rows = _rows(datamodule.val_data)
    test_rows = _rows(datamodule.test_data)

    normals = [r for r in train_rows if r.label == 0]
    if len(normals) != len(train_rows):  # pragma: no cover - MVTec train is normals only
        normals = train_rows

    k = int(round(len(normals) * float(val_normal_fraction)))
    # Never starve the memory bank: PatchCore needs a reasonable number of normals.
    k = max(0, min(k, max(0, len(normals) - min_fit_images)))

    shuffled = list(normals)
    random.Random(seed).shuffle(shuffled)
    held_out, fit = shuffled[:k], shuffled[k:]

    splits = DataSplits(
        fit=sorted(fit, key=lambda r: r.path),
        val=sorted(held_out + val_rows, key=lambda r: (r.label, r.path)),
        test=sorted(test_rows, key=lambda r: (r.label, r.path)),
        val_normals_from_train=len(held_out),
    )
    verify_disjoint(splits)
    return splits

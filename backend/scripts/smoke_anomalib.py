"""Verify the exact Anomalib 2.9.1 / OpenCV API surface before building on it.

Run:  backend/.venv/Scripts/python backend/scripts/smoke_anomalib.py
"""
from __future__ import annotations

import inspect
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

ok = True


def check(label: str):
    def deco(fn):
        global ok
        print(f"\n--- {label} ---")
        try:
            fn()
        except Exception:
            ok = False
            traceback.print_exc()
        return fn
    return deco


@check("versions")
def _():
    import anomalib, cv2, torch
    print("anomalib :", anomalib.__version__)
    print("torch    :", torch.__version__, "| cuda:", torch.cuda.is_available())
    print("cv2      :", cv2.__version__)


@check("cv2.findContours arity (OpenCV 5 changed several APIs)")
def _():
    import cv2, numpy as np
    m = np.zeros((40, 40), np.uint8)
    m[10:20, 10:20] = 255
    res = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    print("returns", len(res), "values")
    assert len(res) == 2, f"expected (contours, hierarchy), got {len(res)}"
    print("boundingRect:", cv2.boundingRect(res[0][0]))
    print("COLORMAP_INFERNO present:", hasattr(cv2, "COLORMAP_INFERNO"))


@check("core imports")
def _():
    from anomalib.models import Patchcore
    from anomalib.engine import Engine
    from anomalib.data import MVTecAD
    from anomalib.data.utils import ValSplitMode, TestSplitMode
    print("Patchcore   :", Patchcore)
    print("Engine      :", Engine)
    print("ValSplitMode:", [m.value for m in ValSplitMode])
    print("TestSplitMode:", [m.value for m in TestSplitMode])


@check("Patchcore signature")
def _():
    from anomalib.models import Patchcore
    print(inspect.signature(Patchcore.__init__))


@check("Engine signature")
def _():
    from anomalib.engine import Engine
    sig = str(inspect.signature(Engine.__init__))
    print(sig[:600])
    print("has export:", hasattr(Engine, "export"))
    from anomalib.deploy import ExportType
    print("ExportType:", [e.value for e in ExportType])


@check("MVTecAD signature")
def _():
    from anomalib.data import MVTecAD
    print(inspect.signature(MVTecAD.__init__))


@check("deploy / inferencer imports")
def _():
    import anomalib.deploy as dep
    print("anomalib.deploy exports:", [n for n in dir(dep) if not n.startswith("_")])


@check("datamodule splits on the local bottle category")
def _():
    from anomalib.data import MVTecAD
    from anomalib.data.utils import ValSplitMode
    root = ROOT / "data" / "datasets" / "MVTecAD"
    dm = MVTecAD(
        root=root, category="bottle", train_batch_size=2, eval_batch_size=2,
        num_workers=0, val_split_mode=ValSplitMode.FROM_TEST, val_split_ratio=0.5, seed=42,
    )
    dm.setup()
    print("train:", len(dm.train_data), "val:", len(dm.val_data), "test:", len(dm.test_data))
    item = dm.train_data[0]
    print("train item type:", type(item).__name__)
    print("train item fields:", [f for f in dir(item) if not f.startswith('_')][:20])
    vi = dm.val_data[0]
    print("val item image shape:", getattr(vi, "image", None).shape if hasattr(vi, "image") else "?")
    print("val item gt_mask:", type(getattr(vi, "gt_mask", None)).__name__)
    print("val item gt_label:", getattr(vi, "gt_label", None))


print("\n" + ("=" * 60))
print("SMOKE RESULT:", "PASS" if ok else "FAIL")
print("=" * 60)
sys.exit(0 if ok else 1)

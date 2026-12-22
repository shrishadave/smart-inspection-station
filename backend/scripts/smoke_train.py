"""Tiny end-to-end PatchCore run using the SAME cap mechanism as the real trainer.
Verifies forward-output shapes, export, and TorchInferencer. Fast by design.
"""
from __future__ import annotations

import sys, time, warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import os
os.environ.setdefault("TRUST_REMOTE_CODE", "1")
import numpy as np
import torch
from PIL import Image
from anomalib.data import MVTecAD
from anomalib.data.utils import ValSplitMode
from anomalib.deploy import ExportType, TorchInferencer
from anomalib.engine import Engine
from anomalib.models import Patchcore

from app.services.trainer import _CapTrainImages  # the real cap used in production

T0 = time.perf_counter()
def t(msg): print(f"[{time.perf_counter()-T0:7.1f}s] {msg}", flush=True)

root = ROOT / "data" / "datasets" / "MVTecAD"
out = ROOT / "data" / "models" / "_smoke"
out.mkdir(parents=True, exist_ok=True)

dm = MVTecAD(root=root, category="bottle", train_batch_size=4, eval_batch_size=4,
             num_workers=0, val_split_mode=ValSplitMode.FROM_TEST,
             val_split_ratio=0.5, seed=42)
dm.setup()
t(f"splits -> train={len(dm.train_data)} val={len(dm.val_data)} test={len(dm.test_data)}")

model = Patchcore(backbone="resnet18", layers=["layer2", "layer3"],
                  coreset_sampling_ratio=0.01, post_processor=False)
engine = Engine(callbacks=[_CapTrainImages(10)], accelerator="cpu", devices=1,
                max_epochs=1, default_root_dir=str(out), logger=False,
                enable_progress_bar=False)
t("starting fit (cap=10 images, coreset=0.01)")
engine.fit(model=model, datamodule=dm)
t("FIT OK")
mb = getattr(getattr(model, "model", None), "memory_bank", None)
t(f"memory_bank shape: {tuple(mb.shape) if mb is not None else None}")

t("--- forward output on one val batch ---")
model.eval()
batch = next(iter(dm.val_dataloader()))
print("  batch.image:", tuple(batch.image.shape), "| gt_label:", batch.gt_label.tolist())
gm = getattr(batch, "gt_mask", None)
print("  batch.gt_mask:", None if gm is None else tuple(gm.shape))
with torch.no_grad():
    o = model(batch.image)
print("  out type:", type(o).__name__)
for a in ("pred_score", "anomaly_map", "pred_label", "pred_mask"):
    v = getattr(o, a, None)
    print(f"    {a}:", None if v is None else (tuple(v.shape), str(v.dtype)))
if getattr(o, "pred_score", None) is not None:
    print("    scores:", np.asarray(o.pred_score.detach().cpu()).reshape(-1).round(4).tolist())

t("--- export ---")
exported = engine.export(model=model, export_type=ExportType.TORCH, export_root=str(out))
print("  export returned:", repr(exported))
pts = sorted(out.rglob("*.pt"))
print("  pt files:", [p.name for p in pts])

t("--- TorchInferencer ---")
target = Path(str(exported)) if exported and Path(str(exported)).is_file() else pts[0]
inf = TorchInferencer(path=str(target), device="cpu")
src = sorted((root / "bottle" / "test" / "broken_large").glob("*.png"))[0]
img = np.asarray(Image.open(src).convert("RGB"))
print("  input:", img.shape, img.dtype)
p = inf.predict(image=img)
print("  pred type:", type(p).__name__)
for a in ("pred_score", "anomaly_map", "pred_label", "pred_mask"):
    v = getattr(p, a, None)
    arr = None if v is None else np.asarray(v.detach().cpu() if hasattr(v, "detach") else v)
    print(f"    {a}:", None if arr is None else (arr.shape, str(arr.dtype)))
sc = getattr(p, "pred_score", None)
if sc is not None:
    arr = np.asarray(sc.detach().cpu() if hasattr(sc, "detach") else sc)
    print("    score:", float(arr.reshape(-1)[0]))

t("--- raw score separation across val split ---")
sc_all, lb_all = [], []
with torch.no_grad():
    for b in dm.val_dataloader():
        oo = model(b.image)
        sc_all += np.asarray(oo.pred_score.detach().cpu()).reshape(-1).tolist()
        lb_all += np.asarray(b.gt_label.detach().cpu()).reshape(-1).astype(int).tolist()
sc_all = np.array(sc_all); lb_all = np.array(lb_all)
print("  n:", sc_all.size, "| normals:", int((lb_all==0).sum()), "| anomalous:", int((lb_all==1).sum()))
if (lb_all==0).any():
    print(f"  normal   min/mean/max: {sc_all[lb_all==0].min():.4f} / {sc_all[lb_all==0].mean():.4f} / {sc_all[lb_all==0].max():.4f}")
if (lb_all==1).any():
    print(f"  anomalous min/mean/max: {sc_all[lb_all==1].min():.4f} / {sc_all[lb_all==1].mean():.4f} / {sc_all[lb_all==1].max():.4f}")
print("  distinct values:", len(set(np.round(sc_all,5).tolist())))
t("SMOKE_TRAIN OK")

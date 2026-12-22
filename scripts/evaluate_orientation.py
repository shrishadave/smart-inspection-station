"""Rotation audit: how each product's active model handles misplaced parts.

Runs offline against the exported model so it writes nothing to inspection history.
Normal AND defective images are rotated, because the useful behaviour differs: a
rotated good part must not read as a defect, and a rotated defective part must not be
quietly passed.

    backend/.venv/Scripts/python scripts/evaluate_orientation.py
"""
from __future__ import annotations

import os
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
os.environ.setdefault("TRUST_REMOTE_CODE", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import cv2  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.db.models import ModelRecord, ProductProfile  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services import imaging, orientation, postprocess  # noqa: E402
from app.services.inference import PatchCoreEngine  # noqa: E402
from app.services.model_registry import record_to_payload  # noqa: E402
from app.services.verdict import DomainCalibration, decide  # noqa: E402

ANGLES = (0, 3, 5, 10, 15, 30, 90, 180)


def rotate(img, deg):
    if deg == 0:
        return img
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), deg, 1.0)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REFLECT_101)


def main() -> int:
    with SessionLocal() as db:
        actives = db.scalars(
            select(ModelRecord).where(ModelRecord.is_active.is_(True))).all()
        jobs = [(db.get(ProductProfile, m.profile_id), record_to_payload(m))
                for m in actives]

    for profile, payload in jobs:
        ob = orientation.OrientationBounds.from_payload(payload.get("orientation"))
        cal = DomainCalibration.from_payload(payload)
        eng = PatchCoreEngine(Path(payload["artifact_path"]), payload,
                              profile.id, payload["id"])
        root = Path(__file__).resolve().parent.parent / (
            f"backend/data/datasets/MVTecAD/{profile.category}/test")
        normal = sorted((root / "good").glob("*.png"))[:3]
        defect_dir = next((d for d in sorted(root.iterdir())
                           if d.is_dir() and d.name != "good"), None)
        defective = sorted(defect_dir.glob("*.png"))[:3] if defect_dir else []

        print(f"\n=== {profile.name} - model #{payload['id']} ===")
        print(f"  orientation gate: enabled={ob.enabled} enforced +/-{ob.tolerance_deg:.0f} "
              f"deg (measured {ob.measured_tolerance_deg:.0f} deg)")
        print(f"  {'images':10s} {'angle':>6s} {'score':>7s} {'area%':>7s}  verdict / flags")

        for label, paths in (("normal", normal), ("defective", defective)):
            counts: dict[str, int] = {}
            for path in paths:
                base = cv2.imread(str(path), cv2.IMREAD_COLOR)
                if base is None:
                    continue
                for deg in ANGLES:
                    prep = imaging.prepare(rotate(base, deg))
                    r = eng.predict(prep.image_bgr)
                    pp = postprocess.process(
                        prep.image_bgr, r.anomaly_map, payload["pixel_threshold"],
                        payload["score_min"], payload["score_max"],
                        min_area=profile.min_defect_area or 120)
                    flags = list(prep.flags)
                    mis = orientation.check(prep.image_bgr, ob)
                    if mis is not None:
                        flags.append(mis)
                    v, out = decide(r.anomaly_score, pp.defect_area_ratio, cal, flags)
                    counts[f"{deg}:{v}"] = counts.get(f"{deg}:{v}", 0) + 1
                    if path is paths[0]:
                        codes = ",".join(f.code for f in out) or "-"
                        print(f"  {label:10s} {deg:5d}d {r.anomaly_score:7.2f} "
                              f"{pp.defect_area_ratio * 100:7.2f}  {v:13s} {codes}")
            # summary across all sampled images of this label
            print(f"  -- {label} summary across {len(paths)} images --")
            for deg in ANGLES:
                row = {k.split(":")[1]: v for k, v in counts.items()
                       if k.startswith(f"{deg}:")}
                if row:
                    print(f"     {deg:3d} deg: " + ", ".join(
                        f"{k} x{v}" for k, v in sorted(row.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

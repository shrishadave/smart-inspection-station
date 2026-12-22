"""Re-measure the supported orientation range of the active model(s).

Validation data only; the held-out test split is never read, and nothing about the
model itself changes.

    backend/.venv/Scripts/python scripts/recalibrate_orientation.py [profile_id ...]
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from sqlalchemy import select  # noqa: E402

from app.db.models import ModelRecord, ProductProfile  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.trainer import recalibrate_orientation  # noqa: E402


def main() -> int:
    wanted = [int(a) for a in sys.argv[1:]] or None
    with SessionLocal() as db:
        rows = db.scalars(
            select(ModelRecord).where(ModelRecord.is_active.is_(True))
        ).all()
        targets = [(m.id, db.get(ProductProfile, m.profile_id).name)
                   for m in rows
                   if wanted is None or m.profile_id in wanted]

    for model_id, name in targets:
        print(f"\n=== {name} - model #{model_id} ===")
        b = recalibrate_orientation(model_id)
        print(f"  enabled           : {b['enabled']}")
        print(f"  enforced tolerance: +/- {b['tolerance_deg']:.0f} deg")
        print(f"  measured tolerance: +/- {b['measured_tolerance_deg']:.0f} deg")
        print(f"  reference angle   : {b['angle_center']:.1f} deg "
              f"(elongation {b['elongation_mean']:.2f}, n={b['n_reference']})")
        print(f"  {b['source']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

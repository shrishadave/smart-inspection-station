"""End-to-end inspection: bytes in -> AI inference -> OpenCV artifacts -> DB row."""
from __future__ import annotations

import json
import time
from dataclasses import replace
from typing import Any

from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Defect, Inspection, ProductProfile
from app.services import imaging, orientation, postprocess, storage
from app.services.inference import InferenceEngine, get_engine
from app.services.model_registry import active_model_payload
from app.services.verdict import DomainCalibration, decide


def _thresholds(engine_name: str, profile_id: int) -> dict[str, Any]:
    """Thresholds come from THIS PROFILE's active model.

    Each product carries its own calibration, so a bottle's threshold can never be
    applied to a toothbrush.
    """
    payload = active_model_payload(profile_id)
    if engine_name == "patchcore" and payload is not None:
        return {
            "image_threshold": float(payload["image_threshold"]),
            "pixel_threshold": float(payload["pixel_threshold"]),
            "score_min": float(payload["score_min"]),
            "score_max": float(payload["score_max"]),
            "model_id": int(payload["id"]),
            "cal": DomainCalibration.from_payload(payload),
            "orientation": orientation.OrientationBounds.from_payload(
                payload.get("orientation")),
        }
    return {
        "image_threshold": 0.55,
        "pixel_threshold": 0.45,
        "score_min": 0.0,
        "score_max": 1.0,
        "model_id": payload["id"] if payload else None,
        # The demo engine has no validated domain, so no out-of-scope gating.
        "cal": DomainCalibration(
            image_threshold=0.55, review_low=0.55, review_high=0.55,
            ood_score_threshold=float("inf"), ood_area_threshold=1.01,
        ),
        "orientation": orientation.OrientationBounds(),
    }


def _normalize(score: float, threshold: float, lo: float, hi: float) -> float:
    """Map a raw anomaly score onto 0-1 with the decision threshold pinned at 0.5.

    A plain min-max over the validation range is technically fine but reads badly on a
    gauge: because the worst defects score far above the threshold, the threshold lands
    near 0.1 and every good part pins to the left edge. This piecewise-linear map is
    strictly monotonic (it never reorders two parts, and never moves one across the
    verdict boundary) and makes the dial legible: below 0.5 passes, above 0.5 fails.
    The raw score is stored and displayed alongside it.
    """
    score, threshold = float(score), float(threshold)
    lo, hi = float(lo), float(hi)
    lo = min(lo, threshold)
    hi = max(hi, threshold)
    if score == threshold:
        return 0.5
    if score < threshold:
        denom = threshold - lo
        if denom <= 0:  # degenerate range: nothing to interpolate over
            return 0.5
        return float(min(max(0.5 * (score - lo) / denom, 0.0), 0.5))
    denom = hi - threshold
    if denom <= 0:
        return 1.0
    return float(min(max(0.5 + 0.5 * (score - threshold) / denom, 0.5), 1.0))


def run_inspection(
    db: Session,
    raw: bytes,
    filename: str,
    profile: ProductProfile,
    engine: InferenceEngine | None = None,
    threshold_override: float | None = None,
) -> Inspection:
    eng = engine or get_engine(profile.id)
    source = storage.decode_image(raw)
    prepared = imaging.prepare(source)
    image = prepared.image_bgr          # square; geometry matches the training domain
    h, w = image.shape[:2]

    t0 = time.perf_counter()
    result = eng.predict(image)
    latency_ms = int((time.perf_counter() - t0) * 1000)

    th = _thresholds(result.engine, profile.id)
    image_threshold = float(threshold_override) if threshold_override is not None \
        else th["image_threshold"]

    pp = postprocess.process(
        image_bgr=image,
        anomaly_map=result.anomaly_map,
        pixel_threshold=th["pixel_threshold"],
        score_min=th["score_min"],
        score_max=th["score_max"],
        min_area=profile.min_defect_area or settings.min_defect_area,
        overlay_alpha=settings.overlay_alpha,
        colormap=settings.colormap,
    )

    cal: DomainCalibration = th["cal"]
    if threshold_override is not None:
        cal = replace(cal, image_threshold=image_threshold)

    # Orientation is judged before the anomaly verdict: a recognisable part that is
    # merely misplaced must be sent back for repositioning, not reported as defective.
    image_flags = list(prepared.flags)
    misaligned = orientation.check(image, th["orientation"])
    if misaligned is not None:
        image_flags.append(misaligned)

    verdict, flags = decide(
        score=result.anomaly_score,
        area_ratio=pp.defect_area_ratio,
        cal=cal,
        image_flags=image_flags,
    )
    normalized = _normalize(result.anomaly_score, image_threshold,
                            th["score_min"], th["score_max"])
    normalized_threshold = 0.5  # by construction, see _normalize

    _token, outdir = storage.new_inspection_dir()
    storage.write_png(outdir / "original.png", image)
    storage.write_png(outdir / "heatmap.png", pp.heatmap_bgr)
    storage.write_png(outdir / "overlay.png", pp.overlay_bgr)
    storage.write_png(outdir / "mask.png", pp.mask_gray)

    rec = Inspection(
        filename=filename,
        original_path=str(outdir / "original.png"),
        heatmap_path=str(outdir / "heatmap.png"),
        overlay_path=str(outdir / "overlay.png"),
        mask_path=str(outdir / "mask.png"),
        anomaly_score=float(result.anomaly_score),
        normalized_score=round(normalized, 6),
        image_threshold=image_threshold,
        normalized_threshold=round(normalized_threshold, 6),
        pixel_threshold=th["pixel_threshold"],
        verdict=verdict,
        latency_ms=latency_ms,
        image_w=w,
        image_h=h,
        defect_count=len(pp.defects),
        defect_area_px=pp.defect_area_px,
        defect_area_ratio=pp.defect_area_ratio,
        engine=result.engine,
        profile_id=profile.id,
        model_id=th["model_id"],
        flags_json=json.dumps([f.as_dict() for f in flags]),
        source_w=prepared.original_w,
        source_h=prepared.original_h,
        cropped=prepared.cropped,
    )
    rec.defects = [
        Defect(x=d.x, y=d.y, w=d.w, h=d.h, area_px=d.area_px, confidence=d.confidence)
        for d in pp.defects
    ]
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec

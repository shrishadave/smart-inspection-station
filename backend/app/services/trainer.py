"""PatchCore training, calibration, evaluation and registration.

Runs in a background thread. Torch/Anomalib are imported lazily inside the thread so
the API process stays light until a run is actually requested.

Discipline enforced here:

  * The validation split is carved from the test split with a FIXED seed. Anomalib's
    ``MVTecAD`` default is ``ValSplitMode.SAME_AS_TEST``, which would calibrate on the
    very images used to report results.
  * The image threshold and the pixel threshold are calibrated INDEPENDENTLY, both on
    validation only.
  * Test metrics are computed at those frozen thresholds; the test split never
    influences a threshold.
  * **Calibration runs through the exported model, via the same TorchInferencer the
    API serves with.** Anomalib's training transform uses ``antialias=True`` while its
    export transform uses ``antialias=False``; calibrating on the training path and
    serving on the export path shifts borderline scores and flips verdicts. Calibrating
    on the serving path removes that train/serve skew by construction.
"""
from __future__ import annotations

import json
import os
import time
import threading
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from lightning.pytorch import Callback

from app.config import settings
from app.db.models import ModelRecord
from app.db.session import SessionLocal
from app.schemas.model import TrainRequest
from app.services import training_state
from app.services.calibration import (
    domain_bounds, f1_optimal_threshold, image_metrics_at, pixel_threshold_from_masks,
)
from app.services import orientation as orient
from app.services import postprocess
from app.services.evaluation import policy_metrics
from app.services.splits import DEFAULT_VAL_NORMAL_FRACTION, SplitRecord, build_splits
from app.services.verdict import DomainCalibration, decide

_thread: threading.Thread | None = None


class _RestrictFitSet(Callback):
    """Fit the memory bank on the fit split only.

    Must run as a Callback: Lightning calls ``datamodule.setup()`` itself during
    ``fit()``, which rebuilds ``train_data`` and would silently discard any filtering
    done beforehand - so the held-out validation normals would end up memorised after
    all, and the normal score range would look far tighter than it really is.
    """

    def __init__(self, fit_paths: list[str], limit: int | None = None) -> None:
        self.keep = {str(Path(p).resolve()).lower() for p in fit_paths}
        self.limit = limit

    def setup(self, trainer, pl_module, stage: str) -> None:  # noqa: ANN001, ARG002
        dm = getattr(trainer, "datamodule", None)
        data = getattr(dm, "train_data", None)
        if data is None:
            return
        df = data.samples
        mask = df["image_path"].map(lambda p: str(Path(p).resolve()).lower() in self.keep)
        df = df[mask].reset_index(drop=True)
        if self.limit and self.limit < len(df):
            df = df.iloc[: self.limit].reset_index(drop=True)
        data.samples = df
        training_state.update(
            message=f"Memory bank will be fitted on {len(df)} held-in normal images",
        )


def launch_training(profile_id: int, req: TrainRequest | None = None) -> None:
    """Train ONE product profile. Serialized: this CPU fits one model at a time."""
    global _thread
    training_state.begin(profile_id=profile_id)
    _thread = threading.Thread(
        target=_run, args=(profile_id, req or TrainRequest()), daemon=True,
        name=f"patchcore-train-p{profile_id}",
    )
    _thread.start()


# ---------------------------------------------------------------------------
# Collection through the SERVING path
# ---------------------------------------------------------------------------
_STAGE_RANGE = {"calibrate": (0.55, 0.80), "evaluate": (0.80, 0.93)}


def _progress(stage: str, frac: float) -> float:
    lo, hi = _STAGE_RANGE.get(stage, (0.0, 1.0))
    return lo + (hi - lo) * min(max(frac, 0.0), 1.0)


def _to_numpy(x: Any) -> np.ndarray:
    if hasattr(x, "detach"):
        x = x.detach().cpu()
    if hasattr(x, "numpy"):
        x = x.numpy()
    return np.asarray(x)


def _collect_via_inferencer(
    inferencer: Any, records: list[SplitRecord], stage: str, want_masks: bool = False,
) -> dict[str, Any]:
    """Score a split with the exported model, reading images exactly as the API does.

    The API decodes an upload to full-resolution BGR and hands RGB to the inferencer;
    this mirrors that, so calibration sees the same numbers inference will produce.
    """
    from app.services.inference import _unpack_prediction

    scores: list[float] = []
    labels: list[int] = []
    amaps: list[np.ndarray] = []
    mask_pairs: list[tuple[np.ndarray, np.ndarray]] = []
    shapes: list[tuple[int, int]] = []

    total = len(records)
    for i, rec in enumerate(records):
        bgr = cv2.imread(rec.path, cv2.IMREAD_COLOR)
        if bgr is None:
            raise RuntimeError(f"Could not read image: {rec.path}")
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)

        pred = inferencer.predict(image=rgb)
        score, amap = _unpack_prediction(pred)

        scores.append(float(score))
        labels.append(int(rec.label))
        shapes.append((bgr.shape[0], bgr.shape[1]))

        # The anomaly map is always kept: defect AREA is needed to replay the
        # deployed verdict, not just to calibrate pixel thresholds. (Collecting it
        # only when masks were requested left the test split with no verdicts at
        # all, and every reported figure silently zero.)
        amaps.append(amap)

        if want_masks:
            if rec.mask_path and Path(rec.mask_path).is_file():
                m = cv2.imread(rec.mask_path, cv2.IMREAD_GRAYSCALE)
                mask = (m > 0).astype(np.uint8) if m is not None else None
            else:
                # A normal image has no defect pixels anywhere.
                mask = np.zeros(amap.shape, dtype=np.uint8)
            if mask is not None:
                a = amap
                if a.shape != mask.shape:
                    # Resize the MAP to the mask, never drop the pair: silently
                    # skipping would leave pixel calibration with no data at all.
                    a = cv2.resize(a, (mask.shape[1], mask.shape[0]),
                                   interpolation=cv2.INTER_LINEAR)
                mask_pairs.append((a, mask))

        if total:
            training_state.update(
                progress=_progress(stage, (i + 1) / total),
                message=f"{stage}: image {i + 1}/{total}",
            )

    return {
        "scores": np.asarray(scores, dtype=np.float64),
        "labels": np.asarray(labels, dtype=np.int32),
        "amaps": amaps,
        "cal_amaps": [a for a, _m in mask_pairs],
        "gt_masks": [m for _a, m in mask_pairs],
        "shapes": shapes,
    }


def _verdicts_for(
    collected: dict[str, Any], cal: DomainCalibration, pixel_threshold: float,
    score_min: float, score_max: float, min_area: int,
) -> tuple[list[str], np.ndarray]:
    """Replay the DEPLOYED decision rule over a scored split.

    Metrics are computed from these verdicts rather than from a threshold comparison,
    so a reported number cannot drift away from the policy the station ships.
    """
    verdicts: list[str] = []
    areas: list[float] = []
    for amap, (h, w), score in zip(
        collected["amaps"], collected["shapes"], collected["scores"], strict=False,
    ):
        resized = postprocess.resize_map_to(amap, h, w)
        mask = postprocess.build_mask(resized, pixel_threshold)
        defects = postprocess.extract_defects(mask, resized, min_area, score_min, score_max)
        area = sum(d.area_px for d in defects) / float(h * w)
        areas.append(area)
        verdicts.append(decide(float(score), area, cal)[0])
    return verdicts, np.asarray(areas, dtype=np.float64)


def _area_ratios(
    amaps: list[np.ndarray], shapes: list[tuple[int, int]], pixel_threshold: float,
    score_min: float, score_max: float,
) -> np.ndarray:
    """Defect-area ratio per image, using the same steps as the inspection pipeline.

    This has to match ``postprocess.process`` (threshold -> morphology -> contours ->
    min-area filter), otherwise the out-of-scope gate would be calibrated against a
    quantity the running system never actually computes.
    """
    out: list[float] = []
    for amap, (h, w) in zip(amaps, shapes, strict=False):
        resized = postprocess.resize_map_to(amap, h, w)
        mask = postprocess.build_mask(resized, pixel_threshold)
        defects = postprocess.extract_defects(
            mask, resized, settings.min_defect_area, score_min, score_max,
        )
        out.append(sum(d.area_px for d in defects) / float(h * w))
    return np.asarray(out, dtype=np.float64)


PROBE_ANGLES = (2.0, 5.0, 8.0, 10.0, 15.0, 20.0, 30.0)
PROBE_IMAGES = 8
PROBE_PASS_RATE = 0.9
TOLERANCE_FLOOR, TOLERANCE_CEILING = 5.0, 30.0


def _rotate_reflect(img: np.ndarray, deg: float) -> np.ndarray:
    """Rotate without introducing black corners, which would be anomalous themselves."""
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), deg, 1.0)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REFLECT_101)


def _calibrate_orientation(
    inferencer: Any, reference: list[SplitRecord], val_normals: list[SplitRecord],
    image_threshold: float,
) -> orient.OrientationBounds:
    """Measure the supported orientation range from training/validation data only.

    The tolerance is not a guess: validation normals are rotated by increasing angles
    and scored, and the supported range is the largest angle at which the model still
    passes them. The held-out test split is never involved.
    """
    from app.services.inference import _unpack_prediction

    descs = []
    for rec in reference[:60]:
        img = cv2.imread(rec.path, cv2.IMREAD_COLOR)
        if img is not None:
            descs.append(orient.describe(img))
    summary = orient.summarise(descs)

    if summary["n"] == 0 or summary["elongation_mean"] < orient.MIN_ELONGATION:
        return orient.OrientationBounds(
            enabled=False,
            angle_center=summary.get("angle_center", 0.0),
            area_frac_mean=summary.get("area_frac_mean", 0.0),
            elongation_mean=summary.get("elongation_mean", 1.0),
            n_reference=int(summary["n"]),
            source="disabled: silhouette has no reliable principal axis "
                   "(rotationally symmetric part)",
        )

    # Probe only normals that pass when correctly aligned. A validation normal that
    # already scores above the threshold at 0 degrees can never "still pass", so
    # including it would make the probe bail out immediately and report the floor
    # regardless of how rotation-tolerant the model actually is.
    baseline: list[SplitRecord] = []
    for rec in [r for r in val_normals if r.label == 0]:
        img = cv2.imread(rec.path, cv2.IMREAD_COLOR)
        if img is None:
            continue
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        score, _ = _unpack_prediction(inferencer.predict(image=rgb))
        if float(score) < image_threshold:
            baseline.append(rec)
        if len(baseline) >= PROBE_IMAGES:
            break

    tolerance = TOLERANCE_FLOOR
    if not baseline:
        training_state.update(
            message="orientation probe skipped: no validation normal passes when "
                    "aligned, so rotation tolerance cannot be measured",
        )
    for angle in PROBE_ANGLES:
        if not baseline:
            break
        passed = 0
        for rec in baseline:
            img = cv2.imread(rec.path, cv2.IMREAD_COLOR)
            if img is None:
                continue
            rgb = cv2.cvtColor(_rotate_reflect(img, angle), cv2.COLOR_BGR2RGB)
            score, _amap = _unpack_prediction(inferencer.predict(image=rgb))
            passed += int(float(score) < image_threshold)
        rate = passed / len(baseline)
        training_state.update(
            message=f"orientation probe: {angle:.0f} deg -> {rate * 100:.0f}% of "
                    f"{len(baseline)} aligned-and-passing validation normals still pass",
        )
        if rate >= PROBE_PASS_RATE:
            tolerance = angle
        else:
            break

    enforced = float(min(max(tolerance, TOLERANCE_FLOOR), TOLERANCE_CEILING))
    floored = enforced > tolerance
    return orient.OrientationBounds(
        enabled=True,
        angle_center=summary["angle_center"],
        tolerance_deg=enforced,
        measured_tolerance_deg=float(tolerance),
        area_frac_mean=summary["area_frac_mean"],
        elongation_mean=summary["elongation_mean"],
        n_reference=int(summary["n"]),
        source=(
            f"measured on {len(baseline)} validation normals rotated through "
            f"{PROBE_ANGLES[0]:.0f}-{PROBE_ANGLES[-1]:.0f} degrees; the model held up "
            f"to {tolerance:.0f} deg"
            + (f", but +/-{enforced:.0f} deg is enforced because the angle estimate "
               f"itself is only accurate to a degree or two - inside that gap a "
               f"correctly placed part may still be misjudged" if floored else "")
        ),
    )


def _score_with_existing_model(
    artifact: str, records: list[SplitRecord],
) -> dict[str, Any] | None:
    """Score a split with an already-trained model, for a like-for-like comparison."""
    from app.services.inference import PatchCoreEngine

    if not Path(artifact).is_file():
        return None
    try:
        eng = PatchCoreEngine(Path(artifact), {})
    except Exception:  # noqa: BLE001 - a broken incumbent must not abort training
        return None
    from app.services.inference import _unpack_prediction

    scores, labels = [], []
    for rec in records:
        img = cv2.imread(rec.path, cv2.IMREAD_COLOR)
        if img is None:
            continue
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        with eng._lock:  # noqa: SLF001 - same process, same guard
            pred = eng._inferencer.predict(image=rgb)  # noqa: SLF001
        sc, _ = _unpack_prediction(pred)
        scores.append(float(sc))
        labels.append(int(rec.label))
    if not scores:
        return None
    from app.services.evaluation import auroc_with_ci

    return auroc_with_ci(np.asarray(scores), np.asarray(labels)).as_dict()



def _resolve_artifact(exported: Any, run_dir: Path) -> Path:
    """Engine.export returns a path in most versions; fall back to a search."""
    if exported:
        p = Path(str(exported))
        if p.is_file():
            return p
        if p.is_dir():
            found = sorted(p.rglob("*.pt"))
            if found:
                return found[0]
    found = sorted(run_dir.rglob("*.pt"))
    if not found:
        raise FileNotFoundError(f"No exported .pt artifact under {run_dir}")
    return found[0]


# ---------------------------------------------------------------------------
# Main run
# ---------------------------------------------------------------------------
def _train_one(
    *, ratio: float, profile_id: int, profile_name: str, category: str, backbone: str,
    layers: list[str], image_size: int, splits: Any, root: Path, req: TrainRequest,
    seed: int,
) -> dict[str, Any]:
    """Fit, calibrate and evaluate ONE candidate on validation. No test data is read."""
    from anomalib.data import MVTecAD
    from anomalib.data.utils import ValSplitMode
    from anomalib.deploy import ExportType, TorchInferencer
    from anomalib.engine import Engine
    from anomalib.models import Patchcore

    training_state.update("fit", 0.06,
                          f"{profile_name}: fitting PatchCore (coreset {ratio})")

    datamodule = MVTecAD(
        root=root, category=category,
        train_batch_size=settings.train_batch_size,
        eval_batch_size=settings.eval_batch_size,
        num_workers=settings.num_workers,
        val_split_mode=ValSplitMode.FROM_TEST,
        val_split_ratio=settings.val_split_ratio, seed=seed,
    )
    model = Patchcore(backbone=backbone, layers=layers,
                      coreset_sampling_ratio=ratio, post_processor=False)
    run_dir = (settings.models_dir / f"p{profile_id}-{category}"
               / f"{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-cs{ratio}")
    run_dir.mkdir(parents=True, exist_ok=True)

    callbacks: list[Callback] = [
        _RestrictFitSet([r.path for r in splits.fit], req.max_train_images),
    ]
    engine = Engine(callbacks=callbacks, accelerator="cpu", devices=1, max_epochs=1,
                    default_root_dir=str(run_dir), logger=False,
                    enable_progress_bar=False)

    t0 = time.perf_counter()
    engine.fit(model=model, datamodule=datamodule)
    fit_seconds = time.perf_counter() - t0

    bank = getattr(getattr(model, "model", None), "memory_bank", None)
    bank_shape = tuple(bank.shape) if bank is not None else None
    bank_mb = (float(bank.numel() * bank.element_size()) / 1e6) if bank is not None else 0.0

    training_state.update("export", 0.52, f"coreset {ratio}: exporting")
    exported = engine.export(model=model, export_type=ExportType.TORCH,
                             export_root=str(run_dir))
    artifact = _resolve_artifact(exported, run_dir)
    inferencer = TorchInferencer(path=str(artifact), device="cpu")

    # ---- calibration: VALIDATION ONLY ------------------------------------
    training_state.update("calibrate", 0.56,
                          f"coreset {ratio}: scoring {len(splits.val)} validation images")
    val = _collect_via_inferencer(inferencer, splits.val, "calibrate", want_masks=True)

    img_fit = f1_optimal_threshold(val["scores"], val["labels"])
    px_fit = pixel_threshold_from_masks(val["cal_amaps"], val["gt_masks"])
    score_min = float(np.min(val["scores"])) if val["scores"].size else 0.0
    score_max = float(np.max(val["scores"])) if val["scores"].size else 1.0
    if score_max <= score_min:
        score_max = score_min + 1.0

    val_areas = _area_ratios(val["amaps"], val["shapes"], px_fit.threshold,
                             score_min, score_max)
    bounds = domain_bounds(val["scores"], val["labels"], val_areas, img_fit.threshold)
    cal = DomainCalibration(
        image_threshold=img_fit.threshold,
        review_low=bounds.review_low, review_high=bounds.review_high,
        ood_score_threshold=bounds.ood_score_threshold,
        ood_area_threshold=bounds.ood_area_threshold,
    )

    min_area = req.min_defect_area or settings.min_defect_area
    val_verdicts, _ = _verdicts_for(val, cal, px_fit.threshold, score_min, score_max,
                                    min_area)
    val_policy = policy_metrics(val["scores"], val["labels"], val_verdicts,
                                img_fit.threshold)

    # ---- orientation, measured on fit + validation normals ----------------
    training_state.update("calibrate", 0.76, f"coreset {ratio}: probing orientation")
    ob = _calibrate_orientation(
        inferencer, splits.fit + [r for r in splits.val if r.label == 0],
        [r for r in splits.val if r.label == 0], img_fit.threshold,
    )

    # ---- latency, measured on validation ---------------------------------
    lat: list[float] = []
    for rec in splits.val[:10]:
        img = cv2.imread(rec.path, cv2.IMREAD_COLOR)
        if img is None:
            continue
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        t = time.perf_counter()
        inferencer.predict(image=rgb)
        lat.append((time.perf_counter() - t) * 1000.0)

    return {
        "ratio": ratio, "artifact": artifact, "run_dir": run_dir,
        "img_fit": img_fit, "px_fit": px_fit, "bounds": bounds, "cal": cal,
        "score_min": score_min, "score_max": score_max,
        "val_policy": val_policy, "orientation": ob,
        "fit_seconds": round(fit_seconds, 1),
        "memory_bank": {"shape": list(bank_shape) if bank_shape else None,
                        "megabytes": round(bank_mb, 2)},
        "latency_ms": round(float(np.median(lat)), 1) if lat else None,
        "image_size": image_size, "backbone": backbone, "layers": layers,
        "inferencer": inferencer,
    }


def _run(profile_id: int, req: TrainRequest) -> None:
    try:
        os.environ.setdefault("TRUST_REMOTE_CODE", "1")  # to load our own export

        from anomalib.data import MVTecAD
        from anomalib.data.utils import ValSplitMode

        from app.db.models import ProductProfile
        from app.services import profiles as profile_svc

        with SessionLocal() as db:
            profile = db.get(ProductProfile, profile_id)
            if profile is None:
                raise ValueError(f"No product profile with id {profile_id}")
            category = req.category or profile.category
            backbone = req.backbone or profile.backbone
            image_size = int(req.image_size or profile.image_size)
            layers = profile.layer_list or list(settings.layers)
            profile_name = profile.name
            dataset = profile_svc.dataset_dir(profile)
            default_ratio = float(req.coreset_sampling_ratio or profile.coreset_ratio)
            incumbent = profile_svc.active_model(db, profile_id)
            incumbent_info = (
                {"id": incumbent.id, "artifact": incumbent.artifact_path,
                 "coreset": incumbent.coreset_ratio}
                if incumbent else None
            )

        root = dataset.parent
        if not dataset.is_dir():
            raise FileNotFoundError(
                f"Dataset not found at {dataset}. Run "
                f"scripts/fetch_mvtec.py <root> {category} first."
            )

        seed = settings.seed
        frac = (req.val_normal_fraction if req.val_normal_fraction is not None
                else DEFAULT_VAL_NORMAL_FRACTION)

        training_state.update("prepare", 0.02,
                              f"Loading '{profile_name}' ({category}) from {root}")
        base_dm = MVTecAD(
            root=root, category=category, train_batch_size=settings.train_batch_size,
            eval_batch_size=settings.eval_batch_size, num_workers=settings.num_workers,
            val_split_mode=ValSplitMode.FROM_TEST,
            val_split_ratio=settings.val_split_ratio, seed=seed,
        )
        base_dm.setup()
        splits = build_splits(base_dm, val_normal_fraction=frac, seed=seed)
        counts = splits.counts()
        training_state.update(
            "prepare", 0.05,
            f"Disjoint splits (seed {seed}): fit={counts['fit']} "
            f"val={counts['val']} ({counts['val_normal']}N/{counts['val_anomalous']}A, "
            f"{counts['val_normals_from_train']} normals held out of training) "
            f"test={counts['test']} - untouched",
        )

        ratios = [float(r) for r in (req.coreset_candidates or [default_ratio])]
        results = []
        for ratio in ratios:
            results.append(_train_one(
                ratio=ratio, profile_id=profile_id, profile_name=profile_name,
                category=category, backbone=backbone, layers=layers,
                image_size=image_size, splits=splits, root=root, req=req, seed=seed,
            ))

        # ---- incumbent on the SAME validation split, for a fair comparison ----
        incumbent_val_auroc = None
        if incumbent_info:
            training_state.update("calibrate", 0.80,
                                  "Scoring the current model on the same validation split")
            incumbent_val_auroc = _score_with_existing_model(
                incumbent_info["artifact"], splits.val)

        # ---- selection, on VALIDATION ONLY -----------------------------------
        def rank(r: dict[str, Any]) -> tuple:
            a = r["val_policy"].auroc.get("auroc", 0.0)
            return (a, r["val_policy"].f1, -r["val_policy"].review_rate)

        best = max(results, key=rank)
        best_auroc = best["val_policy"].auroc.get("auroc", 0.0)
        inc_auroc = (incumbent_val_auroc or {}).get("auroc")
        beats_incumbent = inc_auroc is None or best_auroc >= inc_auroc

        comparison = {
            "selected_coreset": best["ratio"],
            "selection_basis": "validation AUROC, then validation F1, then review rate",
            "incumbent_model_id": incumbent_info["id"] if incumbent_info else None,
            "incumbent_val_auroc": incumbent_val_auroc,
            "candidates": [
                {"coreset_ratio": r["ratio"],
                 "val_auroc": r["val_policy"].auroc,
                 "val_f1": r["val_policy"].f1,
                 "val_coverage": r["val_policy"].coverage,
                 "val_review_rate": r["val_policy"].review_rate,
                 "fit_seconds": r["fit_seconds"],
                 "latency_ms": r["latency_ms"],
                 "memory_bank": r["memory_bank"]}
                for r in results
            ],
        }
        training_state.update(
            "evaluate", 0.82,
            f"Validation winner: coreset {best['ratio']} (AUROC {best_auroc}); "
            f"incumbent {inc_auroc if inc_auroc is not None else 'n/a'}",
        )

        # ---- decisions are now locked: ONLY NOW is the test split read -------
        activate_best = bool(req.activate) and beats_incumbent
        test_policy = None
        if activate_best:
            training_state.update("evaluate", 0.86,
                                  "Decisions locked - evaluating the held-out test split")
            test = _collect_via_inferencer(best["inferencer"], splits.test, "evaluate")
            min_area = req.min_defect_area or settings.min_defect_area
            tv, _ = _verdicts_for(test, best["cal"], best["px_fit"].threshold,
                                  best["score_min"], best["score_max"], min_area)
            test_policy = policy_metrics(test["scores"], test["labels"], tv,
                                         best["img_fit"].threshold)

        # ---- register every candidate; activate at most one ------------------
        model_ids: dict[float, int] = {}
        with SessionLocal() as db:
            from sqlalchemy import update as sa_update

            if activate_best:
                db.execute(sa_update(ModelRecord)
                           .where(ModelRecord.profile_id == profile_id)
                           .values(is_active=False))
            for r in results:
                is_winner = r is best
                metrics: dict[str, Any] = {
                    "validation": {
                        "image_threshold": r["img_fit"].threshold,
                        "image_f1": r["img_fit"].f1,
                        "image_precision": r["img_fit"].precision,
                        "image_recall": r["img_fit"].recall,
                        "image_method": r["img_fit"].method,
                        "pixel_threshold": r["px_fit"].threshold,
                        "pixel_f1": r["px_fit"].f1,
                        "pixel_method": r["px_fit"].method,
                        "n_images": int(r["val_policy"].n),
                        "policy": r["val_policy"].as_dict(),
                    },
                    "test": (test_policy.as_dict() if (is_winner and test_policy) else {}),
                    "domain": {
                        "review_low": r["bounds"].review_low,
                        "review_high": r["bounds"].review_high,
                        "classes_separable": r["bounds"].separable,
                        "max_normal_score": r["bounds"].max_normal_score,
                        "min_anomalous_score": r["bounds"].min_anomalous_score,
                        "max_defect_area_ratio": r["bounds"].max_anomalous_area,
                        "ood_score_threshold": r["bounds"].ood_score_threshold,
                        "ood_area_threshold": r["bounds"].ood_area_threshold,
                    },
                    "profile": {"id": profile_id, "name": profile_name,
                                "category": category},
                    "split": {**counts, "seed": seed,
                              "val_normal_fraction": frac,
                              "disjoint_verified": True,
                              "val_split_mode": "held-out train normals + from_test"},
                    "resources": {"fit_seconds": r["fit_seconds"],
                                  "latency_ms": r["latency_ms"],
                                  "memory_bank": r["memory_bank"]},
                    "comparison": comparison if is_winner else {},
                    "note": (
                        "Thresholds and the orientation range were fitted on the "
                        "validation split only. Validation normals were held out of "
                        "the memory-bank fit. The test split was read only after the "
                        "model was selected."
                    ),
                }
                rec = ModelRecord(
                    profile_id=profile_id,
                    name=f"patchcore-{backbone}-{category}-cs{r['ratio']}-"
                         f"{r['run_dir'].name}",
                    backbone=backbone, layers="+".join(layers), category=category,
                    image_size=image_size, coreset_ratio=r["ratio"],
                    train_image_count=counts["fit"],
                    val_image_count=counts["val"],
                    test_image_count=counts["test"],
                    image_threshold=float(r["img_fit"].threshold),
                    pixel_threshold=float(r["px_fit"].threshold),
                    score_min=r["score_min"], score_max=r["score_max"],
                    review_low=r["bounds"].review_low,
                    review_high=r["bounds"].review_high,
                    ood_score_threshold=r["bounds"].ood_score_threshold,
                    ood_area_threshold=r["bounds"].ood_area_threshold,
                    metrics_json=json.dumps(metrics),
                    orientation_json=json.dumps(r["orientation"].as_dict()),
                    artifact_path=str(r["artifact"]),
                    is_active=bool(is_winner and activate_best),
                )
                db.add(rec)
                db.flush()
                model_ids[r["ratio"]] = rec.id
            db.commit()

        from app.services import inference
        inference.reset_engine(profile_id)

        winner_id = model_ids[best["ratio"]]
        if activate_best and test_policy:
            msg = (f"{profile_name}: model #{winner_id} active (coreset "
                   f"{best['ratio']}) - test AUROC "
                   f"{test_policy.auroc.get('auroc')} "
                   f"[{test_policy.auroc.get('ci_low')}-{test_policy.auroc.get('ci_high')}], "
                   f"F1 {test_policy.f1}, coverage {test_policy.coverage}")
        elif not beats_incumbent:
            msg = (f"{profile_name}: kept model #{incumbent_info['id']}. Best candidate "
                   f"(coreset {best['ratio']}, val AUROC {best_auroc}) did not beat the "
                   f"incumbent (val AUROC {inc_auroc}). Candidates registered inactive.")
        else:
            msg = (f"{profile_name}: candidates registered inactive. Validation winner: "
                   f"coreset {best['ratio']} (AUROC {best_auroc}).")
        training_state.finish(winner_id, msg)

    except Exception as exc:  # noqa: BLE001
        training_state.fail(f"{type(exc).__name__}: {exc}")
        traceback.print_exc()


def recalibrate_orientation(model_id: int) -> dict[str, Any]:
    """Re-measure one model's supported orientation range, without retraining.

    Orientation is a property of an already-fitted model measured on validation
    data, so it can be refreshed independently. Nothing else about the model
    changes, and the held-out test split is not read.
    """
    os.environ.setdefault("TRUST_REMOTE_CODE", "1")
    from anomalib.data import MVTecAD
    from anomalib.data.utils import ValSplitMode
    from anomalib.deploy import TorchInferencer

    from app.db.models import ProductProfile
    from app.services import profiles as profile_svc

    with SessionLocal() as db:
        rec = db.get(ModelRecord, model_id)
        if rec is None:
            raise ValueError(f"No model with id {model_id}")
        profile = db.get(ProductProfile, rec.profile_id)
        dataset = profile_svc.dataset_dir(profile)
        category, artifact = profile.category, rec.artifact_path
        threshold = rec.image_threshold
        frac = DEFAULT_VAL_NORMAL_FRACTION

    dm = MVTecAD(
        root=dataset.parent, category=category,
        train_batch_size=settings.train_batch_size,
        eval_batch_size=settings.eval_batch_size, num_workers=settings.num_workers,
        val_split_mode=ValSplitMode.FROM_TEST,
        val_split_ratio=settings.val_split_ratio, seed=settings.seed,
    )
    dm.setup()
    splits = build_splits(dm, val_normal_fraction=frac, seed=settings.seed)

    inferencer = TorchInferencer(path=str(artifact), device="cpu")
    bounds = _calibrate_orientation(
        inferencer, splits.fit + [r for r in splits.val if r.label == 0],
        [r for r in splits.val if r.label == 0], threshold,
    )
    with SessionLocal() as db:
        rec = db.get(ModelRecord, model_id)
        rec.orientation_json = json.dumps(bounds.as_dict())
        db.commit()
    from app.services import inference
    inference.reset_engine()
    return bounds.as_dict()


def reevaluate_on_test(model_id: int) -> dict[str, Any]:
    """Recompute a locked model's HELD-OUT TEST metrics under the deployed policy.

    For a model trained before per-policy reporting existed, the stored numbers
    describe a binary rule the station no longer runs. Nothing about the model or its
    thresholds changes here - only the measurement.

    Validation is deliberately NOT recomputed. A model fitted on the full training set
    has memorised the images that the current split designates as validation normals,
    so scoring it on them would report a normal range far tighter than reality. The
    test split is disjoint from everything and remains a fair measurement.
    """
    os.environ.setdefault("TRUST_REMOTE_CODE", "1")
    from anomalib.data import MVTecAD
    from anomalib.data.utils import ValSplitMode
    from anomalib.deploy import TorchInferencer

    from app.db.models import ProductProfile
    from app.services import profiles as profile_svc

    with SessionLocal() as db:
        rec = db.get(ModelRecord, model_id)
        if rec is None:
            raise ValueError(f"No model with id {model_id}")
        profile = db.get(ProductProfile, rec.profile_id)
        dataset = profile_svc.dataset_dir(profile)
        category = profile.category
        min_area = profile.min_defect_area or settings.min_defect_area
        cal = DomainCalibration(
            image_threshold=rec.image_threshold,
            review_low=rec.review_low, review_high=rec.review_high,
            ood_score_threshold=rec.ood_score_threshold,
            ood_area_threshold=rec.ood_area_threshold,
        )
        artifact, px = rec.artifact_path, rec.pixel_threshold
        smin, smax = rec.score_min, rec.score_max

    dm = MVTecAD(
        root=dataset.parent, category=category,
        train_batch_size=settings.train_batch_size,
        eval_batch_size=settings.eval_batch_size, num_workers=settings.num_workers,
        val_split_mode=ValSplitMode.FROM_TEST,
        val_split_ratio=settings.val_split_ratio, seed=settings.seed,
    )
    dm.setup()
    splits = build_splits(dm, seed=settings.seed)

    inferencer = TorchInferencer(path=str(artifact), device="cpu")
    test = _collect_via_inferencer(inferencer, splits.test, "evaluate")
    verdicts, _ = _verdicts_for(test, cal, px, smin, smax, min_area)
    metrics = policy_metrics(test["scores"], test["labels"], verdicts,
                             cal.image_threshold)

    with SessionLocal() as db:
        rec = db.get(ModelRecord, model_id)
        payload = json.loads(rec.metrics_json or "{}")
        payload["test"] = metrics.as_dict()
        payload.setdefault("note", "")
        payload["note"] = (
            (payload["note"] + " ") if payload["note"] else ""
        ) + (
            "Test metrics were recomputed under the deployed four-state policy after "
            "the model was locked. Validation was not recomputed: this model was "
            "fitted on the images the current split designates as validation normals."
        )
        rec.metrics_json = json.dumps(payload)
        db.commit()
    from app.services import inference
    inference.reset_engine()
    return metrics.as_dict()

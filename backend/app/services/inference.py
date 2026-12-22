"""Inference engines.

Two engines implement one interface:

  * ``PatchCoreEngine`` - the real thing: Anomalib PatchCore exported to TorchScript-ish
    ``.pt`` and run through Anomalib's ``TorchInferencer`` on CPU.
  * ``DemoEngine``      - a deterministic, classical-CV stand-in used for UI work and
    tests so the frontend is never blocked on a trained model.

Hard rule: the demo engine is NEVER a silent fallback. If the app is configured for
``patchcore`` and no trained model is available, inference raises
``EngineUnavailable`` and the API answers 503. Every result records which engine ran.
"""
from __future__ import annotations

import logging
import os
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import cv2
import numpy as np

from app.config import settings

log = logging.getLogger("sis.inference")


class EngineUnavailable(RuntimeError):
    """Raised when the requested engine cannot serve predictions."""


@dataclass
class InferenceResult:
    anomaly_score: float          # raw image-level score
    anomaly_map: np.ndarray       # 2-D float32, any resolution
    engine: str                   # "patchcore" | "demo"


class InferenceEngine(Protocol):
    name: str

    def predict(self, image_bgr: np.ndarray) -> InferenceResult: ...
    def info(self) -> dict[str, Any]: ...


# --------------------------------------------------------------------------
# Demo engine
# --------------------------------------------------------------------------
class DemoEngine:
    """Deterministic saliency-style anomaly map from classical CV.

    This is NOT anomaly detection - it is a stand-in that produces plausible,
    stable heatmaps so UI and API behaviour can be developed and tested without
    torch. Results are always tagged ``engine="demo"``.
    """

    name = "demo"

    def __init__(self, image_size: int = 256) -> None:
        self.image_size = image_size

    def predict(self, image_bgr: np.ndarray) -> InferenceResult:
        g = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        g = cv2.resize(g, (self.image_size, self.image_size), interpolation=cv2.INTER_AREA)
        blur = cv2.GaussianBlur(g, (0, 0), sigmaX=7)
        resid = cv2.absdiff(g, blur).astype(np.float32)
        grad = cv2.magnitude(
            cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3),
            cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3),
        )
        amap = cv2.GaussianBlur(resid * 0.6 + grad * 0.4, (0, 0), sigmaX=4)
        amap = amap / (float(amap.max()) or 1.0)
        return InferenceResult(
            anomaly_score=float(np.percentile(amap, 99.5)),
            anomaly_map=amap.astype(np.float32),
            engine=self.name,
        )

    def info(self) -> dict[str, Any]:
        return {
            "engine": self.name,
            "real_ai": False,
            "description": "Deterministic classical-CV stand-in (not anomaly detection)",
            "image_size": self.image_size,
        }


# --------------------------------------------------------------------------
# PatchCore engine
# --------------------------------------------------------------------------
class PatchCoreEngine:
    """Anomalib PatchCore inference on CPU via ``TorchInferencer``."""

    name = "patchcore"

    def __init__(
        self, model_path: Path, meta: dict[str, Any] | None = None,
        profile_id: int | None = None, model_id: int | None = None,
    ) -> None:
        self.model_path = Path(model_path)
        self.meta = meta or {}
        self.profile_id = profile_id
        self.model_id = model_id
        if not self.model_path.exists():
            raise EngineUnavailable(f"Model artifact not found: {self.model_path}")
        try:
            # Anomalib refuses to unpickle a checkpoint unless TRUST_REMOTE_CODE=1.
            # The only artifact we ever load is the .pt this app itself exported
            # during training, under data/models - not a third-party download - so
            # opting in is safe here. Set it before the import that reads it.
            os.environ.setdefault("TRUST_REMOTE_CODE", "1")
            from anomalib.deploy import TorchInferencer
        except Exception as exc:  # pragma: no cover - import environment issue
            raise EngineUnavailable(f"Anomalib not importable: {exc}") from exc

        self._lock = threading.Lock()  # TorchInferencer is not thread-safe
        try:
            self._inferencer = TorchInferencer(path=str(self.model_path), device="cpu")
        except Exception as exc:
            raise EngineUnavailable(f"Failed to load PatchCore model: {exc}") from exc

    def predict(self, image_bgr: np.ndarray) -> InferenceResult:
        rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        with self._lock:
            pred = self._inferencer.predict(image=rgb)
        score, amap = _unpack_prediction(pred)
        return InferenceResult(anomaly_score=score, anomaly_map=amap, engine=self.name)

    def info(self) -> dict[str, Any]:
        return {
            "engine": self.name,
            "real_ai": True,
            "description": "Anomalib PatchCore (CPU)",
            "model_path": str(self.model_path),
            "profile_id": self.profile_id,
            "model_id": self.model_id,
            **self.meta,
        }


def _to_numpy(x: Any) -> np.ndarray:
    if hasattr(x, "detach"):
        x = x.detach().cpu().numpy()
    return np.asarray(x)


def _unpack_prediction(pred: Any) -> tuple[float, np.ndarray]:
    """Normalize Anomalib's prediction object across 2.x shapes.

    Anomalib has moved this surface between releases, so pull the two things we
    need defensively rather than trusting one attribute layout.
    """
    score_attr = next(
        (a for a in ("pred_score", "score", "anomaly_score") if getattr(pred, a, None) is not None),
        None,
    )
    map_attr = next(
        (a for a in ("anomaly_map", "heatmap", "pred_mask") if getattr(pred, a, None) is not None),
        None,
    )
    if score_attr is None or map_attr is None:
        raise EngineUnavailable(
            f"Unrecognised Anomalib prediction object: {type(pred)} "
            f"attrs={[a for a in dir(pred) if not a.startswith('_')][:25]}"
        )
    score = float(np.asarray(_to_numpy(getattr(pred, score_attr))).reshape(-1)[0])
    amap = np.squeeze(_to_numpy(getattr(pred, map_attr))).astype(np.float32)
    if amap.ndim == 3:  # (C,H,W) or (H,W,C) -> collapse channel
        amap = amap[0] if amap.shape[0] <= 4 else amap[..., 0]
    return score, amap


# --------------------------------------------------------------------------
# Registry - one engine per product profile
# --------------------------------------------------------------------------
# A station inspecting several products must never serve one product's model for
# another. The cache is therefore keyed by profile id: there is deliberately no way
# to ask for "the" engine any more. Bounded with an LRU so a station with many
# products cannot exhaust memory (each loaded engine is ~50 MB: ResNet18 plus its
# coreset memory bank).
MAX_CACHED_ENGINES = 3

_engines: "OrderedDict[int, PatchCoreEngine]" = OrderedDict()
_errors: dict[int, str] = {}
_demo_engine: DemoEngine | None = None
_registry_lock = threading.RLock()


def _evict_if_needed() -> None:
    while len(_engines) > MAX_CACHED_ENGINES:
        pid, _ = _engines.popitem(last=False)
        log.info("Evicted cached engine for profile %s (LRU)", pid)


def load_engine(profile_id: int, force: bool = False) -> InferenceEngine | None:
    """Load (once) the engine for ONE profile. Never falls back to another's."""
    global _demo_engine
    with _registry_lock:
        if settings.engine_mode == "demo":
            if _demo_engine is None:
                _demo_engine = DemoEngine(settings.image_size)
            return _demo_engine

        if not force and profile_id in _engines:
            _engines.move_to_end(profile_id)
            return _engines[profile_id]

        _engines.pop(profile_id, None)
        _errors.pop(profile_id, None)

        from app.services.model_registry import active_model_payload

        payload = active_model_payload(profile_id)
        if payload is None:
            _errors[profile_id] = (
                "This product has no active trained model. Train it from the Products "
                "screen before inspecting."
            )
            return None

        # Hard invariant: a model may only ever serve the profile it was trained for.
        if int(payload.get("profile_id") or -1) != int(profile_id):
            _errors[profile_id] = (
                f"Refusing to load model #{payload.get('id')} for profile "
                f"{profile_id}: it belongs to profile {payload.get('profile_id')}."
            )
            log.error(_errors[profile_id])
            return None

        try:
            engine = PatchCoreEngine(
                Path(payload["artifact_path"]), payload,
                profile_id=profile_id, model_id=int(payload["id"]),
            )
        except EngineUnavailable as exc:
            _errors[profile_id] = str(exc)
            return None

        _engines[profile_id] = engine
        _engines.move_to_end(profile_id)
        _evict_if_needed()
        return engine


def get_engine(profile_id: int) -> InferenceEngine:
    eng = load_engine(profile_id)
    if eng is None:
        raise EngineUnavailable(
            _errors.get(profile_id) or "Inference engine unavailable for this product"
        )
    return eng


def engine_status(profile_id: int | None = None) -> dict[str, Any]:
    """Station-level engine health, optionally for one product."""
    if settings.engine_mode == "demo":
        eng = load_engine(profile_id or 0)
        return {"mode": "demo", "ready": True, "error": None,
                **(eng.info() if eng else {})}
    if profile_id is None:
        return {
            "mode": settings.engine_mode,
            "ready": True,
            "error": None,
            "real_ai": True,
            "description": "Anomalib PatchCore (CPU), per-product models",
            "cached_profiles": list(_engines),
        }
    eng = load_engine(profile_id)
    if eng is None:
        return {"mode": settings.engine_mode, "ready": False,
                "error": _errors.get(profile_id)}
    return {"mode": settings.engine_mode, "ready": True, "error": None, **eng.info()}


def reset_engine(profile_id: int | None = None) -> None:
    """Drop cached engines - for one profile, or all of them."""
    global _demo_engine
    with _registry_lock:
        if profile_id is None:
            _engines.clear()
            _errors.clear()
            _demo_engine = None
        else:
            _engines.pop(profile_id, None)
            _errors.pop(profile_id, None)


def cached_profile_ids() -> list[int]:
    with _registry_lock:
        return list(_engines)

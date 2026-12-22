"""Filesystem layout for per-inspection image artifacts."""
from __future__ import annotations

import uuid
from pathlib import Path

import cv2
import numpy as np

from app.config import settings

ARTIFACT_KINDS = ("original", "heatmap", "overlay", "mask")


def new_inspection_dir() -> tuple[str, Path]:
    """Return (token, dir). Token keys the artifact folder, independent of DB id."""
    token = uuid.uuid4().hex[:16]
    d = settings.artifacts_dir / token
    d.mkdir(parents=True, exist_ok=True)
    return token, d


def write_png(path: Path, image: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError(f"cv2 failed to encode PNG for {path}")
    path.write_bytes(buf.tobytes())
    return path


def decode_image(raw: bytes) -> np.ndarray:
    """Decode uploaded bytes to a 3-channel BGR image."""
    arr = np.frombuffer(raw, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Unsupported or corrupt image file")
    return img

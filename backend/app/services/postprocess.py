"""OpenCV post-processing: anomaly map -> heatmap, overlay, binary mask, defect boxes.

Deliberately dependency-light (numpy + cv2 only) so it is unit-testable without torch.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

import cv2
import numpy as np

COLORMAPS = {
    "INFERNO": cv2.COLORMAP_INFERNO,
    "JET": cv2.COLORMAP_JET,
    "TURBO": cv2.COLORMAP_TURBO,
    "MAGMA": cv2.COLORMAP_MAGMA,
}


@dataclass(frozen=True)
class DefectBox:
    x: int
    y: int
    w: int
    h: int
    area_px: int
    confidence: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PostProcessResult:
    heatmap_bgr: np.ndarray      # colorized anomaly map, image-sized
    overlay_bgr: np.ndarray      # original blended with heatmap + boxes drawn
    mask_gray: np.ndarray        # uint8 binary mask (0/255)
    defects: list[DefectBox]
    defect_area_px: int
    defect_area_ratio: float


def resize_map_to(anomaly_map: np.ndarray, h: int, w: int) -> np.ndarray:
    """Resize a float anomaly map to the original image size (bilinear)."""
    amap = np.asarray(anomaly_map, dtype=np.float32)
    amap = np.squeeze(amap)
    if amap.ndim != 2:
        raise ValueError(f"anomaly_map must be 2-D after squeeze, got shape {amap.shape}")
    if amap.shape != (h, w):
        amap = cv2.resize(amap, (w, h), interpolation=cv2.INTER_LINEAR)
    return amap


def colorize(amap: np.ndarray, vmin: float, vmax: float, colormap: str = "INFERNO") -> np.ndarray:
    """Scale the anomaly map into 0-255 using a FIXED range, then apply a colormap.

    Using the model's calibrated range (not per-image min/max) is essential: per-image
    normalization makes a clean part look as 'hot' as a defective one.
    """
    span = max(float(vmax) - float(vmin), 1e-8)
    scaled = np.clip((amap - float(vmin)) / span, 0.0, 1.0)
    u8 = (scaled * 255.0).astype(np.uint8)
    return cv2.applyColorMap(u8, COLORMAPS.get(colormap.upper(), cv2.COLORMAP_INFERNO))


def build_mask(amap: np.ndarray, pixel_threshold: float, kernel: int = 5) -> np.ndarray:
    """Threshold the anomaly map, then morphologically clean speckle."""
    mask = (amap >= float(pixel_threshold)).astype(np.uint8) * 255
    if kernel > 0:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel, kernel))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k, iterations=1)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k, iterations=2)
    return mask


def extract_defects(
    mask_gray: np.ndarray, amap: np.ndarray, min_area: int, vmin: float, vmax: float,
) -> list[DefectBox]:
    """Contour the mask into bounding boxes, dropping blobs below `min_area`."""
    contours, _ = cv2.findContours(mask_gray, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    span = max(float(vmax) - float(vmin), 1e-8)
    out: list[DefectBox] = []
    for c in contours:
        area = int(cv2.contourArea(c))
        if area < min_area:
            continue
        x, y, w, h = cv2.boundingRect(c)
        blob = np.zeros(mask_gray.shape, dtype=np.uint8)
        cv2.drawContours(blob, [c], -1, 255, thickness=cv2.FILLED)
        peak = float(amap[blob == 255].max()) if np.any(blob == 255) else float(vmin)
        conf = float(np.clip((peak - float(vmin)) / span, 0.0, 1.0))
        out.append(DefectBox(x=x, y=y, w=w, h=h, area_px=area, confidence=round(conf, 4)))
    out.sort(key=lambda d: d.area_px, reverse=True)
    return out


def draw_boxes(image_bgr: np.ndarray, defects: list[DefectBox]) -> np.ndarray:
    """Draw labelled bounding boxes. Industrial look: thin stroke + small filled tag."""
    canvas = image_bgr.copy()
    colour = (92, 92, 255)  # BGR -> the UI's FAIL red
    for i, d in enumerate(defects, 1):
        cv2.rectangle(canvas, (d.x, d.y), (d.x + d.w, d.y + d.h), colour, 2)
        label = f"#{i} {d.confidence:.2f}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
        ty = max(0, d.y - th - 6)
        cv2.rectangle(canvas, (d.x, ty), (d.x + tw + 8, ty + th + 6), colour, cv2.FILLED)
        cv2.putText(canvas, label, (d.x + 4, ty + th + 1),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
    return canvas


def blend_by_intensity(
    image_bgr: np.ndarray, heatmap_bgr: np.ndarray, amap: np.ndarray,
    vmin: float, vmax: float, max_alpha: float,
) -> np.ndarray:
    """Blend the heatmap in proportion to how anomalous each pixel is.

    A flat ``addWeighted`` tints the whole part: INFERNO's low end is dark purple, so
    even perfectly clean metal comes out mauve and the operator cannot see the surface
    they are being asked to judge. Weighting the blend per pixel keeps good regions
    photographic and lets heat appear only where the model actually reacted.
    """
    span = max(float(vmax) - float(vmin), 1e-8)
    weight = np.clip((amap - float(vmin)) / span, 0.0, 1.0) * float(max_alpha)
    weight = weight[..., None]  # (H, W, 1) broadcasts over BGR
    out = image_bgr.astype(np.float32) * (1.0 - weight) + heatmap_bgr.astype(np.float32) * weight
    return np.clip(out, 0, 255).astype(np.uint8)


def process(
    image_bgr: np.ndarray,
    anomaly_map: np.ndarray,
    pixel_threshold: float,
    score_min: float,
    score_max: float,
    min_area: int = 120,
    overlay_alpha: float = 0.45,
    colormap: str = "INFERNO",
) -> PostProcessResult:
    """Full pipeline: map -> heatmap -> overlay -> mask -> boxes."""
    h, w = image_bgr.shape[:2]
    amap = resize_map_to(anomaly_map, h, w)

    heatmap = colorize(amap, score_min, score_max, colormap)
    overlay = blend_by_intensity(image_bgr, heatmap, amap, score_min, score_max,
                                 overlay_alpha)

    mask = build_mask(amap, pixel_threshold)
    defects = extract_defects(mask, amap, min_area, score_min, score_max)
    overlay = draw_boxes(overlay, defects)

    area = int(sum(d.area_px for d in defects))
    return PostProcessResult(
        heatmap_bgr=heatmap,
        overlay_bgr=overlay,
        mask_gray=mask,
        defects=defects,
        defect_area_px=area,
        defect_area_ratio=round(area / float(h * w), 6),
    )

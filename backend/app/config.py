"""Application settings. Values come from env vars (prefix SIS_) or defaults."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SIS_", env_file=".env", extra="ignore")

    app_name: str = "Smart Inspection Station"
    api_prefix: str = "/api"

    # --- paths ---
    data_dir: Path = BACKEND_ROOT / "data"

    # --- inference engine selection -------------------------------------
    # "patchcore" = real Anomalib PatchCore inference (requires a trained model).
    # "demo"      = deterministic synthetic engine for UI work / CI. NEVER a
    #               silent fallback: if patchcore is requested and unavailable,
    #               /api/inspect fails loudly instead of faking a result.
    engine_mode: Literal["patchcore", "demo"] = "patchcore"

    # --- model / training defaults (tuned for CPU-only, 8GB RAM) ---------
    backbone: str = "resnet18"
    layers: tuple[str, ...] = ("layer2", "layer3")
    image_size: int = 256
    # 209 bottle images x 1024 patches = ~214k candidates. The greedy coreset is
    # O(selected x candidates): ratio 0.1 => ~21.4k selections (~35 min on a CPU
    # like an i3-1315U), ratio 0.01 => ~2.1k (~3-4 min) with near-identical AUROC.
    coreset_sampling_ratio: float = 0.01
    train_batch_size: int = 4
    eval_batch_size: int = 4
    num_workers: int = 0  # MUST stay 0 on Windows (spawn deadlocks)
    category: str = "bottle"
    val_split_ratio: float = 0.5
    seed: int = 42

    # --- OpenCV post-processing -----------------------------------------
    min_defect_area: int = 120
    overlay_alpha: float = 0.45
    colormap: str = "INFERNO"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "station.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def artifacts_dir(self) -> Path:
        return self.data_dir / "artifacts"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def datasets_dir(self) -> Path:
        return self.data_dir / "datasets"

    def ensure_dirs(self) -> None:
        for p in (self.data_dir, self.uploads_dir, self.artifacts_dir,
                  self.models_dir, self.datasets_dir):
            p.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

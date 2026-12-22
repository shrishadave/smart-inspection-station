"""Thread-safe training progress state (no torch import - safe for the API layer)."""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

_lock = threading.Lock()
_state: dict[str, Any] = {
    "state": "idle", "stage": None, "progress": 0.0, "message": None,
    "started_at": None, "finished_at": None, "model_id": None,
    "profile_id": None, "log": [],
}


def snapshot() -> dict[str, Any]:
    with _lock:
        s = dict(_state)
        s["log"] = list(_state["log"])[-60:]
        return s


def is_running() -> bool:
    with _lock:
        return _state["state"] == "running"


def begin(profile_id: int | None = None) -> None:
    with _lock:
        _state.update(state="running", stage="starting", progress=0.0, message=None,
                      profile_id=profile_id,
                      started_at=datetime.now(timezone.utc).isoformat(),
                      finished_at=None, model_id=None, log=[])


def update(stage: str | None = None, progress: float | None = None,
           message: str | None = None) -> None:
    with _lock:
        if stage is not None:
            _state["stage"] = stage
        if progress is not None:
            _state["progress"] = round(float(progress), 4)
        if message is not None:
            _state["message"] = message
            _state["log"].append(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {message}")


def finish(model_id: int | None, message: str = "Training complete") -> None:
    with _lock:
        _state.update(state="done", stage="done", progress=1.0, message=message,
                      model_id=model_id,
                      finished_at=datetime.now(timezone.utc).isoformat())
        _state["log"].append(message)


def fail(message: str) -> None:
    with _lock:
        _state.update(state="error", stage="error", message=message,
                      finished_at=datetime.now(timezone.utc).isoformat())
        _state["log"].append(f"ERROR: {message}")

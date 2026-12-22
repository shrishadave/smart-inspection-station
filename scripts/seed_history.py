"""Populate inspection history by replaying MVTec AD test images through the API.

Usage:
    backend/.venv/Scripts/python scripts/seed_history.py --count 40
    backend/.venv/Scripts/python scripts/seed_history.py --count 40 --url http://127.0.0.1:8000
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
BOTTLE = ROOT / "backend" / "data" / "datasets" / "MVTecAD" / "bottle" / "test"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=40)
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    if not BOTTLE.is_dir():
        print(f"Dataset missing at {BOTTLE}. Run scripts/fetch_bottle.py first.", file=sys.stderr)
        return 1

    images = sorted(BOTTLE.rglob("*.png"))
    if not images:
        print("No test images found.", file=sys.stderr)
        return 1

    random.Random(args.seed).shuffle(images)
    picks = images[: args.count]

    ok = fail = 0
    with httpx.Client(base_url=args.url, timeout=120.0) as client:
        health = client.get("/api/health")
        if health.status_code != 200:
            print(f"API not reachable at {args.url}", file=sys.stderr)
            return 1
        engine = health.json().get("engine", {})
        if not engine.get("ready"):
            print(f"Engine not ready: {engine.get('error')}", file=sys.stderr)
            return 1
        print(f"Engine: {engine.get('mode')} (real_ai={engine.get('real_ai')})")

        for i, img in enumerate(picks, 1):
            label = img.parent.name  # good | broken_large | broken_small | contamination
            name = f"{label}-{img.stem}.png"
            t0 = time.perf_counter()
            r = client.post("/api/inspect",
                            files={"file": (name, img.read_bytes(), "image/png")})
            dt = (time.perf_counter() - t0) * 1000
            if r.status_code == 201:
                body = r.json()
                ok += 1
                print(f"  [{i}/{len(picks)}] {name:34s} {body['verdict']:4s} "
                      f"score={body['normalized_score']:.3f} ({dt:.0f} ms)")
            else:
                fail += 1
                print(f"  [{i}/{len(picks)}] {name:34s} ERROR {r.status_code}: {r.text[:120]}")

    print(f"\nSeeded {ok} inspections ({fail} failed).")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

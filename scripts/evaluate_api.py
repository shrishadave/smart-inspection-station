"""Replay the whole MVTec test split (plus any external images) through the live API
and report the four-state outcome distribution.

Usage:
    backend/.venv/Scripts/python scripts/evaluate_api.py [--external DIR] [--reset]
"""
from __future__ import annotations

import argparse
import collections
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
BOTTLE = ROOT / "backend" / "data" / "datasets" / "MVTecAD" / "bottle" / "test"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--external", type=Path, default=None,
                    help="folder of out-of-domain images to include")
    ap.add_argument("--reset", action="store_true", help="clear history first")
    args = ap.parse_args()

    jobs: list[tuple[str, str, Path]] = []
    for p in sorted(BOTTLE.rglob("*.png")):
        label = "normal" if p.parent.name == "good" else "defective"
        jobs.append((label, f"{p.parent.name}-{p.stem}.png", p))
    if args.external and args.external.is_dir():
        for p in sorted(args.external.glob("*")):
            if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
                jobs.append(("external", p.name, p))

    out: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    flagged: collections.Counter = collections.Counter()
    mistakes: list[str] = []

    with httpx.Client(base_url=args.url, timeout=180.0) as c:
        if args.reset:
            while True:
                items = c.get("/api/inspections?limit=200").json()["items"]
                if not items:
                    break
                for i in items:
                    c.delete(f"/api/inspections/{i['id']}")
            print("history cleared")

        for label, name, path in jobs:
            r = c.post("/api/inspect",
                       files={"file": (name, path.read_bytes(), "image/png")})
            if r.status_code != 201:
                print(f"  ERROR {name}: {r.status_code} {r.text[:120]}")
                continue
            d = r.json()
            out[label][d["verdict"]] += 1
            for f in d["flags"]:
                flagged[f["code"]] += 1
            expect = {"normal": "PASS", "defective": "FAIL", "external": "OUT_OF_SCOPE"}[label]
            if d["verdict"] != expect:
                mistakes.append(
                    f"    {name:30s} got {d['verdict']:<13s} want {expect:<13s} "
                    f"raw={d['anomaly_score']:.3f} area={d['defect_area_ratio']*100:.2f}%"
                )

    print("\n=== outcome by true label ===")
    states = ["PASS", "FAIL", "REVIEW", "OUT_OF_SCOPE"]
    print(f"  {'label':11s} {'n':>4s}  " + "  ".join(f"{s:>12s}" for s in states))
    for label in ("normal", "defective", "external"):
        c_ = out.get(label)
        if not c_:
            continue
        n = sum(c_.values())
        print(f"  {label:11s} {n:4d}  " + "  ".join(f"{c_.get(s, 0):>12d}" for s in states))

    if flagged:
        print("\n=== flags raised ===")
        for code, n in flagged.most_common():
            print(f"  {code:34s} {n}")
    if mistakes:
        print(f"\n=== {len(mistakes)} not matching the expected outcome ===")
        for m in mistakes:
            print(m)
    else:
        print("\nEvery image produced the expected outcome.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

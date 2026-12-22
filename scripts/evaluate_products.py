"""Replay every product's MVTec test split through the live API, plus a
cross-product pass that feeds each product's images to the OTHER product's profile.

Purely additive: it only ever POSTs inspections, never deletes history.

    backend/.venv/Scripts/python scripts/evaluate_products.py
"""
from __future__ import annotations

import argparse
import collections
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
DATASETS = ROOT / "backend" / "data" / "datasets" / "MVTecAD"
STATES = ["PASS", "FAIL", "REVIEW", "OUT_OF_SCOPE"]


def test_images(category: str) -> list[tuple[str, Path]]:
    root = DATASETS / category / "test"
    return [("normal" if p.parent.name == "good" else "defective", p)
            for p in sorted(root.rglob("*.png"))]


def table(title: str, counts: dict[str, collections.Counter]) -> None:
    print(f"\n{title}")
    print(f"  {'true label':12s} {'n':>4s}  " + "  ".join(f"{s:>12s}" for s in STATES))
    for label, c in counts.items():
        n = sum(c.values())
        print(f"  {label:12s} {n:4d}  " + "  ".join(f"{c.get(s, 0):>12d}" for s in STATES))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--cross-limit", type=int, default=20)
    args = ap.parse_args()

    with httpx.Client(base_url=args.url, timeout=300.0) as c:
        allp = c.get("/api/profiles").json()
        profiles = [p for p in allp if p["inspectable"]]
        if len(profiles) < 2:
            print("Need two inspectable products; found:",
                  [(p["slug"], p["status"]) for p in allp])
            return 1

        model_of: dict[int, set[int]] = collections.defaultdict(set)

        for prof in profiles:
            counts: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
            wrong: list[str] = []
            for label, path in test_images(prof["category"]):
                r = c.post("/api/inspect",
                           files={"file": (f"{path.parent.name}-{path.stem}.png",
                                           path.read_bytes(), "image/png")},
                           data={"profile_id": str(prof["id"])})
                if r.status_code != 201:
                    print(f"  ERROR {path.name}: {r.status_code} {r.text[:100]}")
                    continue
                d = r.json()
                counts[label][d["verdict"]] += 1
                model_of[prof["id"]].add(d["model_id"])
                expect = "PASS" if label == "normal" else "FAIL"
                if d["verdict"] != expect:
                    wrong.append(f"    {path.parent.name}/{path.stem}: got "
                                 f"{d['verdict']} want {expect} "
                                 f"(raw {d['anomaly_score']:.2f}, "
                                 f"area {d['defect_area_ratio']*100:.1f}%)")
            table(f"=== {prof['name']} - own parts (model #{prof['active_model_id']}) ===",
                  counts)
            if wrong:
                print(f"  {len(wrong)} not matching the expected outcome:")
                for w in wrong[:8]:
                    print(w)

        print("\n=== CROSS-PRODUCT (each product shown the OTHER product's parts) ===")
        print(f"  {'images from':14s} {'inspected as':14s} {'n':>4s}  "
              + "  ".join(f"{s:>12s}" for s in STATES))
        cross_bad = 0
        for prof in profiles:
            for other in profiles:
                if other["id"] == prof["id"]:
                    continue
                c2: collections.Counter = collections.Counter()
                for _label, path in test_images(other["category"])[: args.cross_limit]:
                    r = c.post("/api/inspect",
                               files={"file": (f"x-{path.stem}.png",
                                               path.read_bytes(), "image/png")},
                               data={"profile_id": str(prof["id"])})
                    if r.status_code != 201:
                        continue
                    d = r.json()
                    c2[d["verdict"]] += 1
                    model_of[prof["id"]].add(d["model_id"])
                    if d["verdict"] in ("PASS", "FAIL"):
                        cross_bad += 1
                n = sum(c2.values())
                print(f"  {other['category']:14s} {prof['category']:14s} {n:4d}  "
                      + "  ".join(f"{c2.get(s, 0):>12d}" for s in STATES))

        print(f"\n  Confident PASS/FAIL on a foreign product: {cross_bad}"
              f"  ({'none - correct' if cross_bad == 0 else 'see limitations'})")

        print("\n=== model isolation ===")
        ok = True
        for prof in profiles:
            used = {m for m in model_of[prof["id"]] if m is not None}
            expected = {prof["active_model_id"]}
            if not used <= expected:
                ok = False
            print(f"  {'OK ' if used <= expected else '!! '}{prof['name']:26s} "
                  f"used model(s) {sorted(used)} (its own: {prof['active_model_id']})")
        print("  Every inspection used only its own product's model."
              if ok else "  ISOLATION VIOLATED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

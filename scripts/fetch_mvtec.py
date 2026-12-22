"""Fetch a single MVTec AD category (default: bottle) and lay it out in official MVTec structure.
Usage: python scripts/fetch_mvtec.py <dest-root> <category>
Source: HF dataset TheoM55/mvtec_anomaly_detection (mirror of MVTec AD).
MVTec AD is CC BY-NC-SA 4.0 -> non-commercial, NOT redistributed via this repo (gitignored).
"""
import json, os, sys, urllib.request, concurrent.futures as cf
from pathlib import Path

REPO = "TheoM55/mvtec_anomaly_detection"
BASE = f"https://huggingface.co/datasets/{REPO}/resolve/main/"
DEST = Path(sys.argv[1]).resolve()
CAT = sys.argv[2] if len(sys.argv) > 2 else "bottle"

meta = json.loads(urllib.request.urlopen(
    f"https://huggingface.co/api/datasets/{REPO}?full=true", timeout=60).read().decode())
files = [s["rfilename"] for s in meta["siblings"] if f"/{CAT}/" in s["rfilename"]]

def target(f: str) -> Path:
    parts = f.split("/")            # images|masks / split / bottle / defect / name.png
    kind, split, _cat, defect, name = parts[0], parts[1], parts[2], parts[3], parts[4]
    if kind == "masks":
        stem = name.rsplit(".", 1)[0]
        if not stem.endswith("_mask"):
            name = stem + "_mask.png"
        return DEST / CAT / "ground_truth" / defect / name
    return DEST / CAT / split / defect / name

jobs = [(BASE + f, target(f)) for f in files]
print(f"{len(jobs)} files -> {DEST/CAT}", flush=True)

def get(job):
    url, out = job
    if out.exists() and out.stat().st_size > 0:
        return "skip"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "dataset-fetch"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as fh:
                while chunk := r.read(262144):
                    fh.write(chunk)
            tmp.replace(out)
            return "ok"
        except Exception as e:
            if attempt == 3:
                return f"FAIL {url}: {e}"
    return "FAIL"

ok = skip = 0; fails = []
with cf.ThreadPoolExecutor(max_workers=10) as ex:
    for i, res in enumerate(ex.map(get, jobs), 1):
        if res == "ok": ok += 1
        elif res == "skip": skip += 1
        else: fails.append(res)
        if i % 40 == 0:
            print(f"  {i}/{len(jobs)} ok={ok} skip={skip} fail={len(fails)}", flush=True)

print(f"DONE ok={ok} skip={skip} fail={len(fails)}")
for f in fails[:10]: print(" ", f)

# Smart Inspection Station

**Industrial visual anomaly detection for multiple products, with an inspection policy
that knows when to abstain.**

A FastAPI + [Anomalib](https://github.com/open-edge-platform/anomalib) **PatchCore**
backend with an OpenCV defect-visualisation pipeline, behind a React + TypeScript
operator console. Each product profile owns its own dataset, model, thresholds and
evaluation metrics, and a model is never used to judge a product it was not trained for.

![Products screen](docs/screenshots/products.png)

<p align="center">
  <img alt="Python 3.11" src="https://img.shields.io/badge/python-3.11-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.168-009688?logo=fastapi&logoColor=white">
  <img alt="PyTorch CPU" src="https://img.shields.io/badge/PyTorch-2.16%20cpu-EE4C2C?logo=pytorch&logoColor=white">
  <img alt="Anomalib" src="https://img.shields.io/badge/Anomalib-2.9.1-5B9DFF">
  <img alt="React 19" src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-5.9-3178C6?logo=typescript&logoColor=white">
  <img alt="Tests" src="https://img.shields.io/badge/tests-167%20backend%20%2B%2026%20frontend-3DD68C">
  <img alt="Licence" src="https://img.shields.io/badge/licence-MIT%20(code)-blue">
</p>
<h2>Contents</h2>

- [What makes it different](#what-makes-it-different)
- [Features](#features)
- [Screenshots](#screenshots)
- [Results](#results)
- [Hardware and benchmarks](#hardware-and-benchmarks)
- [Quick start](#quick-start-windows)
- [Demonstration walkthrough](#demonstration-walkthrough)
- [Reproducing the evaluation](#reproducing-the-evaluation)
- [Documentation](#documentation)
- [Configuration](#configuration)
- [API](#api)
- [Licensing](#licensing)
---

## What makes it different

Most anomaly-detection demos answer a binary question and stop. A real inspection
station has to say "I don't know" and "that isn't the part I inspect", so this one
produces **four outcomes**:

| Outcome | Meaning |
|---|---|
| **PASS** | Normal product, within the range learned from good parts |
| **FAIL** | Defect detected - a localised anomaly above the calibrated threshold |
| **REVIEW** | Uncertain: the score sits where validation cannot separate the classes, or the part is recognisable but misaligned |
| **OUT OF SCOPE** | Not the product or the imaging conditions this model is validated for |

Only **FAIL** asserts a defect. The others withhold judgement rather than guessing.

### Why the fourth state exists

PatchCore answers exactly one question: *how far is this from the normal images I
memorised?* A photo of a different product is enormously far away, so reporting it as
"FAIL, 99.75% defective" is the wrong answer to the operator's question - it asserts a
defective bottle when the truth is we were shown something else entirely.

The discriminator is **anomalous area, not score**: genuine defects cover at most ~51%
of the frame, while photographs of a different product came back at 92-100%. Score alone
is not enough - one external image scored 24.6, comfortably inside the genuine-defect
range - but its anomaly covered 92% of the frame. **A defect is local; a domain mismatch
is global.**

---

## Features

- **Multi-product profiles** - each with its own dataset, model, thresholds, metrics and
  validation status. Adding a product needs no code change.
- **Enforced model isolation** - a foreign model cannot be loaded, guarded in the
  database schema, the engine registry and at construction time.
- **Four-state decision policy** with every reason surfaced to the operator.
- **Orientation protection** - a recognisable part rotated out of range returns REVIEW
  with an instruction to reposition, instead of a false defect call.
- **Honest metrics** - coverage, REVIEW rate and a coverage-adjusted floor shown beside
  every precision/recall/F1, and AUROC with sample count and confidence interval.
- **Defect visualisation** - intensity-weighted heatmap overlay, binary mask and bounding
  boxes, computed with OpenCV at full source resolution.
- **Training in-app** - fit, calibrate, compare candidates on validation, and promote a
  model only if it beats the incumbent.

---

## Screenshots

| Inspect | Model |
|---|---|
| ![Inspect](docs/screenshots/inspect.png) | ![Model](docs/screenshots/model.png) |

| Analytics | History |
|---|---|
| ![Analytics](docs/screenshots/analytics.png) | ![History](docs/screenshots/history.png) |

The Model screen reports the deployed policy: AUROC with its confidence interval,
coverage, REVIEW rate, decided and coverage-adjusted metrics, the decision bounds and the
measured orientation range.

### Mobile

The console is fully responsive from 375px up: the sidebar becomes a slide-in drawer,
History switches from a table to cards, and the defect compare slider is touch-driven.

| Inspection result | Navigation | Analytics |
|---|---|---|
| ![Mobile inspect](docs/screenshots/mobile/inspect.png) | ![Mobile navigation](docs/screenshots/mobile/navigation.png) | ![Mobile analytics](docs/screenshots/mobile/analytics.png) |

> **Licensing note:** four screenshots - `inspect.png`, `history.png` and their
> `mobile/` counterparts - contain imagery derived from the MVTec AD dataset
> (CC BY-NC-SA 4.0, MVTec Software GmbH). The other seven contain interface text and
> charts only. Per-file determination:
> [docs/screenshots/ATTRIBUTION.md](docs/screenshots/ATTRIBUTION.md).

---

## Results

Three evaluation tiers, kept strictly separate. **The test split was read only after
every threshold and model-selection decision was locked.**

### 1. Held-out test split

| | Bottle (model #3) | Toothbrush (model #7) |
|---|---|---|
| Test images | 42 (10 normal / 32 defective) | 21 (6 normal / 15 defective) |
| **AUROC** | **1.0** (95% CI 1.000-1.000) | **0.8667** (95% CI 0.710-1.000) |
| Coverage (decided as PASS/FAIL) | 0.929 | 0.952 |
| REVIEW rate | 0.071 | 0.048 |
| Precision / Recall (decided) | 1.000 / 1.000 | 0.882 / 1.000 |
| F1 (decided) | 1.000 | 0.9375 |
| Coverage-adjusted F1 (floor) | 0.9552 | 0.9091 |
| Confusion tp/fp/fn/tn | 32 / 0 / 0 / 7 | 15 / **2** / 0 / 3 |
| Orientation gate | disabled (symmetric part) | enforced +/-5 deg (measured) |

Confusion counts cover **decided** cases only; the remainder are REVIEW
(bottle 3 of 42, toothbrush 1 of 21), which is why each row sums to the decided count
rather than to *n*.

> **The two models were calibrated under different split methodologies.** Toothbrush
> (#7) uses the current scheme - validation normals held out of the memory-bank fit,
> 45 fit / 36 validation / 21 test, disjointness verified in code. Bottle (#3) predates
> it and used Anomalib's `FROM_TEST` split (209 train / 41 validation / 42 test). It was
> kept because every retrained candidate scored *below* it on validation (0.9974 against
> 1.0), and promotion requires beating the incumbent. Its test metrics above were
> recomputed under the deployed four-state policy; its validation figures were **not**
> recomputed, because it was fitted on the images the current scheme designates as
> validation normals, so scoring it on them would be leakage.

### 2. Validation (used for calibration and model selection - never for reporting accuracy)

| | Toothbrush (model #7) |
|---|---|
| Validation images | 36 (21 normal / 15 defective) |
| AUROC | 0.9778 (95% CI 0.923-1.000) |
| Coverage / REVIEW | 0.861 / 0.139 |
| F1 (decided) | 0.963 |

Validation is markedly more optimistic than held-out test (0.978 vs 0.867). It is a
decision-making instrument, not an accuracy forecast.

### 3. Independent external evaluation

**Cross-product** - each product shown 20 of the *other* product's images, using the
currently active models #3 and #7:

| Images from | Inspected as | n | PASS | FAIL | REVIEW | OUT OF SCOPE |
|---|---|---:|---:|---:|---:|---:|
| toothbrush | bottle | 20 | 0 | 0 | 0 | **20** |
| bottle | toothbrush | 20 | 0 | 0 | 0 | **20** |

**0 confident verdicts on a foreign product**, in both directions. Every inspection used
only its own product's model (bottle -> #3, toothbrush -> #7).

**External photographs** - two web photographs of a different water bottle, supplied by a
user. They are *not* redistributed with this project, so this tier is **not reproducible
from the repository**:

| Image | Resolution | Score | Anomalous area | Outcome | Reasons |
|---|---|---:|---:|---|---|
| A | 663 x 997 | 33.35 | 99.70% | OUT OF SCOPE | `anomaly_covers_frame`, `score_beyond_validated_range`, `aspect_ratio_cropped` |
| B | 497 x 1279 | 24.64 | 92.20% | OUT OF SCOPE | `anomaly_covers_frame`, `insufficient_detail`, `aspect_ratio_cropped` |

> **On the word "held-out".** The test split was untouched during calibration and model
> selection, and is reported on that basis. Across this project's development it has
> since been scored repeatedly while evaluating successive models, so it is a
> **previously held-out split, not a pristine independent test set.**

### Honest summary

**Bottle** performs perfectly on 42 images. **Toothbrush is not fit to run unattended**:
2 of its 6 held-out normals are false positives, and its confidence interval reaches down
to 0.710. Neither result is a production-readiness claim. See
[LIMITATIONS.md](docs/LIMITATIONS.md).

---

## Hardware and benchmarks

Everything below was measured on the development machine - no GPU was used at any point.

| | |
|---|---|
| CPU | Intel Core i3-1315U (6 cores / 8 threads) |
| RAM | 7.7 GB |
| GPU | none (Intel UHD integrated, unused) |
| OS | Windows 11 Pro |
| PyTorch | 2.16.0 **+cpu** |

| Measurement | Value |
|---|---|
| PatchCore inference, median | **79.6 ms** / image |
| End-to-end HTTP request, mean over 259 real inspections | **161.8 ms** |
| Training (toothbrush: 45 fit images, coreset 0.05) | **47.7 s** |
| Training (bottle: 157-209 images, coreset 0.01) | ~4-6 min |
| Memory bank (toothbrush, coreset 0.05) | 2304 x 384 floats = **3.5 MB** |
| Loaded engine, approx. | ~50 MB (ResNet18 + bank) |
| Engine cache | LRU, 3 products |

**Minimum to run:** 4-core x86-64 CPU, 8 GB RAM, ~3 GB disk for dependencies,
~255 MB for two MVTec categories. A GPU is not required and not used.

---

## Quick start (Windows)

### Prerequisites

- **Python 3.11** - 3.12+ will not work; PyTorch and Anomalib have no wheels for it
- **Node 20.19+ or 22.12+**
- ~3 GB disk for dependencies

### 1. Backend

```powershell
py -3.11 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install --upgrade pip
backend\.venv\Scripts\pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
backend\.venv\Scripts\pip install -r backend\requirements.txt
```

Install **torch from the CPU index first** so Anomalib's resolver cannot pull a CUDA
build - that is why `torch` and `torchvision` are not listed in
[`backend/requirements.txt`](backend/requirements.txt), which holds every other
dependency and is the single list CI installs from. Anomalib supplies
`opencv-python-headless`; do **not** also install `opencv-python` (duplicate `cv2`
conflict).

### 2. Datasets

MVTec AD is **not redistributed here**. Fetch the two built-in categories:

```powershell
py -3.11 scripts\fetch_mvtec.py backend\data\datasets\MVTecAD bottle
py -3.11 scripts\fetch_mvtec.py backend\data\datasets\MVTecAD toothbrush
```

Any of the 15 MVTec AD categories can be fetched this way and configured as a product.

### 3. Frontend

```powershell
cd frontend
npm install
```

### 4. Run

```powershell
# terminal 1
backend\.venv\Scripts\python -m uvicorn app.main:app --reload --app-dir backend

# terminal 2
cd frontend
npm run dev
```

Open **http://localhost:5173**. Vite proxies `/api` to port 8000, so there is no CORS to
configure. Interactive API docs: http://127.0.0.1:8000/docs.

### 5. Train a product

Open **Products -> Train**, or:

```powershell
curl -X POST http://127.0.0.1:8000/api/profiles/1/train
```

Until a product has a validated model the station refuses to inspect it (**409**) - it
never falls back to another product's model or to synthetic output.

---

## Demonstration walkthrough

1. **Products** - two built-in profiles, each showing its backbone, dataset, model count,
   test AUROC and validation status. Select one; the choice persists.
2. **Inspect** - drop a `backend/data/datasets/MVTecAD/bottle/test/good/*.png`. Expect
   **PASS** with an empty heatmap. Drop one from `broken_large/` - expect **FAIL** with a
   localised hot region and a bounding box. Drag the compare slider to blend the overlay.
3. **Out of scope** - with *Bottle* selected, drop a **toothbrush** image. Expect
   **OUT OF SCOPE** with `anomaly_covers_frame`, not a false defect call.
4. **Blocked product** - add a product via *Add product*, then try to inspect against it.
   Expect a refusal explaining that it has no validated model.
5. **History** - filter by PASS / FAIL / REVIEW / OUT OF SCOPE; open a row to see the
   original, heatmap, overlay and mask, plus the thresholds that produced the verdict.
6. **Analytics** - pass rate computed over *judged* parts only; the score histogram shows
   a bimodal split with the decision threshold marked.
7. **Model** - decision bounds, held-out test metrics with confidence intervals, coverage
   and REVIEW rate, and the measured orientation range.

---

## Reproducing the evaluation

All scripts take `--url`, so they can be pointed at a throwaway instance instead of your
working database.

```powershell
# Per-product and cross-product outcomes, plus a model-isolation check
backend\.venv\Scripts\python scripts\evaluate_products.py

# Rotation behaviour for both products (offline - writes nothing)
backend\.venv\Scripts\python scripts\evaluate_orientation.py

# Re-measure a model's supported orientation range (validation only)
backend\.venv\Scripts\python scripts\recalibrate_orientation.py 2

# Populate History and Analytics with demo data
backend\.venv\Scripts\python scripts\seed_history.py --count 40
```

`evaluate_products.py` **writes inspection records**. To keep your history clean, run it
against a separate data directory:

```powershell
$env:SIS_DATA_DIR="C:\temp\sis-eval"
backend\.venv\Scripts\python -m uvicorn app.main:app --port 8001 --app-dir backend
backend\.venv\Scripts\python scripts\evaluate_products.py --url http://127.0.0.1:8001
```

### Tests

```powershell
backend\.venv\Scripts\python -m pytest backend\tests -q    # 167 tests
cd frontend; npm test                                       # 26 tests
```

### Backup and recovery

Migrations are forward-only and run at startup; the recovery path is a snapshot taken
beforehand. Restoring is not a one-way door - it snapshots the database it replaces.

```powershell
backend\.venv\Scripts\python scripts\backup_db.py backup
backend\.venv\Scripts\python scripts\backup_db.py list
backend\.venv\Scripts\python scripts\backup_db.py restore station-pre-....db
```

---

## Documentation

| Document | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System diagram, decision-policy flow, model-isolation design, module map |
| [docs/METHODOLOGY.md](docs/METHODOLOGY.md) | PatchCore configuration, data splits, calibration, metric definitions |
| [docs/LIMITATIONS.md](docs/LIMITATIONS.md) | Measured failure modes and what this system cannot do |

---

## Configuration

Environment variables, prefix `SIS_`:

| Variable | Default | Purpose |
|---|---|---|
| `SIS_ENGINE_MODE` | `patchcore` | `patchcore` or `demo` (demo is never a silent fallback) |
| `SIS_DATA_DIR` | `backend/data` | Database, artifacts and datasets root |
| `SIS_NUM_WORKERS` | `0` | Must stay 0 on Windows (DataLoader spawn) |
| `SIS_MIN_DEFECT_AREA` | `120` | Drops speckle below N pixels |
| `SIS_SEED` | `42` | Split and calibration reproducibility |

Per-product settings (backbone, layers, input size, coreset ratio, minimum defect area)
live on the product profile, not in environment variables.

---

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Liveness + engine state |
| `GET` | `/api/profiles` | Products with derived validation status |
| `POST` | `/api/profiles` | Add a product profile |
| `PATCH`/`DELETE` | `/api/profiles/{id}` | Edit / archive (never deletes history) |
| `POST` | `/api/profiles/{id}/train` | Train that product |
| `GET` | `/api/profiles/{id}/models` | That product's models only |
| `POST` | `/api/profiles/{id}/models/{mid}/activate` | Switch its active model |
| `POST` | `/api/inspect` | Inspect an image **(requires `profile_id`)** |
| `GET` | `/api/inspections` | Paged history (`profile_id`, `verdict`, `min_score`) |
| `GET` | `/api/inspections/{id}/image/{kind}` | `original` / `heatmap` / `overlay` / `mask` |
| `GET` | `/api/stats/summary` | KPIs (`profile_id` to scope to one product) |
| `GET` | `/api/stats/timeseries` | Throughput buckets |
| `GET` | `/api/stats/distribution` | Score histogram + threshold marker |
| `GET` | `/api/train/status` | Progress and log |

---

## Licensing

**Code in this repository is MIT licensed** - see [LICENSE](LICENSE).

**The MVTec AD dataset is not.** It is licensed by MVTec Software GmbH under
**CC BY-NC-SA 4.0** (non-commercial), is **not redistributed here**, and must be obtained
from [MVTec](https://www.mvtec.com/company/research/datasets/mvtec-ad). Trained model
weights derived from it, and the four screenshots that contain dataset-derived imagery
(`inspect.png`, `history.png` and their `mobile/` counterparts), are subject to the
dataset's terms rather than to the MIT licence - see
[docs/screenshots/ATTRIBUTION.md](docs/screenshots/ATTRIBUTION.md).

> Paul Bergmann, Michael Fauser, David Sattlegger, Carsten Steger.
> *MVTec AD - A Comprehensive Real-World Dataset for Unsupervised Anomaly Detection.*
> CVPR 2019.

PatchCore: Karsten Roth et al., *Towards Total Recall in Industrial Anomaly Detection*,
CVPR 2022.

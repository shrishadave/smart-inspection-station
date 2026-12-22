# Architecture

Smart Inspection Station is a two-process application: a FastAPI service that owns the
models, the decision policy and the database, and a React single-page console that is
purely a client of its HTTP API. There is no shared state between them beyond that API.

## System overview

```mermaid
flowchart TB
    subgraph Browser["Operator console - React 19 + TypeScript"]
        direction LR
        UI_I["Inspect<br/>upload, verdict, heatmap"]
        UI_P["Products<br/>profiles and status"]
        UI_H["History<br/>filterable records"]
        UI_A["Analytics<br/>yield and distribution"]
        UI_M["Model<br/>training and metrics"]
    end

    subgraph API["FastAPI service - Python 3.11, CPU only"]
        direction TB
        R["Routes<br/>inspect · profiles · inspections · stats · training"]

        subgraph PIPE["Inspection pipeline"]
            direction TB
            P1["1 · imaging<br/>centre-crop to square,<br/>resolution / blur / exposure gates"]
            P2["2 · orientation<br/>principal-axis check<br/>vs supported range"]
            P3["3 · inference<br/>PatchCore, per-product engine"]
            P4["4 · postprocess<br/>heatmap · mask · contours · boxes"]
            P5["5 · verdict<br/>PASS / FAIL / REVIEW / OUT OF SCOPE"]
            P1 --> P2 --> P3 --> P4 --> P5
        end

        REG["Engine registry<br/>LRU cache keyed by profile_id<br/>refuses a foreign model"]
        TRN["Trainer (background thread)<br/>fit · calibrate · evaluate · register"]
    end

    subgraph DATA["Storage"]
        direction LR
        DB[("SQLite - WAL<br/>profiles · models<br/>inspections · defects")]
        ART["Artifacts on disk<br/>original · heatmap<br/>overlay · mask"]
        WTS["Model weights<br/>data/models/p&lt;id&gt;-&lt;category&gt;/"]
    end

    Browser -->|"/api via Vite proxy"| R
    R --> PIPE
    PIPE --> REG
    REG -->|"loads only its own product's model"| WTS
    PIPE --> ART
    R --> DB
    TRN --> WTS
    TRN --> DB
    R -.->|"POST /api/profiles/{id}/train"| TRN
```

## The decision policy

Every inspection produces exactly one of four outcomes. Precedence is fixed, and the
reasons behind a non-trivial outcome are all collected, not just the first one.

```mermaid
flowchart TD
    IN["Uploaded image"] --> PREP["Centre-crop to square<br/>+ condition gates"]
    PREP --> Q1{"Image usable?<br/>resolution · detail · exposure"}
    Q1 -->|no| OOS1["OUT OF SCOPE<br/>unusable image"]
    Q1 -->|yes| Q2{"Part recognisable<br/>but rotated beyond<br/>the supported range?"}
    Q2 -->|yes| REV1["REVIEW<br/>misaligned_product<br/>reposition and recapture"]
    Q2 -->|no| SCORE["PatchCore score<br/>+ anomalous area"]
    SCORE --> Q3{"Anomaly covers the frame,<br/>or score beyond anything<br/>validation ever showed?"}
    Q3 -->|yes| OOS2["OUT OF SCOPE<br/>unsupported product<br/>or imaging domain"]
    Q3 -->|no| Q4{"Score inside the<br/>REVIEW band?"}
    Q4 -->|yes| REV2["REVIEW<br/>uncertain_score"]
    Q4 -->|no| Q5{"Score >= image threshold?"}
    Q5 -->|yes| FAIL["FAIL<br/>defect detected"]
    Q5 -->|no| PASS["PASS<br/>normal product"]
```

Only **FAIL** asserts a defect. REVIEW and OUT OF SCOPE withhold a judgement, and the
UI labels detected regions "anomalous" rather than "defect" for those outcomes.

## Model isolation

A multi-product station must never let one product's model judge another's parts. That
is enforced in three independent places rather than by convention:

```mermaid
flowchart LR
    REQ["POST /api/inspect<br/>profile_id = 2"] --> G1
    subgraph GUARDS["Three independent guards"]
        direction TB
        G1["1 · Database<br/>models.profile_id FK +<br/>partial unique index:<br/>one active model per product"]
        G2["2 · Registry<br/>engines keyed by profile_id;<br/>there is no get_engine()<br/>without an id"]
        G3["3 · Construction<br/>refuses to load a model whose<br/>profile_id != the request"]
        G1 --> G2 --> G3
    end
    G3 --> OK["Serves model #7<br/>(toothbrush only)"]
    G3 -.->|mismatch| ERR["EngineUnavailable<br/>409 / 503 - never a fallback"]
```

Every inspection row stores both `profile_id` and `model_id`, and a test asserts
`model.profile_id == inspection.profile_id` for every row ever written.

## Backend layout

| Module | Responsibility |
|---|---|
| `app/main.py` | App factory, CORS, lifespan, built-in profile seeding |
| `app/api/routes/` | `inspect`, `profiles`, `inspections`, `stats`, `training`, `models`, `health` |
| `app/services/imaging.py` | Square centre-crop; resolution, detail, exposure gates |
| `app/services/orientation.py` | Principal-axis descriptor and the misalignment check |
| `app/services/inference.py` | Engine protocol, PatchCore engine, demo engine, LRU registry |
| `app/services/postprocess.py` | Heatmap, intensity-weighted overlay, mask, contours, boxes |
| `app/services/verdict.py` | The four-state decision and its precedence |
| `app/services/calibration.py` | F1-optimal thresholds, REVIEW band, out-of-scope gates |
| `app/services/splits.py` | Disjoint fit / validation / test splits, with verification |
| `app/services/evaluation.py` | Policy metrics, coverage, AUROC with confidence interval |
| `app/services/trainer.py` | Background training, candidate comparison, orientation probe |
| `app/services/profiles.py` | Product profiles and derived validation status |
| `app/db/` | SQLAlchemy models, session (WAL), forward-only migrations |

## Frontend layout

| Area | Responsibility |
|---|---|
| `src/products/` | Product context (selection persisted), selector, status pills |
| `src/pages/` | Inspect, History, Analytics, Products, Model |
| `src/components/inspection/` | Dropzone, score gauge, image compare slider, defect table |
| `src/components/analytics/` | Trend chart, score histogram, policy metrics panel |
| `src/components/common/` | Verdict badge, flag list, stat card, empty state |
| `src/lib/api.ts` | Typed API client; every call scoped by product where relevant |

## Request path for one inspection

1. The browser POSTs the image and the selected `profile_id` to `/api/inspect`.
2. The route refuses immediately if the product has no validated active model (**409**).
3. `imaging.prepare` centre-crops to a square and runs the condition gates.
4. `orientation.check` compares the principal axis against the supported range.
5. The registry returns that product's engine - loading it if it is not cached.
6. PatchCore produces an image score and an anomaly map.
7. `postprocess` renders four PNG artifacts and extracts defect boxes.
8. `verdict.decide` applies the four-state precedence.
9. The record, its flags and its defect rows are committed; the artifacts are written.

## Design decisions worth knowing

- **SQLite in WAL mode** so the background training thread can write while the API reads.
- **Training is serialised station-wide** - one PatchCore fit saturates this CPU, and a
  second request returns 409 rather than queueing.
- **The engine cache is bounded** (LRU, 3 entries, ~50 MB each) so a station with many
  products cannot exhaust memory.
- **Migrations are forward-only** and run at startup; the recovery path is a snapshot
  taken beforehand (`scripts/backup_db.py`).
- **The demo engine is never a silent fallback.** If a real model is unavailable the API
  fails loudly; the demo engine only runs when explicitly selected, and every response
  records which engine produced it.

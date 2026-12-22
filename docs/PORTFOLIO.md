# Portfolio and interview material

Every number below is measured and traceable to
[the results section](../README.md#results). Nothing here is rounded up or estimated.

---

## GitHub project description (repo "About" field)

> Industrial visual anomaly detection for multiple products. PatchCore + FastAPI +
> React, CPU-only, with a four-state inspection policy (PASS / FAIL / REVIEW / OUT OF
> SCOPE), enforced per-product model isolation and honest coverage-aware metrics.

**Suggested topics:** `anomaly-detection` `computer-vision` `patchcore` `anomalib`
`fastapi` `react` `typescript` `pytorch` `opencv` `mlops` `industrial-inspection`
`manufacturing`

### Longer description (LinkedIn / portfolio site)

Smart Inspection Station is an end-to-end industrial inspection system built around
PatchCore anomaly detection. It supports multiple product profiles, each owning its own
dataset, model, calibrated thresholds and evaluation metrics, with model isolation
enforced at three independent layers so one product's model can never judge another's
parts.

Rather than forcing a binary verdict, it produces four outcomes and abstains when it
should: REVIEW when validation data cannot separate the classes or the part is
misaligned, and OUT OF SCOPE when the image is not the product the model was validated
for. Metrics are reported against the deployed decision policy - coverage and REVIEW rate
alongside every precision/recall/F1, plus a coverage-adjusted floor and AUROC confidence
intervals - because a four-state system scored with a two-state metric describes a
classifier the product does not run.

Runs entirely on CPU: 79.6 ms median inference, 47.7 s to train a product.

---

## Resume bullet points

> Pick three to five. The first two carry the most signal.

- **Built an end-to-end industrial anomaly-detection system** (PatchCore/Anomalib,
  FastAPI, React + TypeScript) achieving **AUROC 1.000 and F1 1.000 on a held-out test
  split** for the primary product, running **CPU-only at 79.6 ms median inference** on a
  6-core laptop with no GPU.

- **Designed a four-state inspection policy** (PASS / FAIL / REVIEW / OUT OF SCOPE) that
  abstains instead of guessing, after diagnosing that the model reported an unrelated
  product as "99.75% defective"; identified **anomalous area rather than score** as the
  discriminator and achieved **0 confident verdicts on 40 cross-product images**.

- **Enforced per-product model isolation at three independent layers** - a partial unique
  database index, a profile-keyed engine cache, and construction-time validation -
  verified by **12 dedicated tests** and an end-to-end audit confirming every inspection
  used only its own product's model.

- **Rebuilt the evaluation methodology to eliminate leakage**: moved validation normals
  out of the memory-bank fit (raising the calibration set from 6 to 21 images),
  programmatically verified three disjoint splits, and **reported coverage, REVIEW rate
  and AUROC confidence intervals** rather than a single accuracy figure.

- **Diagnosed and fixed a train/serve skew** in which a known-good part passed in
  training but failed in production, traced to differing resize antialiasing between the
  training and export transforms; restructured training to **calibrate through the
  exported model**, the same path inference serves.

- **Delivered 193 automated tests** (167 backend, 26 frontend) covering OpenCV geometry,
  threshold calibration, four-state decision precedence, model isolation, database
  migration with rollback, and UI components.

---

## Two-minute interview explanation

> **"Walk me through this project."**

It's an industrial visual inspection station. You select which product is on the line,
upload an image, and it tells you whether the part is good, defective, or whether it
can't give you a trustworthy answer.

The model is PatchCore - it memorises patch features from known-good images and scores a
new image by distance to that memory bank. It trains on normal images only; defects are
needed just to calibrate a threshold. It runs entirely on CPU in about 80 milliseconds.

The interesting part isn't the model, it's the decision layer around it. My first version
was a binary pass/fail, and when someone uploaded a photo of a completely different water
bottle it confidently reported "FAIL, 99.75% defective". The model wasn't wrong - that
image genuinely is far from the memory bank - but the *system* gave the wrong answer to
the operator's question. It asserted a defective bottle when the truth was we'd been
shown something else entirely.

So I added two abstention states. OUT OF SCOPE for things outside the validated domain,
and REVIEW for scores where the validation data genuinely can't separate good from bad.
The key insight was that score alone doesn't detect a domain mismatch - one foreign image
scored squarely inside the real-defect range. What separates them is *where* the anomaly
is: a real defect is localised, maybe 20% of the frame, while a foreign product lights up
90-100% of it. A defect is local; a domain mismatch is global.

Then it grew into a multi-product station, which made model isolation the central design
problem - one product's model must never judge another's parts. I enforced that in three
independent places rather than by convention, and tested it directly by feeding each
product the other's images: 40 out of 40 came back out-of-scope with zero confident
verdicts.

The part I'd most want to be judged on is the metrics. My second product only reaches
AUROC 0.87 with two false positives out of six held-out normals, and the README says so
in bold. I report coverage and REVIEW rate next to every F1, because abstention always
flatters precision - you're removing the hard cases - and I publish AUROC confidence
intervals because on 21 test images a point estimate invites far more confidence than the
data supports.

---

## Technical challenges and how they were solved

### 1. The model was right and the system was wrong

**Problem.** A user uploaded a photo of a different water bottle. The station returned
FAIL with 99.75% defect area - technically a correct distance measurement, operationally
the wrong answer.

**Investigation.** I tested two hypotheses and disproved both. Bristle/product colour:
train and test were identically distributed, so colour wasn't it. Geometry: MVTec is
rigidly registered - every image had the same area, centre and angle. What remained was
the *shape* of the anomaly map.

**Solution.** Out-of-scope gates derived from validation statistics: anomalous area above
a margin on the largest genuine defect, and score above a margin on the highest genuine
score. Area turned out to be the load-bearing signal - one external image scored 24.6,
inside the real-defect range, and was caught only because its anomaly covered 92% of the
frame.

### 2. Train/serve skew that both splits reported as zero error

**Problem.** A known-good bottle that training counted as a true negative came back as
FAIL in production - score 9.854 against a 9.465 threshold - while validation and test
both reported zero false positives.

**Root cause.** Anomalib's training transform resizes with `antialias=True`; its *export*
transform uses `antialias=False`. The threshold was calibrated on one image pipeline and
applied to another.

**Solution.** Export first, then calibrate and evaluate *through* `TorchInferencer`,
reading images exactly as the API does. The threshold now describes the numbers
production actually produces.

### 3. Calibrating on six images

**Problem.** Two good toothbrushes were reported as defective. The scores showed why:
they sat *above the median defect*, and the classes genuinely overlapped.

**Investigation.** The deeper issue was sample size. Anomalib's default carves validation
out of the test folder, leaving **six** normal images to estimate the normal score range.
That range topped out at 13.33 while held-out normals reached 15.77.

**Solution.** Take validation normals from the plentiful *training* normals and remove
them from the memory-bank fit - scoring an image the model memorised would report a far
tighter range than reality. Calibration set went 6 -> 21, and a programmatic check refuses
to proceed if any image appears in two splits.

**Honest outcome.** This improved validation AUROC to 0.978 and test AUROC from 0.844 to
0.867 - **but did not fix the two false positives.** The confidence intervals overlap
heavily, so on 21 images that difference is not statistically meaningful. The classes
overlap; no threshold separates them. I documented that rather than tuning until the
number looked better.

### 4. A rotated good part read as a defect

**Problem.** Rotating a good part past about 10 degrees produced a confident FAIL - the
worst possible answer, sending an operator hunting for damage that doesn't exist.

**Solution.** An orientation check that runs *before* the anomaly verdict, with its range
*measured* rather than guessed: validation normals are rotated through 2-30 degrees and
the supported range is the largest angle at which the model still passes them. Beyond it
the station returns REVIEW with an instruction to reposition and recapture.

**The trade-off, measured.** The gate reads the silhouette's principal axis, and damage
can change that outline: **5 of 30 defective toothbrushes scoring 21-25 - far above the
FAIL threshold - were abstained as misaligned** because their damage tilted the silhouette
by 5-10 degrees. Orientation protection converts some confident true positives into
abstentions. It's a safety trade, not a free win, and it's documented as one.

### 5. Reporting metrics for a policy the product doesn't run

**Problem.** The stored "F1 0.9375" came from `score >= threshold` - a two-state rule the
station abandoned when REVIEW was introduced. It described a classifier that no longer
existed.

**Solution.** Metrics are computed by *replaying the deployed decision function* over a
split, so a reported number cannot drift from shipped behaviour. Three views are published
together: decided (with coverage and REVIEW rate), coverage-adjusted (every abstention
counted as an error - the pessimistic floor), and the legacy binary rule explicitly
labelled *not deployed*.

### 6. A migration that silently lost data

**Problem.** Adding four-state verdicts meant widening a SQLite `CHECK` constraint, which
requires rebuilding the table. Two application processes started concurrently and
interleaved the rename/create/copy, leaving an empty table and an orphaned legacy one.

**Also found.** SQLite rewrites foreign-key references when a table is renamed, which
silently repointed `defects.inspection_id` at the dropped legacy table - so every
inspection *that found a defect* returned HTTP 500 while clean ones passed.

**Solution.** `legacy_alter_table` to keep the rename local, index cleanup before
recreation, a recovery path that finishes an interrupted migration, and a tested
backup/restore procedure where restoring itself snapshots what it replaces. Six migration
tests, including one that reproduces the foreign-key bug.

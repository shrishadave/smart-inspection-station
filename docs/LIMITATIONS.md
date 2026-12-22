# Limitations

Everything here is measured, not assumed. Figures come from the runs described in
[the README's results section](../README.md#results).

## Neither product is production-ready

**Bottle** performs perfectly on its held-out split - AUROC 1.0, F1 1.0, zero false
positives and zero missed defects on 42 images. That is *evidence of good behaviour on
42 images*, not a reliability claim. A 95% confidence interval of 1.0-1.0 reflects a
small sample with perfect separation, not certainty about future parts.

**Toothbrush is not fit to run unattended.** On its held-out split it produces **2 false
positives out of 6 normal images**, with AUROC 0.8667 (95% CI **0.710-1.0**). Enlarging
the validation split 6 -> 21 and raising the coreset ratio 0.01 -> 0.05 did not fix them:
the two images score *above the median defect*, so the classes genuinely overlap and no
threshold separates them. It is usable only with an operator reviewing every FAIL.

## Sample sizes are small

| Split | Bottle | Toothbrush |
|---|---:|---:|
| Held-out test images | 42 | 21 |
| of which normal | 10 | **6** |

Six normal images is a thin basis for a false-positive rate. One image changing its
verdict moves it by 17 percentage points. Treat single-point comparisons between models
as indicative, not decisive - which is why every AUROC is published with its interval.

## Validation is optimistic relative to test

Toothbrush scores **0.9778** on validation and **0.8667** on held-out data. Validation
should not be read as an accuracy forecast; it is a *decision-making* instrument for
thresholds and model selection.

## The MVTec test split has been inspected many times

The split labelled "held-out test" was untouched during calibration and model selection,
and is reported honestly on that basis. But across this project's development it has now
been scored repeatedly while evaluating successive models. **It is a previously
held-out split, not a pristine independent test set**, and a fresh dataset would be
needed for a truly independent estimate.

## Out-of-scope detection is behavioural, not recognition

A foreign product is caught because its anomaly map covers the whole frame - **not**
because the station knows what it is looking at. Bottle and toothbrush separate cleanly
in both directions (40/40 out-of-scope, 0 confident verdicts), and two external
photographs of a different water bottle were rejected. But:

- Two *similar* products - say two sizes of the same bottle - would not reliably
  separate this way.
- A different product photographed *exactly* like the trained one - top-down, square
  frame, same lighting, same scale - could still slip through.

**Product selection is the operator's responsibility. The gate is a safety net, not a
classifier.**

## Orientation protection has real gaps

| Gap | Detail |
|---|---|
| **180-degree rotations** | A principal axis is 180-degree periodic, so a part mounted backwards measures as correctly aligned. Confirmed: a toothbrush rotated 180 degrees returns FAIL, not a misalignment warning |
| **Bottle has no protection at all** | A top-down bottle fills the frame and has no measurable principal axis, so the check disables itself. Rotated bottles are still reported as defects |
| **Damage can look like misalignment** | The gate measures the silhouette. **5 of 30 defective toothbrushes** (scoring 21-25, far above the 11.42 FAIL threshold) were abstained as `misaligned_product` because the damage tilted their outline by 5.6-10.5 degrees. The parts were correctly placed; their shape had changed |
| **The floor can be looser than measured** | The enforced range is never tighter than +/-5 degrees even when the model measures tighter, because the angle estimate itself carries a degree or two of noise. Inside that gap a correctly placed part can still be misjudged |

The third row is the important one: orientation protection **converts some confident true
positives into abstentions**. It is a safety trade, not a free improvement.

## Known behaviour on the full test folder

Replaying the *entire* test folder - which mixes the validation and test halves, so it is
**not** a clean metric - surfaces behaviour the small held-out split does not:

- Toothbrush: **1 missed defect** (`defective/004`, score 11.02 against an 11.42
  threshold) returned as PASS.
- Toothbrush: 5 defective images abstained as `misaligned_product` (above).
- Bottle: 3 of 20 normals and 1 of 63 defectives routed to REVIEW.

## Model and dataset constraints

- **The toothbrush category has only 60 training images**, of which 45 are used for the
  memory bank after the validation holdout. PatchCore has little to memorise.
- **Pixel-level F1 is ~0.63** on bottle, so bounding boxes are coarser than the heatmap.
  The heatmap localises defects well; the box around it is loose.
- **CPU-only, 7.7 GB RAM.** The deliberately light configuration (ResNet18, small
  coreset) trades accuracy for the ability to train and serve on a laptop. A GPU and
  `wide_resnet50_2` would likely close much of the toothbrush gap - untested here.
- **One product trains at a time.** A PatchCore coreset fit saturates this CPU; a second
  training request returns 409 rather than queueing.
- **Custom image-folder datasets are not implemented.** Products are configured from
  MVTec AD categories. The schema and services already carry a `folder` source kind, so
  adding them needs no migration.

## Operational constraints

- **Demo mode does not enforce orientation** and performs no real anomaly detection. It
  exists so the UI can be driven without a trained model, and every response and the UI
  badge label it as not-real-AI.
- **Thresholds are per-model.** Switching the active model changes the decision bounds,
  and historical inspections keep the thresholds they were judged under.
- **The station has no authentication, rate limiting or multi-user support.** It is a
  portfolio demonstration, not a deployed industrial system.

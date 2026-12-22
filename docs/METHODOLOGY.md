# AI methodology

## The model

**PatchCore** (Roth et al., 2022) via [Anomalib](https://github.com/open-edge-platform/anomalib)
2.9.1. It is a *memory-bank* method, not a classifier: a frozen ImageNet backbone
extracts patch features from known-good images, a greedy coreset keeps a representative
subset, and an unseen image is scored by the distance from each of its patches to the
nearest patch in that bank.

Two consequences shape the whole product:

1. **It is trained on normal images only.** No defect labels are needed to fit it -
   defects are only needed to *calibrate* a threshold.
2. **It answers one question: "how far is this from the normals I memorised?"** A photo
   of a different product is enormously far away. The honest model output is a huge
   score, which is why a separate out-of-scope concept is necessary rather than optional.

### Configuration and why

| Setting | Value | Reason |
|---|---|---|
| Backbone | `resnet18` | CPU-only, 7.7 GB RAM. PatchCore's default `wide_resnet50_2` is far heavier |
| Layers | `layer2 + layer3` | Standard PatchCore mid-level features |
| Input | 256 x 256 | Anomalib's pre-processor resizes to this |
| Coreset ratio | 0.01 (bottle), 0.05 (toothbrush) | Selected on validation - see below |
| `post_processor` | **disabled** | Anomalib's post-processor min-max normalises scores; every anomalous image came back as exactly `1.0`, which makes an F1 sweep meaningless. The raw distance is needed |
| Workers | 0 | Windows DataLoader spawn deadlocks |

The greedy coreset is `O(selected x candidates)`. Bottle's 209 images yield ~214k patch
candidates, so the library default of `0.1` means ~21,400 greedy selections - about
**35 minutes** on this CPU. `0.01` (~2,100 selections) is the paper's efficiency setting.

## Data splits

Three strictly disjoint sets, verified in code (`splits.verify_disjoint` raises if any
image appears twice):

| Split | Contents | Used for |
|---|---|---|
| **fit** | Training normals, minus the held-out fraction | Building the memory bank |
| **validation** | Held-out training normals **+** the validation half of the test folder | Every threshold, band, gate and model-selection decision |
| **test** | The other half of the test folder | Reported metrics only |

### Why validation normals come from the training set

Anomalib's `ValSplitMode.FROM_TEST` carves validation out of the *test folder*, which
left toothbrush with **six** normal images to estimate the normal score range from. The
range it produced (max 13.33) badly under-covered reality - held-out normals reached
15.77 - and that gap is exactly what turned two good parts into FAILs.

Taking validation normals from the plentiful training normals fixes the sample size.
They are **removed from the memory-bank fit**, because scoring an image the model
memorised would report a normal range far tighter than reality.

| | Validation normals before | after |
|---|---:|---:|
| Toothbrush | 6 | **21** |
| Bottle | 10 | **62** |

Anomalib's default is also `ValSplitMode.SAME_AS_TEST`, which would calibrate on the
very images used to report results. The project overrides it explicitly.

## Calibration - validation only

Four quantities are fitted, all on validation, never on test:

1. **Image threshold** - the F1-optimal point on validation image scores. If no
   defective validation samples exist, it falls back to a percentile of normal scores
   and the model is reported as `ready_limited`, not `ready`.
2. **Pixel threshold** - fitted *independently* from validation anomaly maps against
   their ground-truth masks. It is a different quantity on a different scale; for the
   active toothbrush model the two are 11.42 and 15.75.
3. **REVIEW band** - the score interval where validation cannot separate the classes.
   If they separate, it is the empty gap between the highest normal and lowest anomalous
   score; if they overlap, it is the overlap. It always brackets the threshold and is
   capped at 15% of the score range so it cannot swallow the scale.
4. **Out-of-scope gates** - a margin above the most extreme thing validation showed:
   `score >= max(validation scores) x 1.25`, and
   `area >= max(validation defect area) x 1.8`, clamped to [35%, 80%].

### Calibration runs through the exported model

Anomalib's *training* transform resizes with `antialias=True` while its *export*
transform uses `antialias=False`. Calibrating on the training path and serving through
`TorchInferencer` shifts borderline scores enough to flip verdicts - a known-good bottle
that training counted as a true negative came back as FAIL at serve time (9.854 against
a 9.465 threshold) while both splits reported zero false positives.

The trainer therefore **exports first, then calibrates and evaluates through
`TorchInferencer`**, reading images the way the API does. The threshold describes the
numbers production actually produces.

## Out-of-scope detection

**Anomalous area, not score, is the discriminator.** Measured: genuine MVTec defects
cover at most ~51% of the frame, while photographs of a different product came back at
92-100%. Score alone is not enough - one external image scored 24.6, comfortably inside
the genuine-defect range - but its anomaly covered 92% of the frame, which no real
defect does. **A defect is local; a domain mismatch is global.**

This is a *behavioural* check on the shape of the anomaly map, **not product
recognition**. See [LIMITATIONS.md](LIMITATIONS.md).

## Orientation protection

A good part rotated past the supported range used to come back as a confident FAIL. The
supported range is measured rather than guessed: validation normals that pass when
aligned are rotated through 2-30 degrees (with reflect padding, so no black corners are
introduced), and the range is the largest angle at which at least 90% still pass.

The check uses the silhouette's principal axis and only speaks about parts whose
silhouette still matches the profile. It disables itself for rotationally symmetric
parts, which have no measurable axis.

## How metrics are calculated

A four-state system scored with a two-state metric reports a classifier the product does
not run, and abstention always flatters precision and recall because the hard cases are
the ones removed. So three views are reported together:

| View | Definition |
|---|---|
| **Decided** | Precision / recall / F1 over PASS + FAIL only, always shown beside **coverage** and the **REVIEW rate** |
| **Coverage-adjusted** | Every abstention counted as an error - an abstained defect is a miss, an abstained normal a false alarm. The pessimistic floor |
| **Binary at threshold** | `score >= image_threshold`, the legacy two-state rule. Kept only for comparison with published PatchCore numbers; **not the deployed policy** |

AUROC is threshold-free, computed on all scored images, and always carries its sample
count and a Hanley-McNeil 95% confidence interval - on 21 images a point estimate invites
far more confidence than the data supports.

Metrics are computed from the verdicts the station actually produced by replaying the
deployed decision function, so a reported number cannot drift from shipped behaviour.

## Model selection

Candidates are trained, then compared **on validation only**. The incumbent is re-scored
on the same validation split for a like-for-like comparison, and a new model is promoted
only if it beats the incumbent. The held-out test split is read **after** selection is
locked.

This refused a promotion twice in practice: a toothbrush candidate at 0.9746 against an
incumbent at 0.9778, and a bottle candidate at 0.9974 against 1.0. Both were registered
inactive and the incumbents kept.

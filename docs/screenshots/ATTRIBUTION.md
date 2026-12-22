# Screenshot attribution and licensing

The repository's source code is MIT licensed. **These screenshots are not uniformly
MIT**, because two of them contain rendered imagery from the MVTec AD dataset.

| File | Contains dataset imagery? | Licence |
|---|---|---|
| `inspect.png` | **Yes** - a bottle under inspection, plus thumbnails | CC BY-NC-SA 4.0 (derived from MVTec AD) |
| `history.png` | **Yes** - inspection thumbnails | CC BY-NC-SA 4.0 (derived from MVTec AD) |
| `products.png` | No - interface text and metrics only | MIT, with the rest of the project |
| `analytics.png` | No - charts and aggregate figures only | MIT |
| `model.png` | No - metrics and decision bounds only | MIT |

## Attribution

The two dataset-derived screenshots show images from, and overlays computed on, the
**MVTec Anomaly Detection (MVTec AD)** dataset:

> Paul Bergmann, Michael Fauser, David Sattlegger, Carsten Steger.
> *MVTec AD - A Comprehensive Real-World Dataset for Unsupervised Anomaly Detection.*
> IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR), 2019.
>
> Dataset (c) MVTec Software GmbH, licensed under
> [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
> https://www.mvtec.com/company/research/datasets/mvtec-ad

Under CC BY-NC-SA 4.0 these two files may be used **non-commercially**, must carry the
attribution above, and must be shared under the same licence. The dataset itself is not
redistributed in this repository - it is downloaded at setup time by
`scripts/fetch_mvtec.py`.

If you fork this project for any commercial purpose, remove `inspect.png` and
`history.png`, or replace them with captures of your own imagery.

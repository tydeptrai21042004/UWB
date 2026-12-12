# Deployment v6.2

Use `export_js.py` to publish the three original passive U-FusePF checkpoints as `web/weights/js/model.json` and `manifest.json`. See the root README for full-stack Vercel setup. The older active scalar-range training instructions below are research/legacy, not used by v6.2.

# Offline training — passive U-FusePF (v6.0)

Use the original CIR/variance reference CNN training. From repository root:

```sh
python -m pip install -r python_training/reference/requirements.txt
python python_training/train_reference.py quick-run
python python_training/publish_passive.py python_training/reference/results/quick/checkpoints/case1_seed11 --provenance synthetic
```

The publisher writes the three checkpoints and manifest into `web/weights/passive/`. Commit these files together, pull locally and restart the gateway. For real training data, configure the reference MAT dataset and use measured provenance only when justified. See the root README. The older scalar-range trainer below is archived for reproducibility and is not used by the new gateway.

---

# Legacy active scalar-range training

## Quick start

Use Python 3.10+ with NumPy and SciPy. From this folder:

```sh
python -m pip install -r requirements.txt
python train_active.py
```

The default run downloads real DWM1000 CSV recordings, validates their structure, trains and validates a compact range correction model, evaluates held-out measurements, and exports JSON. Internet is required only for the first download. After that:

```sh
python train_active.py --offline
```

The first run creates `data/` (raw CSV cache) and `results/training_report.json`. The model is written atomically to `../web/weights/active.json`. Restart the Node gateway to load the exported weights. No GPU, TensorFlow, PyTorch, database, or cloud service is needed. A download or validation error exits nonzero without substituting synthetic measurements or replacing existing weights.

## Dataset and experimental design

Source: https://github.com/ewine-project/UWB-localization/tree/master/data/localization

K. Bregar and M. Mohorčič, “Improving Indoor Localization Using Convolutional Neural Networks on Computationally Restricted Devices,” IEEE Access 6 (2018), 17429–17441. DOI: https://doi.org/10.1109/ACCESS.2018.2817800. The source documentation identifies DWM1000 measurements; data license CC BY-SA 4.0. Cite the source and comply with its license if redistributing the downloaded data or adaptations. Raw data are not redistributed here.

| Split | Source file | Documented raw rows |
|---|---|---:|
| Training | dataset1/tag_room0.csv | 4,800 |
| Validation | dataset1/tag_room1.csv | 5,100 |
| Test | dataset2/tag_room0.csv | 3,500 |

The first two are distinct fixed-tag recordings from the first environment; the test recording is from a second environment. These are publisher-documented row counts, not counts independently downloaded in the delivery environment. Training never randomly mixes repeated samples from a recording across splits. Downloaded file SHA-256 fingerprints, accepted/excluded sample counts, and LOS/NLOS counts are recorded. The source is the publisher's `master` branch, not an immutable release; preserve the cache and fingerprints for exact repeatability. Each recording is validated against its published row count, format and a range/coordinate unit consistency check. If GitHub is unavailable, download the exact files manually from the source repository and place them at `data/dataset1/tag_room0.csv`, `data/dataset1/tag_room1.csv`, and `data/dataset2/tag_room0.csv`, then run `--offline`.

## Algorithm: two separate, explicit modes

**Active (legacy research, not deployed in v6.2):** `python train_active.py` uses real eWINE direct ranges and exports compact format 3 by default (format 2 via `--export-format 2`). Two scalar experts (constant offset and robust affine) are fitted on training observations. Both see the same range, not independent radio modalities. Training residuals yield distance-conditioned scale curves at quantile knots. On validation data, global priors are proportional to `1/(MAE^2 + 1e-4)` and local reliabilities to `1/scale`. Normalized products fuse expert distances, and the local scale is validation-calibrated. Total scale is `sqrt(local_scale^2 + (0.25*(d1-d2))^2)`, inflated outside training support. The live filter uses 95% Student-t(4) plus 5% broad Student-t(3), broad scale 7 ns × c = 2.098547206 m, and resamples at ESS < 60%. It retains active trilateration, 200 particles and the existing reset policy. Confidence is the mixture probability of error within 25 cm, not an NLOS classifier. `--legacy` explicitly selects the old format-1 calibration and single Student-t PF. The public prior is shared across six links; use local CSV for hardware-specific calibration. Static held-out configurations are not synchronized trajectories.

**Original (exact training source, deployed through JavaScript export):**

```sh
python -m pip install -r reference/requirements.txt
python train_reference.py quick-run
python train_reference.py full
```

The supplied `simulate-python-main(3).zip` algorithm is preserved in `reference/` with the original model, training, fusion and particle-filter source, configs, converter, tests and demo MAT. The two CNNs consume actual dynamic/background CIR and variance profiles; the six-channel network estimates local reliability and uncertainty. The passive expected path is `(|x-a_i|+|x-a_j|)/c`, unlike direct active tag-anchor range `|x-a_i|`. The bundled MAT is synthetic, as the original README states. For real passive experiments convert the original MATLAB recordings using `reference/scripts/convert_original_matlab_data.py` following `reference/docs/`. This runner never writes active.json. The v6.2 firmware provides CIR acquisition and the Vercel JavaScript backend executes the original CNNs. PyTorch is required for training and export only.

## Optional local calibration

To fit actual device-specific coefficients, prepare a CSV with fields:

```text
split,session,link,measured_m,true_m
```

Use `train`, `val`, `test` splits, distinct session IDs between splits, and at least 20 real measurements for every split and every link (all six links listed above). Obtain true distances from a surveyed physical setup. Keep tag/anchor height consistent with the 2D geometry or compensate externally. Run:

```sh
python train_active.py --csv measured_ranges.csv
```

This rejects session leakage and invalid ranges, fits each hardware link independently, and records held-out metrics. The public-data model is an initial calibration prior; validate or replace it using local data before relying on it for physical accuracy.

## Verification

```sh
python -m unittest -v test_training
```

The tests generate small temporary fixtures to exercise the parser, HTTP download/cache logic, export, split policy, local calibration, and static three-anchor evaluation. No dummy training datasets are shipped. Node.js 22.16+ also enables the Python-to-TypeScript inference test. The delivery environment had no external DNS access; the genuine CSV download and measured-data training could not be completed here. The previous synthetic scalar-range weight file has been removed from v6.2.


### v5.0 compact export

`python train_active.py` selects robust fitting scale and 3/5/7 uncertainty knots using validation MAE plus 0.05 times confidence Brier score. Test data remains held out. The report contains candidate scores and the compact export's size, chosen precision, and maximum sampled differences for distance, scale and confidence. Deduplication is exact after optional rounding. No extra dependency is needed. Public weights share all six links; the diagnostic weights can have distinct overrides. `--csv calibration.csv --geometry fixed` requires only tag links 0-4, 1-4 and 2-4, each with >=20 observations for each split. `--geometry all` (default) requires all six. A fixed-only bundle cannot be loaded into dynamic geometry. Local optional `condition` labels produce LOS/NLOS test metrics. The public dataset source is unchanged; fingerprints are recorded in the report, not pinned to an independently verified commit.

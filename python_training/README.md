# Offline training — UWB TagTrack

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

## Algorithm

The original DOCX proposes passive CIR-based tracking. Your deployed hardware has a carried tag, so the appropriate adaptation is active direct-range calibration with the confidence-aware Student-t Particle Filter already implemented in TypeScript.

- Ground-truth link distance is the Euclidean distance between the recorded tag and anchor positions. The deployed model uses only measured range, since the compact ESP packet does not include CIR or radio-quality features.
- Candidate corrections (identity, constant offset, robust affine) are fitted on training measurements and selected using validation MAE. The residual Student-t scale is fitted on validation data. Test samples are never used for fitting or selection. A correction is not guaranteed to improve held-out accuracy.
- A public pairwise calibration prior is shared across three tag links (0-4, 1-4, 2-4) and three optional anchor links (0-1, 0-2, 1-2). No claim is made that the source captured six simultaneous links or calibrated your specific boards.
- The exported JSON remains format 1 and uses IDs [0,1,2,4], exactly three anchors, tag ID 4, Student-t degrees of freedom 4, per-link coefficients and uncertainty. The online tracker uses 200 particles. Confidence is a model-based probability for absolute error <=0.25 m, not a proven accuracy guarantee.
- Evaluation reports raw and calibrated range MAE/RMSE/P90, LOS/NLOS results, observed vs predicted error coverage, and 300 static three-anchor configurations assembled from held-out measurements at the same stationary tag location. Raw/calibrated coverage and common-accepted errors are reported. The assembled configurations are not synchronized real trajectories, and this test does not evaluate temporal PF or moving-anchor performance. Repeated draws are not independent physical experiments.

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

The tests generate small temporary fixtures to exercise the parser, HTTP download/cache logic, export, split policy, local calibration, and static three-anchor evaluation. No dummy training datasets are shipped. Node.js 22.16+ also enables the Python-to-TypeScript inference test. The delivery environment had no external DNS access; the genuine CSV download and measured-data training could not be completed here. The initial `web/weights/active.json` is an explicitly labelled synthetic demo model from the previous version, not a measured-data model.

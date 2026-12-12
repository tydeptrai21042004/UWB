# ETH measured UWB benchmark patch

Extract into the root of the uploaded UWB repository, overwriting matching files. Commit/push, then copy `COLAB_ETH_MEASURED_CELL.py` to a single Colab cell. The cell deletes only `/content/UWB`, not the dataset cache. It does not invoke the old MATLAB download/converter. To run locally, install reference/requirements.txt and requests, then invoke:

```bash
python python_training/reference/scripts/run_eth_measured.py --cache ./eth_cache --output ./eth_results --epochs 50 --cases 1 2 3 --seeds 11 22 33
```

## Data provenance and size

ETH Zurich, Anton Ledergerber (2020), DOI: https://doi.org/10.3929/ethz-b-000397625 . The two required files are the public measured CIR pickle (47.49 MB) and motion capture pickle (28.38 MB), as listed by the ETH repository. The 1,064.03 MB video is not needed or downloaded. Only the official ETH HTTPS endpoints are used. Cached downloads are checked using locally recorded SHA256 and expected file-size ranges; this is not an independently published checksum. The runner does not accept arbitrary pickle files. It stops on a failed download/schema/preprocessing check. No generated observations, augmentation or synthetic NLoS/dropout scenarios are used in this path. The old repository's demonstration and simulation tools remain unchanged for their original use, but are never called to generate input in this runner.

## Preprocessing and protocol

- Decode signed 16-bit I/Q, normalize by RXPACC, align fractional first-path offset using the documented packet format and sampling period; retain common positive-delay support 0–26 ns, interpolating on a 0.25 ns grid. Interpolation does not create new independent physical measurements.
- Aggregate each directed link in disjoint 100 ms windows (default), minimum five packets per direction; compute mean magnitude and sample magnitude variance, then average reciprocal directional statistics. Use the first stationary segment (2–12 s) as a fixed reference, not a verified empty-room background. Process the walking interval (17–104 s), based on the 2020 paper. Reject incomplete windows, missing/unsupported Vicon labels, and out-of-range delay labels. All counts are in `dataset_audit.json`.
- Use ETH's documented Vicon antenna/object offsets and quaternion convention. Ground truth xy comes from motion capture, and ToF training labels are derived from planar bistatic geometry. They are not independently measured reflection delays.
- Keep existing neural network architecture and 500-point model input (resampling the 105 aligned profile values). Use three consecutive held-out trajectory partitions, 3 seeds, 50 epochs, batch 128, timestamp-level validation and no artificial corruption. Validation selects a checkpoint; random timestamp validation is not an independent trajectory. All methods share held-out windows. Existing repository PF uses its original fixed bounds and the adapted filters use anchor-derived bounds. Results on a single recording do not establish cross-environment generalization.
- `los` is the existing internal clean/no-injected-corruption code path; result rows are labeled `measured`, not verified LOS. Corruption classification AUC is undefined and left NaN.

## Baseline attribution

1. Li et al., Multi-Static UWB Radar-based Passive Human Tracking Using COTS Devices, IEEE AWPL (2022), DOI 10.1109/LAWP.2022.3141869. Existing CIR-CNN and variance-CNN architecture ports + repository PF, retrained on the same ETH preprocessing. Not exact reproduction of their MATLAB resampling/training protocol. Source https://github.com/CLongLi/UWB-Radar-Pedestrian-Tracking .
2. Ledergerber & D'Andrea, A Multi-Static Radar Network with Ultra-Wideband Radio-Equipped Devices, Sensors 20(6), 1599 (2020), DOI 10.3390/s20061599. Added adapted classical first sustained variance-threshold (beta=1.3, Nseg=5) plus 200-particle filter (1 ns Gaussian likelihood, 10 m/s diffusion). Uses the common windowed magnitude variance, not the paper's complete recursive complex spline and background filter. Skips undetected links, reports ToF error on detected links and detection coverage, while tracking RMSE uses all test frames. This is a paper-inspired baseline, not an exact numerical reproduction.
3. Two existing stabilized equal-PF variants and U-Fuse equal PF are controls; U-FusePF proposed remains unchanged in architecture/fusion.

Seven rows per case/seed; default 63 rows. Outputs include raw/summary CSVs, tracking plots, statistical comparisons, checkpoints and dataset audit. No results are prefilled. Since all cases are from one recording and repeated seeds are not independent subjects, statistical tests are descriptive; do not interpret seed-level p-values as independent human-subject evidence.

`PREPARE_ONLY=True` runs download and real preprocessing without training. For a short real-data training check, use `EPOCHS=1`, `CASES=[1]`, `SEEDS=[11]`. Optional `EXPORT_JS=True` exports research checkpoints separately, without overwriting deployed weights. Live device input calibration/resampling compatibility is not verified and should be checked before deployment.

## Verification in build environment

- Original reference pytest suite: 12 passed after patch integration.
- Separate in-memory parser/schema fixture: conversion and one-epoch CPU integration with seven methods passed. These fixtures are software tests only, not experimental data or published accuracy results; none are included in the runtime download or benchmark.
- Actual ETH HTTP download could not be executed because DNS/network access is unavailable in the build environment. The file IDs, sizes, schema and packet-decoding convention were checked against ETH's official record and example script. Full measured-data conversion and GPU training remain unverified until run on Colab. No claims of achieved RMSE or exact paper parity.

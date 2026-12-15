# Mode 5 display and passive research extension

Apply the files from this patch to the root of UWB-main. No ESP32 firmware, radio protocol, HTTP endpoint, existing model weight or other tracking mode is modified. Redeploy the web frontend; no firmware flash is needed for this change.

## Mode 5
- Six undirected geometry edges for any selected fixed tag. Three tag edges are live ranging; other edges are dashed geometry-only. Orange means changing signal, green means fresh, grey means no live evidence/geometry. Without measured geometry the map is explicitly schematic.
- Weighted mean of existing likelihood cells at >=85% of the maximum. Ambiguous estimates, or a centroid falling in a low-likelihood valley, are rejected. The ring is weighted spatial spread, not a calibrated confidence interval.
- Short causal forecast (1 second) from recent centroid time series using least squares, capped to map bounds, rejected for sparse, stale, discontinuous, stationary, inconsistent or implausibly fast estimates. Solid blue = estimated history, dashed purple = forecast. No CIR or extra links are collected. No measured human position is claimed.
- Clears history across stop, reboot, ambiguity or stale fusion. Existing 30-second calibration retained; its continuity handling is not revised here.

## Passive research
Run the updated `KAGGLE_PASSIVE_PAPER_CELL.py` as a single cell (Internet + GPU). It clones the repository, prepares the same ETH and Bristol data and exports a ZIP even after a failed run. Both datasets must prepare successfully before training. Raw cap unchanged (615 MB); converted + raw cache cap 1 GB.

The original 72-row main table is retained, comparing three paper adaptations and U-FusePF, with 2 datasets, 3 time splits, 3 seeds, 50 epochs. The baseline fidelity statements remain unchanged. The new `--extended` flag adds 8 ablation variants and 12 PF/disagreement sensitivity settings, using already-trained model predictions with identical test samples and fixed PF seed. No additional GPU training for these rows. Modality-only ablations use their own expert scale; fusion gate ablations keep the full uncertainty scale; fixed uncertainty uses the validation-derived global scale; no-adaptive-PF also removes the mixture component. These are inference-time interventions, not retrained network ablations. The full ablation is the reference for the sensitivity table (repeated row).

`--training-sweep` adds a separate one-factor training sensitivity on Case 2 (or first selected case if 2 is unavailable), all requested seeds. Learning rate half/double (default .001; fusion network uses 2x the configured rate) and batch size half/double (default 128). The default main-case result is reused. Never select settings using test metrics. This is a descriptive sensitivity analysis, not hyperparameter optimization. Set `RUN_TRAINING_SWEEP=False` in Kaggle cell to skip additional CNN training if runtime is constrained.

Default counts: main 72, ablation 144, inference sensitivity 216, training sensitivity 30 (including repeated reference rows); 462 table rows total, not independent observations. Main 54 model fits; optional training sweep 72 extra, 126 total. Existing per-case link-dropout analysis is retained and not included in these counts. Training artifacts are kept in per-dataset/per-configuration directories. Full GPU runtime, actual data acquisition, field tracking accuracy and browser visual behavior have not been verified here. This patch does not change the existing network training objective or preprocessing protocol, and does not claim reproduction parity with original papers.

New files: paper_ablation_raw.csv / summary.csv, paper_sensitivity_raw.csv / summary.csv, paper_training_sensitivity_raw.csv / summary.csv. Summaries are grouped by dataset and variant/setting (mean and SD), not by test-selected best configuration. Existing main CSV/TeX remain separate.

## Verified locally
- `cd web && npm test`: 209 passed.
- `cd python_training/reference && PYTHONPATH=src pytest -q tests`: 25 passed (fixture tests, not measured-data experiments).

# UWB revision — Mode 5 default, presentation and passive research

Apply this root-relative overlay to the uploaded `UWB-main (1)(8).zip` repository (commit a273b919b31e616098c3e3a960195c83223a19e4a889d2fa972b1787a51bf380). This includes the earlier Mode 5 revision because that uploaded archive still contains the pre-revision firmware. No deletion required. Flash all four ESP32 boards once; then redeploy `web` to Vercel. The `config5` NVS key defaults to Fixed mode with node 4 as Tag; subsequent selections persist. Original DW1000Ranging source/PHY/pins are unchanged; previous scalar and OLED changes are retained. Mode 5 is still device-free scalar motion estimation, not supervised CIR localization.

## UI

- Navigation is Mode 1–5; the overview highlights Mode 5. The Normal interface hides diagnostic links, dense advanced controls and repeated thesis credit. The device/geometry controls needed to start remain accessible. Developer Mode retains original technical controls, status strings and diagnostics, plus a rolling 500-event timestamped console (HTTP failures, network failures, JavaScript errors, calibration transitions and observed raw status fields). Export JSON and Clear buttons are available. No credentials/headers are collected; IP addresses may appear in diagnostics. The log is in-memory per page, not a firmware serial capture.
- Shared countdown renders a real acquisition deadline, not a timer triggered simply by page opening. Mode 1 waits until all three ranges have been observed. Mode 2 retains original pause and readiness logic. Modes 3/4 share their calibration start. Mode 5 checks three calibrated links. Zero seconds is not automatically successful: show collecting, partial, ready or error. The UI does not shorten acquisition or imply hardware accuracy. Mode 5 geometry cache is keyed by the identified device addresses/IDs.
- No ESP32 cross-compile, live RF validation or browser visual regression was performed.

## Passive paper benchmark (Mode 2)

Main comparison: exactly three unique paper DOI baselines + U-FusePF. `paper_baselines.py` defines the registry. See `python_training/reference/docs/PAPER_BASELINES.bib`. Methods are adaptations/reproductions for common 2D input, not certified original implementations.

1. Ledergerber & D'Andrea (2020), DOI 10.3390/s20061599: existing variance threshold and independent PF adaptation (not original recursive spline implementation).
2. Ninnemann et al. (2021), DOI 10.3390/s21072383: CIR-EM via inverse elliptical interpolation across a 10 cm grid, average all link heatmaps, argmax. Uses positive background-subtracted amplitudes for furnished rooms, unlike original static chamber setup. No proposed PF, no learning.
3. Li et al. (2022), DOI 10.1109/LAWP.2022.3141869: select one Variance-CNN + repository PF comparator, trained from scratch. The MATLAB repository is the reference; exact parity not verified.
4. U-FusePF: existing proposed CIR/variance reliability fusion and adaptive PF. Other Li variants and residual peaks no longer appear in measured main tables. Existing link-dropout ablation CSVs remain separate, not physical measurements.

## Two independent datasets with byte budget

- ETH Zurich (10.3929/ethz-b-000397625): official UWB and Vicon files, 47.49 + 28.38 MB reported by existing acquisition config; strict raw cap 105,000,000 bytes. Six bidirectional links, 100 ms nonoverlapping windows.
- Bristol (Scientific Data 2022, DOI 10.1038/s41597-022-01776-7; data collection DOI 10.6084/m9.figshare.c.6078021): official CSV article IDs 21113686 (background) and 21113683 (target). Full CSVs reported as 234 MB and 2.31 GB; use deterministic first 60,000,000 and 450,000,000 bytes respectively. HTTP range request or bounded stream, complete CSV lines only. Never downloads entire target. Verify chronology and recorded schema, PAC >=64, fractional alignment, positive-delay support, one-second nonoverlapping windows, all 21 bidirectional links, at least five packets/link/window. Retain all complete target windows including delays outside model support; audit count. Geometry from published Table 2, planar ground-truth coordinate-derived delays, not direct measured reflection labels. Distinct recording environment from ETH. Subset is not the entire Bristol dataset; no claims about full dataset performance.
- Raw total caps: 615,000,000 bytes (615 MB decimal). Converted cache is checked against 1,000,000,000 bytes before training. The existing Active Valencia archive cap is 45 MB, so normal Active + Passive raw caps total 660 MB. Model checkpoints, code, outputs and package installations are not dataset bytes. Retries may cause extra network traffic. The optional author-processed Li dataset is **the same ETH recording**, disabled by default and outside this two-dataset cap; do not enable it for the budgeted main experiment.
- Both datasets must prepare successfully before GPU training. No synthetic fallback or pretrained weights. Converter tested on generated CSV fixture only; actual public file access was blocked by DNS in the test environment. If source header/order/schema differs or no complete windows remain, fail explicitly instead of fabricate observations.

## Experimental protocol

Three chronological held-out thirds (each case trains on other two), separate validation timestamps from training portion, 3 seeds (11,22,33), 50 epochs, batch 128. 2 × 4 × 3 × 3 = 72 result rows. Deterministic methods repeated across seeds do not provide independent observations; cases overlap in training sets, so do not interpret row count as independent subjects. No measured-data augmentation. Per-dataset summary, raw results, source DOI, fidelity, dataset audit, CDF/trajectory plots, checkpoint and LaTeX comparison table. Comparison uses dataset-specific geometry and timing, no claim of cross-dataset transfer. The default dual runner exports ETH-derived weights only, whose live preprocessing compatibility is not yet established. Bristol 21-link weights are not deployed.

### Kaggle

After uploading this overlay to GitHub, paste `KAGGLE_PASSIVE_PAPER_CELL.py` into one Kaggle Python cell (Internet and GPU enabled). It clones or updates the repository, installs dependencies, automatically downloads both datasets, trains from scratch and archives results even on failure. For active + passive use `KAGGLE_DUAL_MODE_CELL.py` (TRAIN_LI2022=False). For a quick data preflight, run `python python_training/reference/scripts/run_paper_passive.py --cache /path/cache --output /path/results --prepare-only`. Full training duration is not verified.

## Verification

126/126 web tests (including integration checks), 43/43 Python tests (including converter and CIR-EM fixture), 2/2 C++ mocked firmware host suites, Python compilation, JavaScript syntax and ZIP integrity. These are software checks only. Actual Bristol/ETH acquisition and complete GPU training were not executed. No physical tracking accuracy claims are made.

# Lightweight real UWB datasets — update

Apply these files at the repository root, replacing existing files with the same paths. No weights, raw datasets, firmware or CNN architecture changes are included. The previous Bregar converter is retained for legacy experiments, but the new default Colab cell never calls it.

## Run

1. Upload the patch files to GitHub and commit them.
2. Copy the entire updated `COLAB_DUAL_MODE_CELL.py` into one Google Colab cell; select a GPU runtime. If the repository is private, add `GITHUB_TOKEN` to Colab Secrets and set `USE_GITHUB_SECRET=True`.
3. Execute the cell. It clones a fresh repository, keeps verified cache files, trains Active and Passive independently, validates the passive benchmark rows, exports weights and downloads the result archives. `ACTIVE_MAX_WINDOWS=1000` is a cap per anchor/split, not a guaranteed number of windows.

## Download budget (decimal MB)

| Source | Published size | Per-file raw payload cap |
|---|---:|---:|
| Valencia `data.zip` | 38.20 | 45 |
| ETH `UWBDefaultCH4.pkl` | 47.49 | 65 |
| ETH `ViconDefaultCH4.pkl` | 28.38 | 40 |
| Total | 114.07 | 150 |

Caps apply to the stored dataset payloads, not cumulative network transfers after retries, dependency installs, extracted files, prepared data or results. The new active cache is `/content/UWB_VALENCIA_DATA`; the passive cache is unchanged. Old Bregar cache files are not deleted automatically. Do not download the 216.4 MB processed Valencia CSV or ETH video. The active archive is verified against the official MD5; ETH caches use the existing local SHA256 manifest verification (not an independently published hash).

## Method and limitations

- Valencia raw measurements: DOI https://doi.org/10.5281/zenodo.22690295, CC BY 4.0. Source schema documentation: https://github.com/JCSantamariaP/uwb-cir-evaluation/blob/main/code/build_cir_dataset.py. DW1000 only, source anchors A1–A3, eight ordered valid packets from each fixed-position capture/link, fractional first-path crop to 128 measured samples. Range is reconstructed from standard six-timestamp asymmetric DS-TWR with 40-bit rollover. The converter checks that reconstruction against known-distance calibration captures. The source documents an approximately 0.8 m module-specific offset; the converter retains the raw range and does not apply a fitted correction. Ground truth comes from the coordinate tables (planar if only XY is available). Position-disjoint splits target 50/25/25; group assignment uses window counts only, not errors or model results. A minimum 20 valid windows per anchor/split is required by the unchanged trainer. No synthetic samples or padding in the pipeline.
- ETH raw data: DOI https://doi.org/10.3929/ethz-b-000397625, non-commercial use permitted. Existing measurement preprocessing and seven-method benchmark are unchanged; added download progress and raw payload caps only. The existing official-pickle trust assumption is unchanged.
- Active export format remains `active-ufusepf-residual-v2`; provenance is now `measured-public-valencia` and the web loader recognizes it. Passive export remains `ufusepf-js-f32-v1`. Model architecture, particle filters and ESP firmware unchanged. The public active UI retains its research-weight warning.
- Published file sizes and upstream source parser were inspected, but actual raw archive downloads were blocked by the authoring environment's network. Ground-truth headers, timestamp representation/order, packet coverage and sample counts therefore remain unverified on real files. The converter rejects unknown headers, invalid timestamps, failed calibration or insufficient split coverage rather than inventing labels or silently switching datasets. If actual files differ, inspect `logs/active_data.log` and the actual source schema before adapting the parser. The supplied unit-test archive is constructed in a temporary directory and is never used for model training.
- Tests: 4 new converter tests + 3 original converter regression tests passed; 39 existing Node web tests passed. Python syntax validated. No real-data GPU training or ESP hardware validation was performed. The new active data split is not directly comparable to prior Bregar results.

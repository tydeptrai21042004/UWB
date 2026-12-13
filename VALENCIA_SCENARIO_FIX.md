# Valencia scenario-aware ground truth

This patch supersedes the recovery patch for commit shown in the failing log (`1bd5abe08dc5902b06f4f7c7e4f4391eb3d6abb352442b4b03f8da178f75c51b`). Copy the four code files into the repository root, preserving paths. The converter now keys coordinates by (scenario, numeric ID), uses the capture directory to match lab/corridor records, and keeps same-location captures together within each scenario. Conflicting coordinates in the same scenario still fail. Missing heights are not invented and calibration is not bypassed. Only physical anchors 1–3 are selected as before.

Run just the data preparation first on the cached archive in Colab (no GPU needed):

```python
import subprocess, sys
subprocess.run([sys.executable, '-u', '/content/UWB/python_training/prepare_active_valencia.py', '--cache', '/content/UWB_ACTIVE_DATA', '--output', '/content/UWB_ACTIVE_DATA/active_valencia.jsonl', '--max-windows', '1000'], check=True)
```

Use a fresh clone containing this patch before running the above. On Kaggle use `/kaggle/working` instead of `/content`. After conversion succeeds, run the updated launcher with `TRAIN_ACTIVE = True` and `TRAIN_PASSIVE = False` if retaining the previous successful Passive weights. The default launcher settings remain unchanged. In case of failure, inspect `active_data.log`, `valencia_ground_truth.json` and `valencia_conversion_error.txt` in the results archive or dataset cache. No need to rerun Passive to diagnose Active.

Validation: 8 Valencia and 3 original Bregar unit tests pass, including the duplicate anchor ID and scenario-specific range regression. These use artificial test fixtures, not training data. Real archive download in the authoring environment failed DNS resolution; actual point CSV values, actual scenario labels and end-to-end conversion/training are not verified. Official dataset: https://doi.org/10.5281/zenodo.22690295.

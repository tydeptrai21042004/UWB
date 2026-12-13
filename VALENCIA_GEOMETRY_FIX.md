# Valencia mixed-coordinate fix

Applies on top of the scenario-ID patch (reported commit 3167fffd5c75385aaf2cee907b8049f7b01320d79fd66e4828d9edaaff56ecf3).
Extract the ZIP at the repository root and overwrite the four Python files. No changes to the firmware, passive pipeline, or neural architecture.

## Geometry decision
The observed official anchor header is `id,x,y,orientation,height,scenario`; the point header is `id,x,y,orientation,type`. The point height is not provided. When one or both coordinates are 2-D, use the measured horizontal coordinate difference as the target, matching the web active particle filter's x/y observation model. Do not invent a tag height or call this a physical 3-D range. If both coordinates are 3-D, retain their Euclidean distance. Reject mixed target geometries within one dataset. The measured DS-TWR range remains unchanged, and the calibration checks remain unchanged. Audit, model metadata and training report identify the target geometry. Position-disjoint splitting and 20-window minima remain unchanged.

## Validate before training
In the current Colab runtime, update the existing checkout (or clone if absent), then execute:

```python
import subprocess, sys
from pathlib import Path
repo = Path('/content/UWB')
cache = Path('/content/UWB_VALENCIA_DATA')
if repo.exists():
    subprocess.run(['git','-C',str(repo),'pull','--ff-only'],check=True)
else:
    subprocess.run(['git','clone','--depth','1','https://github.com/tydeptrai21042004/UWB.git',str(repo)],check=True)
subprocess.run([sys.executable,'-u',str(repo/'python_training/prepare_active_valencia.py'),'--cache',str(cache),'--output',str(cache/'active_valencia.jsonl'),'--max-windows','1000'],check=True)
print('REAL DATA CONVERSION PASSED')
```

After conversion succeeds, use the existing dual-mode launcher with TRAIN_ACTIVE=True, TRAIN_PASSIVE=False to train only Active. Keep your existing successful Passive weights. Do not deploy any synthetic smoke weights.

## Verification
13 converter regression tests passed, including the exact CSV header pair and the observed anchor coordinates (artificial point coordinates and packets in tests). A nondeployable one-epoch CPU training and JavaScript parity test passed with maximum absolute error below 1e-4. The actual 38.25 MB archive was not accessible in the test environment (DNS resolution failure); no full real-data conversion or GPU run is claimed. If another error occurs, preserve the complete converter traceback and `valencia_conversion_error.txt` from the cache.

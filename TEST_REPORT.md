# Verification report — UWB TagTrack v3

Actual local verification using Node.js 22.16.0, Python NumPy 2.3.5 / SciPy 1.17.0 / PyTorch 2.10.0 CPU and host g++. The active weights are the previous 1,117-byte synthetic-trained model; the offline fitting algorithm was exercised again by the tests. No physical hardware or real Vercel account was available.

## Automated checks

| Suite | Result |
|---|---|
| Node TypeScript engine, protocol, firmware host and gateway tests | 30/30 passed, no skipped |
| Python original research tests plus new active training tests | 18/18 passed |
| Total | 48/48 passed |
| Static build validation (`npm run build`) | PASS |
| Inline dashboard JS syntax (`node --check`) | PASS |
| Model export size | 1,117 bytes |
| Python/TypeScript calibration, uncertainty scale and confidence parity | 186 predictions, relative/absolute tolerance 1e-12 |
| Four standalone Arduino sketches / unique roles / no local headers | PASS |
| Extracted C++ feedback parser and DS-TWR timestamp arithmetic, including 40-bit rollover | PASS (host compiler only) |

Three local socket-level device emulations exercise all geometry modes, actual UDP commands and binary responses, invalid source and duplicate packet rejection, four OLED feedback acknowledgments, missing-link invalidation and recovery, local JSON state file, token validation and CORS. Separate replay HTTP test checks dashboard and bundled demo serving. The synthetic live flag is mandatory with synthetic weights. Noise stress processed 150/150 finite frames, including periodic injected outliers; that test checks stability, not accuracy.

The 100-frame per-mode tests use idealized ranges with exact inversion of the learned bias to check the implementation mathematics: fixed RMSE 1.38 cm; two-fixed 1.59 cm; relative 1.37 cm. These are not realistic noise or hardware accuracy results.

## Additional noisy synthetic benchmark

Reproduce: `cd web && npm run benchmark`. Full measurements: `web/benchmark_report.json`. 300 frames per case, 1,200 frames total for each method. The comparison uses raw equal-scale robust fitting versus learned calibration + adaptive Student-t PF. Both methods see identical simulated inputs within each case. Synthetic error distribution resembles training generator; independent seed and trajectory; no physical dataset. RMSE computed over accepted frames, so compare coverage alongside error.

| Scenario | Raw RMSE (cm) | Trained PF RMSE (cm) | Raw coverage | Trained PF coverage |
|---|---:|---:|---:|---:|
| Fixed LOS | 13.03 | 8.40 | 300/300 | 300/300 |
| Fixed NLOS | 37.83 | 21.57 | 299/300 | 300/300 |
| Two fixed + mobile anchor NLOS | 32.23 | 16.16 | 273/300 | 281/300 |
| Three mobile anchors, relative NLOS | 35.92 | 21.49 | 299/300 | 299/300 |

The proposed filter is more accurate in these four synthetic cases, but not every frame is accepted and this is not evidence of real-world performance or proof of superiority. The comparison is not an ablation of each individual component; further real-data experiments are needed. Mean runtime per attempted frame (local CPU, excludes RF/network) ranges from about 0.14 to 0.30 ms for the trained PF in this benchmark. Timing depends on hardware and runtime.

## Not verified

- Full ESP32 firmware compilation against installed Arduino-ESP32/DW1000 library; physical flash, RF timing, calibration and OLED I2C behavior.
- Browser-specific cross-origin local-network permissions and actual Vercel account deployment. Static configuration and syntax validated only.
- Absolute room position with all three anchors moving (unobservable from distances alone), and passive radar tracking with moving anchors (not implemented).
- Physical accuracy and robustness. Included active training weights are synthetic. No claim of matching the original passive paper's numerical results.
- Full TypeScript static type-check (no external type declarations installed). Runtime TypeScript tests passed.

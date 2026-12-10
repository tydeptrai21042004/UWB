# UWB v4.1 verification

- Active Python: 13/13 unit/integration tests pass, including fixture download/cache, validation, default format-2 export and Python/TypeScript d/s/q parity.
- Original passive U-FusePF: 10/10 upstream tests pass. One-epoch CPU smoke run with case 1, seed 11, LOS, 128 input bins and 80 particles completed all six original comparison methods. This was a synthetic-data execution test, not a scientific performance claim. Full original experiments were not rerun.
- Node.js 22.16: 34/34 automated tests pass, including format-2 fusion/likelihood and tracking, legacy compatibility, UDP/HTTP and host firmware parser checks. Static build validation passed. Synthetic benchmark executed with format-2 synthetic diagnostic weights; see benchmark_report.json. Results are not hardware evidence.
- Chromium viewport tests at 320×568, 375×667, 390×844, 768×1024 and 1440×900: no horizontal document overflow, buttons >=44 px, demo rendering, mocked gateway connection and particle toggle work without JS errors. Browser network navigation was blocked by the environment, so HTML was loaded with set_content and fetch was mocked. Actual phone/network/Vercel verification remains outstanding.
- No successful genuine eWINE download or real-data training was established in this delivery. No real passive dataset was supplied. No actual RF measurements, Arduino compilation or hardware test performed. Firmware is unchanged.
- Initial format-2 weights are synthetic diagnostic weights generated with seed 42 from previous synthetic calibration parameters; live mode refuses them unless explicitly overridden. Train on real data before relying on live estimates.

## Temporary JSON storage update (v4.2)
- Node.js 22.16: 35/35 tests passed, including automatic replay history recording and bounded JSONL rotation. Static Vercel build validation passed.
- The default history uses two 5 MiB segments; the latest state remains a separate atomic JSON snapshot. No database or new runtime dependency was added. Historical records omit duplicate trajectory and particle arrays. Existing oversized logs from earlier versions can exceed the new retention limit until replaced by rotation; archive or remove them before use if a strict immediate bound is needed.
- Only the storage behavior and dashboard explanatory text changed. Previous Python, firmware and responsive layout code is unchanged; hardware, real-data training and Vercel deployment were not rerun or verified in this update.

## Consolidated patch verification
- Compared the latest uploaded UWB-main(1).zip against the original snapshot: all source file bytes match.
- Fresh rerun: 13 active Python tests, 10 reference Python tests, 35 Node tests (58 total; all passed), static build and synthetic benchmark. The benchmark report was regenerated.
- All 35 included reference files match the supplied simulation archive byte-for-byte; all four ESP32 sketches match the uploaded UWB baseline.
- Updated package version to 4.2.0 and ignored generated Python caches and results. No database or extra live runtime dependency.
- The earlier mobile viewport tests remain applicable to the unchanged responsive implementation; real-data training, real hardware and Vercel deployment remain unverified.

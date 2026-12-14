# U-FusePF — five-mode integrated revision / stationary calibration 30 s

Base: `UWB-main (2)(2).zip`. This is an overlay, not a complete repository. Copy all files into the repository root, overwriting matching paths. Previous Link Recovery & Diagnostics changes are included; no need to apply earlier patches first. No training or weights changes.

## Install
1. Back up the working repository and the four currently working sketches. Apply this overlay.
2. Compile and flash `esp/anchor0/anchor0.ino`, `esp/anchor1/anchor1.ino`, `esp/anchor2/anchor2.ino`, and `esp/tag/tag.ino` to their matching physical devices. Do not mix versions. Keep existing Wi-Fi configuration and wiring. Firmware health reports `five-mode-v4`.
3. Deploy the `web` directory to Vercel as before, or run `cd web && npm start` locally on port 8000. Use Chrome with LAN access enabled and open `/demo.html`. If deploying to another origin, update the firmware's permitted origins before flashing.
4. Open `/diagnostics.html`, check four IDs, run the original Active reference and Fixed-Tag tests. The Fixed-Tag diagnostic uses the Active roles. It reports all three links including missing ones. Export JSON if a test fails. Check Passive unicast for one pair before all twelve directions.

## Five modes and startup stationary calibration
| Mode | Geometry | Background / noise calibration |
|---|---|---|
| Active | 2D, three anchors | Once all three ranges are fresh, keep Tag and environment stationary for 30 s; per-anchor median/MAD/SD. Existing range filtering remains. |
| Passive CIR | Relative 3D setup; old estimator requires compatible 2D layout | Confirm geometry; keep room empty and fixed, connect. Once enough real links are ready, auto-start baseline collection, minimum 30 s; longer if samples missing. Manual calibration remains available. |
| Passive Lite | Relative 3D or link-only | Keep room empty through geometry/setup and at least 30 s real scalar collection, including separate directions. |
| Device-Free TWR | Relative 3D or link-only | Same 30 s minimum, collecting custom pair ranges and power in the actual sensing profile. |
| Fixed-Tag Motion | Four-node 2D | All four devices fixed at the same height, room empty. Original Active role topology; minimum 30 s scalar baseline, longer if no usable link (bounded to 90 s). |

The 30-second clock starts at noise/background capture **after** connection/geometry and radio preparation; total startup may be longer. Do not move until the UI explicitly finishes calibration. Do not reuse a stored geometry if the boards moved. A baseline is not a target-distance measurement. The Passive CIR minimum sample counts, maximum capture deadline and separate occupied reference remain. Tracking from partial Passive CIR calibration can be accepted only after 30 seconds and sufficient links. No fabricated CIR or power data.

## Fixed-Tag Motion 2D
- `/fixed-motion.html` is a fifth dashboard, not a fifth over-the-air protocol. The board still reports `active` in `/health`.
- Setup uses original Active `/ranges`, rotating roles only during geometry measurement. Tracking keeps one fixed Tag and three fixed Anchors. The normal Active packet protocol, response delays and default ranging path are retained. Common driver recovery improvements from the prior patch are included; hardware regression must be checked.
- POST `/fixed-profile?run=1` (trusted origin + `X-UWB-Request: 1`) enables scalar capture on the selected Tag for 10 seconds, renewed by the dashboard. POST `run=0` returns to normal Active. Lease expires if the browser disappears. During sensing, no accumulator CIR read in the Active range-report hook. GET `/fixed-motion` gives fresh per-anchor range, Tag-side RX power, first path power and quality; unavailable metrics are null. `/ranges` contract is unchanged. Initial geometry via `/ranges` can still use the original Active CIR hook.
- Median/MAD normalization, range-only fallback, masked feature fusion, geometric likelihood and a 2D particle filter; optional nine-zone room fingerprint recording with masked nearest-neighbor likelihood. Only fresh observations are used. One link: signal indication only. Two links: coarse region, not reliable unique coordinate. Three links may still be ambiguous. No trajectory point when the region is ambiguous. The UI labels estimates as approximate, not measured positions. The three links cannot guarantee tracking across the whole room.
- Room fingerprints are stored locally by setup (IPs, tag and measured points). Clear/relearn if device arrangement, target or surroundings change. No CNN training required.

## Recovery and diagnostics
The prior patch fixes passive packet framing, RX snapshots for custom TWR, CIR-by-source/sequence, diagnostic counters, independent link status and link-only mode. Geometry now uses Active rather than custom sensing TWR. Direct Passive keeps the per-link cooldown, and a transient HTTP miss for one endpoint does not reset all direct acquisition. Wrong ID/mode or confirmed radio/scheduler reset still require safe recovery. Passive Lite and Device-Free use separately calibrated reverse directions and may skip a failing pair. Fixed-Tag uses remaining fresh links without restarting all four devices. Raw link state visible in Normal Mode; detailed stats and estimator settings in Developer Mode. Basic diagnostics have no geometry or calibration prerequisite.

## Intentional limits / next hardware-dependent changes
Unicast remains the default; broadcast scheduling, a separate FreeRTOS radio task, full firmware CIR ring-buffer batching, and live reverse-direction switching for the original CIR/CNN path are not introduced in this release. Those require RF validation and should not risk the working Active protocol. The original passive CNN stays unchanged. Do not treat 3D relative coordinates as absolute floor/height, and do not expect three fixed links to measure an arbitrary moving object's precise position. The implemented 2D fitter minimizes distance residuals and rejects large inconsistency; it is not a guarantee of accurate geometry under NLOS. A longer calibration cannot repair a missing RF link.

## Verification performed
- `cd web && npm test`: 121/121 PASS, including 6 new tests for 30-second timing, fresh/deduplicated samples, original Active geometry, fixed 2D fitting, fallback/likelihood/PF and fixed-profile diagnostics. Four original timing tests updated for the 30-second requirement.
- `python esp/tests/test_passive_radio_host.py`: PASS.
- `python esp/tests/test_motion_sensing_host.py`: PASS.
- Node syntax checks. No Arduino CLI/ESP32 compiler or actual DW1000 devices were available; no full firmware build, RF test, physical trajectory accuracy or interactive browser hardware verification claimed. Keep a backup and verify Active first.

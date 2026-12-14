# Four-mode UWB update (cumulative patch)

Apply this ZIP to the root of UWB-main(20261214-131341).zip or the repository with UWB_Device_Free_Motion_Sensing_Patch already applied. Overwrite matching files. This update supersedes the previous Device-Free Motion update. No datasets or CNN weights are replaced.

## Four modes

| UI | Path | Firmware mode | Sensing measurement | Geometry |
|---|---|---|---|---|
| Active (original) | /active.html | active | Original mobile Tag TWR and optional CIR/CNN | Auto 2D from three inter-anchor distances, manual editor retained |
| Passive CIR (original) | / | passive | Original CIR acquisition, CNN/classical estimators | Auto relative 3D display; only near-coplanar layouts can be imported into original 2D estimator |
| Passive Lightweight | /light.html | light | Directed one-way UWB packets, RX power / FP power / quality, no accumulator reads | Auto relative 3D using initial TWR |
| Device-Free TWR | /motion.html | sensing | TWR + RX/FP/quality, range-only fallback; no accumulator reads | Auto relative 3D using TWR |

The third mode continues to use the original half-duplex Passive TX/RX radio path, but obtains scalar power/quality diagnostics from good packets instead of 128 CIR samples. It does not use TWR for live sensing. The fourth mode uses the existing ranging library with per-pair role leases. Both modes are device-free, and neither requires a tag on the target.

## Installation

1. Overwrite files at the root of the repository. Keep all other files.
2. Flash all four ESP32 sketches (`esp/anchor0`, `esp/anchor1`, `esp/anchor2`, `esp/tag`) once, preserving physical IDs 0,1,2,4. Keep the existing board and wiring settings.
3. Push to GitHub and redeploy the existing Vercel web project. Local testing: `cd web && npm start`; use the original allowed web origin or localhost:8000.
4. Use `/modes.html` to select a mode. Enter the four private LAN IPs on the appropriate page. Stop other tracking tabs before changing mode.

## Shared geometry

- Active: use **Tự đo hình học 2D bằng UWB** in the geometry editor or `/geometry.html?target=active`. Choose the physical mobile Tag ID. The three other nodes remain fixed. The wizard switches to sensing temporarily and measures only the three anchor-to-anchor edges in both directions. It reconstructs a relative triangle. Click Apply to switch back to Active and import the layout, then verify geometry and bounds in the original editor. The mobile tag does not enter the geometry fit. Active still uses its original 10-second noise calibration at tracking startup.
- Passive CIR: `/geometry.html?target=passive` measures all six edges and displays the 3D layout. The original CIR localizer is 2D and is intentionally not rewritten. Import is refused if the fourth node differs by more than 0.10 m from the plane of the first three in the recovered coordinates; arrange nodes in a common plane or use the new 3D region modes. A near-planar import still requires user confirmation. The 0.10 m threshold is an engineering default, not a measured tolerance.
- Passive Lightweight and Device-Free TWR: Start automatically measures all six edges (both directions if available), with two attempts per uncalibrated direction and robust distance aggregation. Lightweight switches to `light` after geometry and collects a separate empty-room power baseline in each direction. TWR continues in `sensing` with its own range/power baseline. Stay out of the observation region during the entire calibration. If six valid distances are not available, link-only motion indication remains available. No fabricated coordinates.
- All coordinates are relative to the node-derived frame; the Z axis is not necessarily vertical. Room orientation, true height, and ground truth cannot be determined from inter-node distances alone. Default 2D bounds are a 0.5 m margin around the anchors, not measured room walls. Edit them if necessary. Active 2D assumes tag and anchors share the positioning plane. Redo geometry when moving any anchor. A stopped or unsuccessful wizard may leave boards in sensing mode; use mode setup to return to the desired mode.

## Missing-link fallback

Each new mode collects direction-specific empty-room baselines, uses only valid observed features, attempts the reverse direction where a baseline exists, isolates missing pairs, and retries failed pairs periodically. Missing or stale observations do not generate fabricated target measurements. The 3D visualization is a coarse link-evidence field, not a verified 3D target position. Range deviations are not distances to the target. Lightweight still needs a received UWB frame, so it cannot repair a physical no-RX fault by itself.

## Checks

- `cd web && npm test`: 105 tests passed (includes 6 additional four-mode tests).
- `python esp/tests/test_passive_radio_host.py`: pass, including separate power-only capture branch.
- `python esp/tests/test_motion_sensing_host.py`: pass.
- `node --check web/public/motion.js` and `node --check web/public/geometry-auto.js`: pass.

Tests use JavaScript and mocked C++ radio/endpoint behavior. No ESP32 Arduino cross-compilation or physical four-node RF testing was performed. Do not claim measured rates, accuracy, or verified 3D target tracking based on these tests.

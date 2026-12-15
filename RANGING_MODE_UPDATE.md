# Mode 1 / Mode 5 ranging-first revision

Apply this cumulative patch over UWB-main (1)(9).zip. All 308 base files were byte-compared with UWB-main(20261215-063128) and are identical. No merge conflicts or deletions; 50 files are included. It includes the previous compact UI and low-load reference patch. Reflash all four boards and redeploy web together. ESP32 default is Mode 5, Tag 4, on first boot with NVS config6; a deliberate mode change remains persisted on later reboots. No Wi-Fi or pin changes.

## Live Mode 1
- Original DW1000Ranging TWR protocol; no active CIR capture, no CIR buffers, no extra RX-metric read in the report callback.
- /ranges keeps `cir:null` solely for backward-compatible payloads. Three fresh accepted ranges are required for a location; browser executes range filter + PF or robust grid. No live CNN API calls.
- Developer recording now exports `active_ranging_measurements.jsonl` (schema `active-ranging-v1`) with measured range, real ground truth and split metadata, not CIR. This is **not** input for the legacy active CNN trainer. Offline active research code and existing weights remain intact. Passive research/training remains unchanged.

## Live Mode 5
- Same TWR ranging protocol; no CIR. Range is supplemented by RX power, first-path power and quality from three SPI reads at the Tag. Existing estimator handles range-only samples if scalar diagnostics are absent. These extra metrics are useful because fixed-to-fixed geometric distance is not the distance to a moving person.
- Existing 2D coarse motion region estimator and learned fingerprints preserved. Countdown starts after all three links report fresh range, not immediately after switching. It requires 30 seconds and enough valid calibration samples; all three links must remain fresh at acceptance. Time limit 90 seconds includes waiting for signal. No exact device-free position accuracy is claimed.
- No automatic reboot-to-Mode-5 after an intentional change: this would break web-controlled mode switching. First boot with an unused config6 key defaults to Mode 5. If config6 was already written, selected mode remains saved; select Mode 5 on the web before the demo.

## UI
Start/stop outside settings, map-first layout, responsive navigation, collapsed geometry setup, compact status, countdown instead of duplicate messages, retained developer logs and diagnostics. Shared stylesheet applies to all mode pages; the main layout redesign targets Modes 1 and 5. Existing source files may contain embedded LAN credentials: keep the project private.

## Verification in this environment
- Web Node 22: 204/204 passed (includes 5 new ranging/UI-structure tests).
- Python paper-runner integration: 4/4 passed; passive server: 6/6 passed on the newly supplied base with the patch applied. Full training was not rerun.
- ESP C++ host: 10/10 passed (mock hardware, checks actual callback code for no CIR in either mode).
- Real browser smoke attempt: blocked by Chromium localhost policy (ERR_BLOCKED_BY_ADMINISTRATOR). No visual regression certification.
- Arduino CLI unavailable; board cross-compilation, real UWB signal tests, actual GPU training and CPU/power measurement not performed.
- Test commands: `(cd web && npm test)`; `python -m pytest -q esp/tests`; full existing `bash tests/run_checks.sh` for training/export/server checks. See esp/README.md for board build instructions.

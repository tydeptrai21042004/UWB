# Mode 1 / Mode 5 — reference ranging and ESP32 workload update

Apply this cumulative overlay to `UWB-main(20261215-063128).zip` (commit shown in archive: 1d68f346b3feccc785f281de9e172ba9352a3168b51d5abeba3635f1f6af76aa). It includes the previous compact Normal UI and integration-test overlay. No file deletion. Flash all four sketch folders once, then redeploy the web folder. Keep the repository and overlay private because firmware has existing embedded Wi-Fi credentials.

## Reference source
`anchor_tag(4).zip`: `anchor_test.ino`, `tag_test.ino`. Both use DW1000Ranging, reset/IRQ/SS 25/34/27, OLED SDA/SCL 21/22, and MODE_LONGDATA_FAST_ACCURACY; callbacks for range, peer discovery and peer inactivity. We retain existing deterministic per-node addresses, antenna delay, radio timing and task-context polling, rather than replacing firmware with the reference binaries. Mode 1 retains CIR; Mode 5 keeps scalar TWR features, and is not a claim of exact device-free localization.

## Changes
- New NVS key `config6`: first boot after upgrade defaults to fixed (Mode 5), Tag 4, including units with an old `config5` preference. Subsequent mode choices persist; resetting NVS restores defaults. Invalid stored flags fall back to fixed.
- Discovery/inactive callbacks: invalid/stale pending capture is discarded, lost peer telemetry is suppressed, other peers remain unaffected, recovered sequence increments rather than resetting.
- Mode 5 scalar RX/FP/quality read: 3 register transactions rather than 8; formula preserved for valid measurements, invalid/zero denominator maps to null in JSON. Existing CIR mode and physical PHY unchanged.
- OLED: 1 Hz refresh instead of 2 Hz, dirty-page I2C writes only; incomplete page writes retry. Peer and fresh range shown. Existing OLED framebuffer has a new 1024-byte shadow buffer. Serial status every 5 s instead of 2 s, with peer found/lost counters. Fixed-mode range JSON reserves 512 rather than 6500 bytes. Browser no longer renews the temporary scalar lease every 3 s while synchronized in native fixed mode.
- No training weights or algorithms changed. Calibration, geometry, motion scoring, CNN/PF and UI remain off-device.

## Verification on this overlay
- Web Node tests: 199 passed.
- Python training collected suite: 47 passed (no measured dataset training).
- ESP host tests: 10 passed (4 peer callback tests, 4 scalar register/formula tests, 1 OLED dirty/retry test, 1 configuration test).
- Python passive server: 6 passed (4 subtests passed).
- Total confirmed collected cases: 262. Full unified runner stopped before reporting its final Python summary, so the standalone wrapper group is not counted as fully verified in this revision. Previous overlay report is historical, not a new run. No ESP32 board SDK/Arduino CLI or physical boards available; no cross-compile, RF validation, GPU measured-data training or actual CPU/power benchmark claimed.

Run `bash tests/run_checks.sh` or `COMPILE_ESP=1 ESP_FQBN=esp32:esp32:esp32 bash tests/run_checks.sh` with the correct board package and board identifier. For physical acceptance, check four IDs, boot Mode 5, three fresh links, 30-second stationary calibration, peer unplug/replug, switch to Mode 1, confirm CIR and moving Tag tracking, return to Mode 5. Measure actual sample rate, lost reports, latency and current consumption before and after. Do not mix firmware versions during validation.

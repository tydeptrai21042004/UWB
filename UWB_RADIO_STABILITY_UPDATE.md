# U-FusePF — evidence-first radio stability update

Apply this patch on top of UWB-main(20261213-174257).zip. Overwrite the included files, commit, push, redeploy Vercel (root `web`), close old tracking tabs and hard reload. No ESP32, DW1000 library, model weights or Python changes.

## Recommended workflow
1. Stop tracking, open `/radio.html`, verify all four IP/ID/mode. Do not use multiple controlling browser tabs. Radio diagnostics do not switch mode.
2. Run guided diagnostics (3 attempts per direction, 300 ms settle). This covers 12 directions without geometry or calibration. Inspect CIR, ACK and counter deltas separately. Export JSON.
3. If TX timeout persists, stop and disconnect power from both ESP32 and DW1000, power up, repeat same test and export JSON. Check serial at 115200 baud, including DEV_ID=0xDECA0130, [TX], [RX], [CIR], [SYSTEM]. This chip ID is not proof of RF health.
4. Optional: enable scheduler comparison only after all four transmit successfully, no TX timeout, and at least one valid outgoing CIR per node in baseline. Guided test runs quiet scheduler then repeats direct. Manual scheduler tests remain available by explicit choice. Quiet test does not measure CIR success rate.
5. Passive defaults to sequential forward links. A failed link gets a five-second cooldown after three misses; it is retried. Exact-sequence batch recovery supplements /cir. If manually using scheduler (or automatic mode), a measured increase of >=10 TX timeouts without TX completion latches a stop and prevents further lease renewal; reconnect with sequential after diagnosis. This is a software guard, not radio repair. Calibration requires genuine samples, and tracking needs fresh observations and appropriate geometry. Direct mode preserves forward CIR domain; reverse samples are diagnostic only.
6. Active defaults to filtered raw ranging + PF for diagnosis; CNN auto and CNN-only remain available. The table displays raw/filtered values, rejected outliers and CIR readiness. No Tag–Anchor distances need manual entry. Confirm real geometry for meaningful coordinates.
7. Passive options include CNN, variance+PF, variance+grid, residual+PF, residual+grid. Residual modes use a new CIR and measured background, not an invented variance window. Residual-grid is experimental. Grid rejects ill-conditioned geometry and normalized RMS fit >4 (initial engineering threshold, not validated accuracy). No method can provide trustworthy localization on one link or zero signals. Original PF/CNN and training are unchanged.

## Tests
`cd web && npm test` (Node 22): 72/72 passed, including 9 added tests. JavaScript syntax checked; local static routes smoke checked with alternate port because port 8000 was already in use. For real LAN browser operation use default port 8000 (firmware allows localhost:8000), not the alternate smoke-test port.

## Limitations
No physical ESP32 access. These are software and mocked transport tests, not measured RF improvements. The supplied logs show Node 0 and Node 2 TX failures, so a web patch may not recover them; do not purchase new hardware until cold-start/serial evidence distinguishes firmware state, power, SPI/IRQ and physical failures. The guided scheduler precondition is a conservative diagnostic guard, not a full hardware pass. Range-filter and grid thresholds require validation on actual hardware.

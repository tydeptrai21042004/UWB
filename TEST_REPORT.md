# Verification report — UWB TagTrack v4

## Executed tests

| Test | Result |
|---|---|
| `python -m unittest -v test_training` | 12/12 pass |
| `npm test` in web | 30/30 pass (0 skipped) |
| `npm run build` in web | PASS |
| Python JSON export → TypeScript Model loading and prediction | PASS (temporary fixture) |
| Default genuine dataset download attempt | BLOCKED — DNS resolution unavailable; 3 retries, exit 1, no model export |

Training tests cover parsing the documented data layout, incomplete and invalid files, mocked HTTP download, cache reuse without network, retry/failure cleanup, recording split contract, affine fitting, validation-based identity selection, shared six-link weights, static 3-anchor evaluation, per-link calibration and session leakage, and preserving existing weights on failure. The full offline CLI is exercised using temporary test recordings matching the documented raw row counts; these are not actual public dataset measurements and are deleted after testing. The runtime test loads that temporary JSON export in Node and compares the predicted range with Python. No measured-data weight or performance claim is made.

Existing web tests include UDP and OLED protocol emulation, all three geometry modes, invalid/missing packets, disconnection recovery, range inference, host C++ parser/math checks and viewer authentication. The existing synthetic weight fixture isolates these tests from future changes to deployed calibration weights. Static Vercel output is checked locally.

## Limitations and unverified items

- Real dataset download and training were not completed because outbound DNS resolution of raw.githubusercontent.com failed in this environment. The publisher documentation and CSV paths were checked, but actual contents and measured-data metrics remain unverified. Running the trainer on an internet-connected machine is required.
- No physical ESP32/DW1000 compilation, flashing, radio testing, or physical OLED test was performed in this revision. All four firmware sketches were preserved byte-for-byte from v3.
- No real Vercel deployment was performed. Vercel hosts static UI only; a local Node gateway maintains UDP and mutable JSON state. Remote viewers require a reachable gateway.
- The included `web/weights/active.json` and bundled demonstration are synthetic from the previous version. Real training replaces the former automatically. Public eWINE data are not simultaneous dynamic three-anchor trajectories and cannot validate mobile-anchor temporal tracking or local board-specific bias.

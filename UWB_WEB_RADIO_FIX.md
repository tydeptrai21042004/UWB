# U-FusePF — web-only connection and CIR recovery

Base: `UWB-main(20261213-162435).zip` (commit d52d44d48902b6113434a205f9be81dfd8b2747e3f34bc3983fcfc063d29cdea).

## Apply

Extract this patch at the repository root and overwrite the listed files. Commit/push to GitHub and redeploy the existing Vercel project (root `web`). No ESP32 firmware, DW1000 library, Python training file, model weight, or inference implementation is replaced. No reflash or retraining is required to try this patch. Keep only one controlling tab open. Reload the deployed site after deployment. Local test: `cd web && npm start` and open `http://localhost:8000` on the same LAN.

## Active

- Uses saved device IPs, or the four observed IPs from the supplied log as a first-run default (Node 0 `.45`, Node 1 `.46`, Node 2 `.44`, Node 4 `.43`). Change them in the mode page if DHCP changes them.
- Reads actual `/health` IDs, reorders the IP list by physical ID and detects an already consistent Active Tag. No role rewrite is necessary in that case. To intentionally choose a different Tag, use the mode page.
- If boards do not agree, Start asks permission to switch the four boards through their existing `/mode` endpoint. It demotes old Tags first, configures anchors, and verifies the selected Tag. This may reboot the boards automatically; it does not flash them. Partial failures do not start ranging.
- Normal demo needs no manual Tag-to-Anchor distances or coordinate input. It uses a visibly labelled illustrative 3 m x 3 m corner layout. This is a geometry assumption, not measured anchor localization. Accurate absolute positions require measured anchor locations and bounds (advanced geometry panel); research recording is blocked until geometry is confirmed. Three fresh real ranges are still required. Raw range fallback and CNN handling are unchanged.

## Passive

- Wi-Fi connection can be checked without the geometry checkbox. Confirm measured geometry before background calibration.
- Initial scheduler remains preferred. If it has no accepted forward CIR after 7 seconds, or two consecutive scheduler request/validation errors occur, the browser attempts to stop Node 0's scan and switch to serialized `/pulse` + `/cir` acquisition. Manual pulses are not sent if scan stop fails (unless endpoint is absent, or an offline coordinator's known lease has expired). Reconnect to retry the scheduler.
- Direct acquisition requests a unique sequence and accepts only the matching, nonzero 128-sample CIR; six forward paths are cycled. Calibration is restarted when changing acquisition transport, preventing mixed backgrounds. Five valid profiles per link and eight live profiles are still required; no synthetic CIR, stale reuse or fake position is inserted. Local labelled passive research capture remains scheduler-only.
- Diagnostics distinguish successful HTTP connectivity, scheduled radio acquisition, direct pulse errors and missing CIR. Direct acquisition can be slower than autonomous acquisition. OLED feedback is throttled in direct mode. If all paths still fail, check DW1000 power/SPI, antenna placement, device mode and actual radio reception. Browser changes cannot repair missing physical frames or an incompatible deployed firmware.

## Tests

`cd web && npm test` — 45 tests, including six new mocked-browser regressions. Hardware not available in this environment; no claim of successful real-world CIR capture or positioning accuracy. See the on-site diagnostics for actual link status.

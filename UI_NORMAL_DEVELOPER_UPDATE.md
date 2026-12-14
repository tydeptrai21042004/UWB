# U-FusePF — Normal / Developer interface

This cumulative patch targets `UWB-main(20261214-133148).zip`. That uploaded archive did not contain the earlier Four-Mode / Auto Geometry patch; this ZIP includes it. Extract into the repository root, replacing matching paths. The UI-only ZIP is for repositories where the Four-Mode patch has already been applied. Use ONE of the ZIPs, not both.

## Everyday operation
- Start at `/demo.html` (overview) or the existing `/` Passive CIR dashboard.
- Four UWB modes remain available: Active (tag, 2D); Passive CIR (original 2D tracking, relative 3D geometry where available); Passive Lite (one-way power, relative 3D); Device-Free TWR (inter-node ranging, relative 3D).
- Normal Mode is the default. Select the devices and physical mode, measure geometry, confirm the layout when required, calibrate, and start. Warnings about missing signal, uncalibrated geometry and estimated positions remain visible.
- The Normal/Developer switch on the top bar applies to every page and persists in localStorage in this browser. Technical options, radio test and replay are available only in the Developer presentation. Direct visits to radio/replay show an enable-Developer screen when Normal is selected. Developer Mode is a UI preference, NOT authentication or security; do not expose ESP32 endpoints to the internet.
- Normal uses the existing default acquisition settings: Passive CIR quick/direct/stable pacing/residual-grid/link-adaptive; Active raw filtered range + PF, stable and adaptive. Changing only the interface does not change a running estimator. The next Normal connection/start restores these defaults. Research recordings require stopping before leaving Developer; leaving a radio/replay page's Developer view stops its current test/replay.
- Auto Geometry remains available in Normal. The device configuration page saves validated IPs and Tag choice when navigating to automatic geometry or the two newer modes. The legacy CIR position estimator is still 2D and cannot import non-planar 3D coordinates as 2D geometry. 3D regions are indicators, not verified coordinates of a target.

## Developer tools
Algorithm selectors, PF/adaptive options, acquisition profiles, radio timing, model provenance, calibration diagnostics, per-link raw data, uncertainty, radio tests, replay, training capture and export are preserved. Raw status text is preserved in the DOM, and normal-facing status summaries simplify technical messages without removing warnings. Existing element IDs are unchanged.

## Deployment
- If previous Four-Mode firmware already installed: no ESP32 reflash is required for this UI revision. Apply UI-only patch or cumulative patch and redeploy web.
- If only the supplied original firmware is installed: apply cumulative patch and flash four corresponding ESP32 sketches once to gain the previously introduced modes. See FOUR_MODE_UPDATE.md.
- `cd web && npm test` (Node 22). `npm start` serves the local UI at localhost:8000. Deploy Vercel using web as root directory as before.

## Verification
109/109 Node tests passed (105 pre-existing Four-Mode tests and 4 new UI tests). Both C++ host/mock radio tests passed. All nine HTML pages retain their original control IDs with no duplicate IDs. Syntax check and local HTTP serving checked. Chromium navigation was blocked by container browser policy; visual screenshots, real-device end-to-end interaction and RF behavior remain unverified. No new changes to the earlier Four-Mode firmware or signal-processing algorithms were made in this UI revision.

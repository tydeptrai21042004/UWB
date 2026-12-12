# U-FusePF responsive dashboard update

Apply to the uploaded UWB-main (1)(1).zip repository. Overwrite the three files under web/public/. No deletions, npm packages, environment variables, Python training changes, weight format changes, API changes or firmware changes are required. The Vercel project root remains web; output directory public. Commit and push to trigger the normal Vercel deployment.

Local preview: cd web && npm start; open http://localhost:8000. Actual tracking still requires four configured ESP32 addresses, device token, compatible browser local-network permission, room calibration and exported web/weights/js/model.json plus manifest.json. Vercel requires Internet; offline mode uses the existing local Node.js server. No simulated live data is included in the UI.

## Changes
- Responsive 4/2-column metrics and desktop/tablet/mobile panel layouts; no external fonts or frontend libraries.
- High-DPI proportional room map with labelled axes, nodes, trajectory, particle spread and last-known position; gaps do not create fictitious trail segments.
- Network setup, password reveal, connect/disconnect, model readiness and all six link diagnostics, per-link calibration counters, session export and clear trail.
- Missing or stale estimates explicitly marked; no fake live position. Device reachability is distinct from proof of power failure.
- Existing pulse/CIR/feedback protocol, 30-sample calibration, eight-sample recovery, PF transfer and same-origin /api/track endpoint retained.
- Browser stores background calibration; session history is memory-only (up to 1000 entries including gap markers). Export omits particle state and token.

## Verification
- node --check public/app.js: passed.
- npm test: 2/2 existing backend tests passed.
- Local HTTP static files and real model-status API: 200; no weights present, correctly not ready.
- Chromium rendering of actual HTML/CSS/JS with injected test transport (browser policy blocked direct navigation): no horizontal overflow at 320, 390, 768, 1024, 1440 px; no JS page errors. Mocked normal tracking, single node outage, recovery, two-node outage, token reveal, JSON export, disconnect passed. Calibration was pre-seeded for interaction tests; full hardware calibration not tested.
- Screenshots are test fixtures, not measured performance. Real mobile device/browser permissions, Vercel production deployment, trained inference and physical ESP32s not verified.

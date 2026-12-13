# U-FusePF — simplified live demo + automatic fallback

Base archive: UWB-main(20261213-024354).zip. Extract this patch into the existing repository root, replacing matching paths. Deploy the existing Vercel project (root directory `web`). No ESP32 firmware changes, weight changes, database or Python retraining required for the fallback. Existing active CNN still needs genuine exported active weights to run CNN inference.

## Demo workflow
1. Open `/modes.html`; set the four IPs, select the physical Tag for Active or choose Passive. Verify device roles. Stop live sessions before changing modes.
2. Open the appropriate live dashboard. Confirm measured anchor coordinates and room bounds. The suggested geometry is 3 × 3 m, not a measured calibration.
3. Passive: connect then capture the empty-room background; wait for fresh CIR windows. Active: connect and start; no background calibration required.
4. Use the map and position display. Expand diagnostics or research details only when needed. Stop button remains accessible. Demo page now navigates directly, not through nested iframes.

## Algorithms
- Active automatic mode: use CNN for each valid window; substitute raw range (Student-t likelihood, initial scale 0.45 m) on unavailable weights, missing window, exception or rejected output. Existing PF state is reused. Explicit CNN-only and raw-only modes remain available.
- Passive automatic mode: use CNN per link; fallback to the repository's adapted variance threshold (dynamic variance > 1.3 × max(background variance, 1e-10) for 5 consecutive bins). Convert the first sustained excess delay to bistatic ToF; reject geometrically implausible delays. Fallback scale is at least 2 ns. No threshold crossing = no classical observation. Passive requires genuine calibration, eight fresh samples and >=3 valid links. Replay remains CNN-only; fallback results must not be represented as original CNN benchmark results.
- Server failures: browser uses shared classical estimators and identical PF modules. Requests have bounded deadlines to reserve time before observation expiry. Browser fallback requires the web application and JS modules to have been loaded; not a promise of full offline PWA operation. Freshness and role checks remain. Missing hardware observations cannot be replaced by CNN or classical inference. No fabricated or prediction-only positions.
- Response `estimator`: `cnn`, `hybrid`, `fallback`, or `none`. Link `source`: `cnn` or `classical`. `execution` identifies server/browser. Automatic recovery retries CNN on new observations (no multi-frame recovery hysteresis in this patch). No explicit prediction-only state. Default rejection thresholds (active scale >1.5 m, range beyond room geometry +1 m; passive scale >8 ns, excess delay beyond room geometry +2 ns) are engineering starting points, not validated confidence limits.

## Verification
Run `cd web && npm test` (Node 22). Existing 29 tests plus 10 added fallback tests passed in the local environment. Browser transport fallback functions were exercised directly in unit tests; actual Vercel deployment, full browser UI interaction and physical hardware were not tested. Passive fallback is motion-sensitive and can miss stationary people; neither estimator is a validated presence detector. Measure real accuracy, availability and recovery time before making thesis claims.

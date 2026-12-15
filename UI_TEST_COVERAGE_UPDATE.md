# Compact Normal UI and expanded integration tests

Base archive: UWB-main(20261215-063128).zip, commit 1d68f346b3feccc785f281de9e172ba9352a3168b51d5abeba3635f1f6af76aa.
Overlay the paths in this ZIP on your existing repository. No files need to be deleted. No ESP32 runtime C++ changes, no model changes, and no change to the default Mode 5 or normal-mode estimators. Redeploy the web app; no firmware reflash required for this UI/test-only overlay. Keep existing weights and credentials private.

## UI
- Mode 1 hides duplicate calibration details and link counts from Normal Mode, retaining the shared countdown, map, position, setup, stop and geometry confirmation.
- Mode 2 hides technical map footer, legend, per-link chips, room dimensions and diagnostic shortcut; retains calibration readiness, partial calibration action and safety warning. Initial no-estimate message is Vietnamese.
- Modes 3/4 collapse IP controls into accessible settings, hide per-link chips and diagnostic links, shorten state text without asserting confirmed position. Mode 3's skip-geometry choice remains accessible.
- Mode 5 keeps its collapsed settings, 2D map and simple motion status. Shared ready countdown becomes compact. Overview cards are smaller, and Mode 5 avoids CIR/TWR jargon. Developer mode retains technical elements and original status strings, except some simplified static headings and descriptions shared across both modes.
- Source and simulated transport tests do not constitute visual browser verification. Real Chrome desktop/mobile, LAN permission and Vercel deployment must be checked separately. This patch does not alter acquisition/calibration timing or model/firmware protocols.

## Test evidence in this environment
- Baseline npm test: 126/126. Existing Python training tests: 43/43.
- Previously omitted TypeScript suite: 43/45; two stale assertions corrected (passive serviceRadio vs active pollInterrupt, current HTML title). Now npm test includes all `.test.mjs` and `.test.ts`: 199/199.
- Python training, new ESP host test and standalone checks: 52/52. Four of these explicitly run standalone C++ sensing/passive mock suites and both Python-to-JavaScript export scripts. No GPU training or actual Arduino SDK build.
- Separate Python passive server suite: 6/6, including four passing subtests.
- New web integration coverage: 25 mode pairs × 4 target tag selections (100 mock configurations), three negative/validation tests. New ESP host suite tests 5 NVS modes × 4 tag IDs, slot mapping, fallback, HTTP rejection, write failure and reboot scheduling. New paper runner tests both datasets before training, second-dataset failure, incomplete result rejection and prepare-only behavior. Mock fixtures are not measured data.

## Run
Requires Node.js 22, Python packages from python_training/requirements.txt and python_training/reference/requirements.txt plus pytest, and g++. From repository root:

```
bash tests/run_checks.sh
```

For an actual compile, install Arduino CLI, the appropriate ESP32 board core, choose the correct FQBN for the physical board, then run:

```
COMPILE_ESP=1 ESP_FQBN=esp32:esp32:esp32 bash tests/run_checks.sh
```

The FQBN above is an example for generic ESP32. No Arduino CLI available in the current container; this stage was not executed. Do not treat a skipped compile as firmware certification.

## Hardware acceptance (execute with 4 real boards)
1. First boot / power cycle: verify /health unique IDs 0,1,2,4; default Mode 5 with tag 4 on fresh config5. Persisted selection should survive reboot.
2. For Modes 1 and 5, rotate each of four tag choices and confirm three real fresh slots map to the right physical anchors. No second active Tag after convergence.
3. All five modes: stop prior session, switch, verify /health and protocol responses. Power-cycle one board during switch; UI must not report success before all health confirmations.
4. Stationary calibration: keep environment still, monitor deadline, verify no successful tracking before actual readiness. Disconnect a node during acquisition; no stale/duplicate samples should advance readiness. Mode 2 can require substantially longer than 30 seconds for adequate samples.
5. Motion tracking: Mode 1 walk measured waypoints carrying Tag; Modes 2–5 leave hardware fixed and move through known zones. Record real ground truth independently. Mode 5 is a coarse scalar motion estimator, not exact CIR localization.
6. RF degradation: block one link, power off each node in turn, restore; check truthful degraded/no estimate state and fresh data recovery. Capture serial logs and browser Developer JSON. Do not expect all modes to localize with incomplete geometry.
7. Stop, restart, second browser tab, reload, Wi-Fi loss, permissions denied; verify no obsolete trajectory is labeled current. Repeat for desktop and mobile widths.
8. Live Python validation: run both dataset preflight and 72-row measured benchmark, check unique dataset/case/seed/method combinations and published model provenance. Compare outputs from actual measured checkpoints against exported JavaScript and physical acquisition preprocessing. Do not claim Bristol-to-live 4-node compatibility.

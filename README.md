# UWB v6.3 — dual-mode U-FusePF / Đề tài 5

**Flash once per board; change Active/Passive on `/modes.html`.** Read `DUAL_MODE_README.md` first. The remainder of this section describes the original passive pipeline. Active uses independently trained residual CNN experts and the same reliability network architecture with direct-range observations.

Four fixed ESP32–DW1000 nodes (IDs 0, 1, 2, 4), six bistatic CIR links, passive single-person tracking. The former tag is a fixed node. Python is offline training/export only. The same three trained networks execute in JavaScript on the Vercel Node.js backend: two PaperResidualCNN experts and the UncertaintyFusionNet, with validation priors, disagreement uncertainty and adaptive Student-t PF. No Redis, Blob, Firebase, Python gateway or scalar-range fallback. Vercel itself is a cloud service: hosted inference requires Internet and uploads the CIR profiles to Vercel. No persistent remote data store is used. Browser holds calibration, particle state and trajectory; keep one controlling tab open. The browser directly accesses the ESP32s on the LAN; Vercel cannot reach private addresses itself.

## Vercel deployment

1. Push this update to GitHub. Import the repository into Vercel.
2. Framework: Other. Root Directory: `web`. Node.js: 22.x. Build and install commands: leave unset/disabled. Output directory: `public` (also specified in `vercel.json`). The `api/track.js` Node function is deployed together with the frontend. No external npm packages are required. Use the final production deployment origin in firmware; preview origins are not automatically authorized.
3. Set actual measured `anchors` and room `bounds_xy` in `web/passive_geometry.json` (coordinate units metres, node order 0,1,2,4). Every triple must be noncollinear. Redeploy after changes. The API GET `/api/track` reports whether real weights are ready. Missing/invalid weights prevent inference.
4. Configure and flash the four Arduino sketches as in `esp/README.md`. Use one LAN with client isolation disabled and stable DHCP reservations. Wi-Fi P412 and production origin `https://uwb-phi.vercel.app` are already configured in all four sketches. No device token or private header is required. All DW1000 source is bundled in each sketch; no downloader or Library Manager step is required. Keep this repository private because the sketches contain the Wi-Fi password. The serial monitor prints node IP after Wi-Fi connection.
5. Open Vercel URL in recent Chrome, enter all four node IPs, grant Local Network Access permission. Only one controlling tab should run (it schedules radio transmissions). Empty room and calibrate all six links again after this firmware update; each requires five valid CIR profiles. Tracking starts after calibrated links have eight consecutive fresh samples. A node outage immediately removes incident links; the remaining three links permit degraded tracking. On recovery, the restored links must acquire eight consecutive fresh profiles. Two missing nodes leave insufficient links; no live position is returned. OLED feedback expires if the browser stops sending it.

The browser directly receives CIR from ESP32 local HTTP and posts only four preprocessed profiles per eligible link plus PF state to `/api/track`. A Vercel function runs the CNNs, fusion and PF and returns position and updated state. No serverless process-memory dependency for PF state. The frontend stores background calibration in localStorage keyed by geometry and node addresses, trajectory in memory; use Download to save the current state. One-person tracking assumes a person is present; no separate presence classifier. Do not publicly expose the inference endpoint for high-volume use without access protection/rate limiting. IP-only device HTTP has no authentication; keep the devices on a trusted LAN and do not forward their ports to the Internet. Hosted browser permission and actual board CIR quality still require testing.

## Train and publish exact weights

Install the reference training dependencies in your Python environment:

```bash
python -m pip install -r python_training/reference/requirements.txt
python python_training/train_reference.py quick-run
```

The training command above uses synthetic demo data; it is not physical validation. Use the appropriate reference configuration and measured dataset for deployment. The exporter accepts the directory containing `paper_cir.pt`, `paper_var.pt`, `proposed_full.pt` from one run. For example:

```bash
python python_training/export_js.py python_training/reference/results/quick/checkpoints/case1_seed11 --provenance synthetic
```

Use `--provenance measured` only when the training/calibration evidence genuinely supports measured-data provenance. For legacy checkpoints with missing indexing/scale metadata, provide `--indexing corrected --min-scale-fraction 0.004` **only if those values match the actual training configuration**. The export strictly validates and loads the original PyTorch checkpoint architecture; writes `web/weights/js/model.json` (float32 tensor bytes in base64, shapes and normalization metadata) and `web/weights/js/manifest.json` (SHA-256). No ONNX/native bindings needed. JSON is private to the backend bundle, not served as a public static asset. Commit both files together:

```bash
git add web/weights/js/model.json web/weights/js/manifest.json
git commit -m "Publish trained U-FusePF JS weights"
git push
```

Vercel redeploys automatically when Git integration is enabled. Synthetic weights are blocked by default. For explicitly labelled diagnostic deployment only, set `ALLOW_SYNTHETIC=1` in Vercel and redeploy. No fabricated or test weights are shipped.

## Optional completely local Node.js operation

`cd web && npm start` then open `http://localhost:8000` in Chrome on that computer. Same JS frontend/backend, no Vercel or Internet during operation; no Python server. The sketches also allow this exact localhost origin. For other local origins, explicitly configure firmware origin.

## Tests

```bash
python python_training/test_js_export.py
cd web
npm test
node --experimental-strip-types --test tests/firmware_host.test.ts
```

The first script uses temporary random-initialized test checkpoints with controlled bias solely for numerical parity; it tests all four single-node failures, recovery, malformed and insufficient link sets. The weights are never published. Historical scalar-range TypeScript source is legacy research; the active residual CNN trainer and API are now part of the dual-mode runtime. See `TEST_REPORT.md` for limitations.

## Demo update
See [DEMO_MULTIMODE_UPDATE.md](DEMO_MULTIMODE_UPDATE.md) for the cumulative scheduler, replay, adaptive link, and fine-tuning patch.

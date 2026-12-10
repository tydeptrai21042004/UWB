# UWB TagTrack 5.1 — independent ESP32 HTTPS cloud mode

## Architecture and limits
Each of Anchor 0, Anchor 1, Anchor 2 and Tag 4 independently connects to the same Vercel HTTPS origin. They may use different Wi-Fi networks (or phone hotspots). No PC gateway, inbound port, VPN or tunnel is needed. **The boards must still be within UWB radio range of one another.** The tag schedules three DS-TWR links over UWB; anchors return their own measured distances to Vercel. Tag sends its own heartbeat. All four POST authenticated snapshots and receive the existing ASCII OLED feedback in the HTTP response. No cloud round trip participates in timing-critical DS-TWR. Cloud mode supports **three surveyed fixed anchors only**. Legacy UDP mode retains the other geometry modes.

A Vercel Function cannot provide reliable durable shared process memory or writable deployment files. A single **private Vercel Blob** store holds four bounded JSON files, one per device. No SQL, Redis, Firebase, additional server or database. The store is required in cloud mode. Private consistent reads (`useCache:false`) avoid stale CDN cache. No public Blob access or storage credentials on ESP32. No permanent historical archive: each upload replaces one device snapshot; the cloud history endpoint reconstructs only the recent overlapping window (up to 20 seconds). Download browser recordings for long-term history.

## 1. Train and deploy weights
From repository root:
```
cd python_training
pip install -r requirements.txt
python train_active.py --geometry fixed
```
Commit `web/weights/active.json` and push. Public measured-data weights are not physical board-specific calibration. With bundled synthetic weights, cloud API returns raw calibration frames but suppresses position until trained weights are deployed. `UWB_ALLOW_SYNTHETIC=1` explicitly enables diagnostic tracking only. For actual board calibration, export CSV in the web UI, use `python train_active.py --csv calibration.csv --geometry fixed`, then commit/redeploy the resulting weights.

## 2. Vercel configuration
Import your GitHub repository. Root directory `web`, Framework preset Other, Node.js 22.x, Install command default (`npm install`), Build command `npm run build`, Output directory `public`. The `vercel.json` already supplies the build/output settings. Use a production URL accessible to the boards; Vercel deployment protection must not intercept the API (use an appropriately accessible production deployment, with the API's own bearer authorization). Do not expose tokens in public JS.

From Vercel Storage/Marketplace, create and connect **one Private Blob store** to this project and Production environment. `BLOB_READ_WRITE_TOKEN` should be supplied by the integration (or configure the store's supported credentials). SDK pinned to 2.9.0; requires private consistent-read support.

Generate five independent random secrets locally, e.g. `node -e "for(const k of ['UWB_DEVICE_TOKEN_0','UWB_DEVICE_TOKEN_1','UWB_DEVICE_TOKEN_2','UWB_DEVICE_TOKEN_4','UWB_VIEW_TOKEN'])console.log(k+'='+require('crypto').randomBytes(32).toString('hex'))"`. Add each to Vercel Production environment variables. Keep them distinct; never commit tokens or Wi-Fi passwords. Viewer token is separate from device tokens. Also set `UWB_GEOMETRY_JSON` to the actual surveyed geometry as a one-line JSON string, for example (EXAMPLE ONLY):
```
{"anchors":[[0,0],[6,0],[0,4]],"bounds_xy":[[0,6],[0,4]],"anchor_ids":[0,1,2],"tag_id":4}
```
The website Settings tab can export the geometry JSON. Redeploy after changing environment variables or weights. Test with:
```
curl -H 'Authorization: Bearer YOUR_VIEW_TOKEN' https://YOUR-PROJECT.vercel.app/api/model
curl -H 'Authorization: Bearer YOUR_VIEW_TOKEN' https://YOUR-PROJECT.vercel.app/api/state
```
The model endpoint should return JSON and state should initially report waiting for devices. An unauthorized request should return 401. A 503 indicates storage or geometry configuration failure.

## 3. Flash all four ESP32 boards
Open the corresponding sketch: `esp/anchor0/anchor0.ino`, `esp/anchor1/anchor1.ino`, `esp/anchor2/anchor2.ino`, `esp/tag/tag.ino`. Retain the original DW1000 hardware setup and antenna-delay calibration. Use the original Arduino-ESP32 and DW1000 library setup. Each sketch is standalone. Set:
```
#define CLOUD_MODE 1
#define WIFI_SSID "YOUR_OWN_WIFI"
#define WIFI_PASSWORD "YOUR_OWN_PASSWORD"
#define CLOUD_URL "https://YOUR-PROJECT.vercel.app"
#define DEVICE_TOKEN "SECRET_FOR_THIS_NODE_ID"
```
Do not append `/api/device` or a trailing slash to CLOUD_URL. Every board can use a different Wi-Fi SSID and password; do not modify its NODE_ID. Keep credentials local, not in Git. All boards need outbound HTTPS and NTP (UDP 123) for UTC clock sync and certificate validation. TLS uses a bundle of standard root CAs; if the domain's trust chain changes, add its verified CA root. Never use `setInsecure()`. Check Serial Monitor at 115200 for errors. The HTTPS task is separate from the UWB radio loop.

## 4. Connect from anywhere
Open the deployed website, enter UWB_VIEW_TOKEN and click Connect live. The origin is prefilled. Device snapshots are sent approximately every 10 seconds plus network processing time, and dashboard polls approximately every 10 seconds; actual response delay can be longer. For near-real-time high-rate tracking use legacy UDP. An anchor buffer retains up to 64 recent ranges; cloud inference joins only identical UWB cycle IDs and rejects inconsistent timestamps, stale nodes and incomplete cycles. The cloud replays the recent synchronized ranges through the existing Tracker/200-particle filter, rather than assuming a serverless instance preserves the particle state. Calibration records a fresh distinct raw frame per browser poll, not every radio sample. OLED gets authenticated HTTPS response and marks feedback stale after 15 seconds without a new response; the position itself can be up to 20 seconds old at response time. ACK means feedback was received, not proof the OLED hardware rendered it.

## 5. Usage/cost and security
Default 10-second interval is intended for demonstrations, not continuous 24/7 use. At theoretical maximum 4 x 8640 = 34,560 device writes/day and up to 103,680 device-triggered Blob reads/day, plus dashboard reads; actual intervals include HTTP duration. Vercel Functions and Blob operations have plan limits and may incur costs. Monitor usage, stop boards when not needed, and increase CLOUD_INTERVAL_MS only together with freshness/window/buffer sizing and OLED timeout if needed. Use Vercel spend controls. No claim of free continuous operation. The snapshots are private but stored until overwritten/deleted; delete the four Blob objects when no longer needed. Use one board per device ID/token. Avoid multiple installations sharing a store/project. The API validates IDs, samples, payload size and auth; for public production use consider platform rate limits to protect quota from compromised tokens.

## 6. Optional legacy mode
Set `CLOUD_MODE 0` in **all four** sketches, set SERVER_IP to the local gateway, and use original UDP gateway commands. No Blob needed for local mode. `npm run dev` still serves local demo; `npm run gateway` still supports local fixed/two-fixed/relative operation.

## Verification
44 Node.js tests passed (38 existing + 6 cloud); static build and JavaScript syntax check passed. Cloud handler tests use an injected in-memory mock store and real Node Request/Response, not a live Vercel deployment. Existing host C++ tests validate protocol/math and identical board logic, not full Arduino compilation. Actual Vercel Blob SDK installation/deployment and physical ESP32 flashing, TLS/NTP connectivity, UWB timing and ranging accuracy are unverified here. Cloud protocol is fixed-anchor only. No modifications to previous v5 Python training changes or reference algorithm.

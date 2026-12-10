> **v5.1 cloud mode (default firmware):** All four ESP32 boards connect independently to Vercel via HTTPS. See [cloud setup](CLOUD_SETUP.md) for the private Blob store, credentials, surveyed geometry, deployment and flashing. The instructions below describe the retained legacy local UDP mode (`CLOUD_MODE 0`).

# UWB TagTrack v5.0 — three anchors, one tag, four Arduino sketches

This revision integrates the supplied **U-FusePF** simulation as an unchanged offline passive research pipeline and uses a separately labelled **active scalar-range adaptation** for the four ESP32 devices. The live firmware sends only scalar direct ranges (RNG1), not dynamic/background CIR and variance. Consequently, the passive CNN weights cannot be deployed faithfully with this firmware. All four ESP32s display server-computed coordinates.

## Three folders

- `esp/`: exactly four independent `.ino` sketches, one for each board. No local header files, library copies or PlatformIO project.
- `web/`: Node.js TypeScript gateway, JSON model weights, dependency-free dashboard, Vercel config, tests. No Python code or Redis. Node 22.16+ supports execution of the erasable TypeScript source with `--experimental-strip-types`.
- `python_training/`: offline active range fusion training and original passive U-FusePF reproduction: automatic real-data acquisition for active training, validation, evaluation and JSON export. Python is not required for live deployment.

## Start immediately (no hardware)

Install Node.js 22.16 or later. From the extracted project:

```sh
cd web
npm run dev
```

Open `http://127.0.0.1:8000`. Click Connect live to connect to the simulated gateway; the initial bundled demo is independent of the gateway. The gateway generates simulated UWB ranges, loads `weights/active.json`, estimates position and streams JSON. Synthetic provenance is always visible. No npm packages are needed.

## Hardware setup

See `esp/README.md` for wiring and Arduino IDE setup. Open and flash the four individual sketches `anchor0/anchor0.ino`, `anchor1/anchor1.ino`, `anchor2/anchor2.ino`, `tag/tag.ino`; edit Wi-Fi, gateway IP and board-specific antenna delay in each sketch. No need to edit a separate header. Each board has a unique hardcoded ID (0, 1, 2, 4). The gateway coordinates ranging and returns OLED data to all four devices.

Copy `web/geometry.example.json` to `web/geometry.json`; replace its anchor coordinates and room bounds with measured values (metres). Three anchors, noncollinear, same height as tag or a validated height compensation. Start the gateway (from `web/`):

```sh
npm run gateway -- --geometry geometry.json --allow-synthetic-live --host 0.0.0.0
```

`--allow-synthetic-live` is an explicit diagnostic override. With measured weights, omit it. `--host 0.0.0.0` allows other LAN browsers to access the local HTTP dashboard; UDP always binds all interfaces. For same-computer browsers, the default HTTP bind is loopback, which minimizes network exposure. Configure the firewall appropriately and only use a trusted LAN. Optional `--viewer-token` protects the HTTP JSON endpoint; prefer the `UWB_VIEW_TOKEN` environment variable rather than exposing it on a command line. This token does not authenticate UWB UDP packets.

Modes (append flags to `npm run gateway -- ...`):

| Mode | `--active-geometry` | Required links | Interpretation |
|---|---|---:|---|
| Three fixed anchors | fixed (default) | 3 | Room frame |
| Two fixed anchors, one movable | two-fixed | 6 | Room frame, assumes anchor 2 stays on known side |
| Three movable anchors | relative | 6 | Relative frame: A0 origin, A1 +X, A2 positive Y |

All-anchor movement cannot be recovered in an absolute room frame from pairwise ranges alone. Relative-frame trajectories are not absolute physical paths. If all devices translate/rotate together, measurements cannot reveal that movement. Six links are measured sequentially, not simultaneously; fast motion during a cycle can reduce accuracy. The gateway rejects missing or inconsistent cycles rather than falsely claiming a valid position. It clears the trajectory on invalidation to avoid drawing a line across a data gap. The model uses 200 particles and deterministic seeded pseudorandom sampling. The TypeScript tracker uses a seeded RNG; the offline trainer exports calibration coefficients, not particle states. The export is checked against TypeScript inference.

## Deploy web to Vercel

Import your GitHub repository into Vercel. Set **Root Directory = `web`**, **Framework Preset = Other**, **Output Directory = `public`**, leave build/install commands empty, and deploy. `web/vercel.json` is included. There are no Vercel environment variables, databases or cloud services to configure. The static dashboard loads the bundled demo without hardware.

For a live session on the gateway computer, start the local Node server with the exact deployed origin:

```sh
npm run gateway -- --geometry geometry.json --allow-synthetic-live --origin https://YOUR-PROJECT.vercel.app
```

Open the Vercel site, enter `http://127.0.0.1:8000` as gateway URL, and click Connect live. Browser support for HTTPS-to-loopback/local-network access differs; grant local-network permission if requested. If blocked, use the local dashboard. On other LAN devices, the gateway must bind `0.0.0.0` and their browser must be allowed to access its LAN address. For remote internet users, a reachable HTTPS gateway or secure tunnel/VPN is necessary; this package intentionally does not create one or expose the radio to the internet. The optional viewer token and exact CORS origin should be used for nonlocal access. Do not expose the gateway without appropriate authentication and TLS.

Vercel hosts the website only. A persistent Node gateway is essential for UDP ranging, stateful Particle Filtering and OLED feedback; Vercel's immutable deployment filesystem is not a shared writable database. Running the gateway on Vercel is not supported. JSON state is written locally to `web/runtime/state.json` via atomic rename. Accepted frames are automatically recorded in `web/runtime/history.jsonl` (one JSON object per line) with raw/corrected ranges, position, timestamp and diagnostics; particle clouds and repeated trajectory arrays are omitted from history. The current segment rotates to `history.jsonl.1` at 5 MiB; only two segments are retained (approximately 10 MiB total under the default configuration, excluding the latest-state file). Use `--history-max-bytes 1048576` for 1 MiB segments, `--history-file PATH` to override the default path, or `--no-history` to save only the latest state. History defaults to the same directory as the state file. Files persist across restarts until rotated or manually deleted; stop the gateway before deleting `runtime/`. The dashboard can download a JSON snapshot, record and replay sessions, load up to 2,000 recent gateway records, and export calibration CSV. No Redis, Firebase, MongoDB, SQLite or cloud API required. Vercel documentation: https://vercel.com/docs/builds/configure-a-build and https://vercel.com/docs/functions/runtimes.

## Offline training and JSON weights

```sh
cd python_training
python -m pip install -r requirements.txt
python train_active.py
```

The default command downloads three published eWINE DWM1000 localization CSV recordings (13,400 documented raw measurements), validates their format and row counts, fits two scalar-range experts, learns distance-dependent scales and validation reliability priors, evaluates a different indoor environment, and writes `../web/weights/active.json` and `results/training_report.json`. No synthetic fallback. The first run needs internet; use `python train_active.py --offline` after download. Cache and reports are not bundled or committed. The shared public-data prior is applied to all six link keys because the pairwise source does not identify your individual devices. Actual per-link calibration is supported with `python train_active.py --csv measured_ranges.csv` (see training README).

The initial deployed format-3 weights are explicitly synthetic diagnostic weights generated from the previous synthetic calibration coefficients (seed 42); the static bundled demonstration is the labelled legacy simulation. Successful real-data training replaces the active weight file; restart the Node gateway afterward. The website labels public-data weights separately, and replay measurements remain labelled synthetic even after real weight export. Do not confuse range calibration on external hardware with validated tracking accuracy in your room. The public dataset is sequential pairwise ranging, not synchronized trajectories. The three-anchor static evaluation assembles measurements at the same fixed tag position and is not a temporal PF benchmark.

### Exact original U-FusePF research training

```sh
cd python_training
python -m pip install -r reference/requirements.txt
python train_reference.py quick-run
# or: python train_reference.py full
```

The supplied simulation source, configurations, data and converter are preserved in `reference/`. It trains both residual CNNs and the local reliability network, performs validation-prior fusion and adaptive mixture Student-t PF. Its bundled MAT file is synthetic; original real passive data must be supplied using the reference converter. The reference does not overwrite active JSON weights. See `python_training/README.md` for the mathematical distinction.

### Mobile dashboard

Responsive at 320px and above: stacked panels, two-column metrics, touch-sized controls, scrollable link table and device-pixel-ratio-aware canvas. On a phone connected to the same Wi-Fi, run the gateway with `--host 0.0.0.0` and open `http://<gateway-LAN-IP>:8000` on the phone (not `127.0.0.1`, which denotes the phone itself). A Vercel-hosted viewer needs a reachable HTTPS gateway and allowed CORS origin.

## Tests

```sh
cd web
npm test
npm run build
```

The host C++ firmware parser/math test requires `g++` (otherwise skipped). The gateway tests start real local UDP and HTTP sockets and emulate four devices. They do not simulate radio propagation or compile complete ESP32 firmware. The TypeScript is executed by Node's type-stripping runtime; a full TypeScript type-check/build using external type packages is not part of this dependency-free package.

```sh
cd python_training
python -m pip install -r requirements.txt
python -m unittest -v test_training
```

See `TEST_REPORT.md` for actual verification results. For the Python-to-TypeScript export test, install Node 22.16+. Training tests use temporary generated fixtures only, not physical measurement evidence. Web tests use a fixed synthetic test model so retraining does not invalidate the protocol tests.

## Main changes and remaining work

- Four standalone sketches, 14-byte direct-range UDP report instead of 216 bytes, retained legacy report decoding, OLED feedback and Wi-Fi auto-reconnect.
- Replaced Python web server with dependency-free Node/TypeScript. Robust range solver, learned range scale and confidence, Student-t particle filter, geometry checks, stale-data rejection, duplicate/incorrect sender rejection, JSON logging, dashboard particle toggle and uncertainty visualization.
- Preserved automated tests for all geometry modes, malformed packets, missing links, duplicate/forged source packets, dropout/recovery, viewer authentication, CORS, timing wrap and OLED parser. Includes 13 active offline training tests covering download/cache, failure handling, validation split, per-link training and TypeScript export compatibility.
- Real dataset download could not be completed in the test environment (DNS unavailable). No measured-data weights or results are claimed.
- Hardware firmware compilation/flash, physical ranging, OLED testing and deployment to an actual Vercel account remain unverified. Physical accuracy cannot be concluded from synthetic software tests. The original UWB library version and exact board configuration are not supplied. Continuous mobile-anchor passive radar sensing is not implemented.


## v5.0: optional remote viewing (no database)

Local mode remains the recommended setup. Use Node 22.16+ and run `npm run gateway -- --geometry geometry.json` from `web/` after training measured weights. ESP32 boards use the gateway computer's LAN IP and UDP port 9000; HTTP and UDP are independent. Keep UDP on a trusted network: the existing protocol is not cryptographically authenticated. Never forward UDP 9000 to the public internet.

For a temporary demonstration from another network, install `cloudflared` on the gateway computer, then run in two terminals (Bash/WSL; substitute your actual Vercel origin):

```bash
cd web
export UWB_VIEW_TOKEN="$(node -e "process.stdout.write(require('node:crypto').randomBytes(32).toString('hex'))")"
printf '%s\n' "$UWB_VIEW_TOKEN" # copy privately into the dashboard
npm run gateway -- --geometry geometry.json --origin https://YOUR-PROJECT.vercel.app
```

```bash
cloudflared tunnel --url http://127.0.0.1:8000
```

Open the deployed Vercel page, enter the generated HTTPS gateway URL and the viewer token, then click **Connect live**. The gateway machine and tunnel must stay running. Quick Tunnel URLs are temporary and intended for development only; for permanent operation use a properly authenticated stable HTTPS endpoint. See https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/ . Do not add the token to Git or Vercel static files. The HTTP tunnel only serves the dashboard API, not ESP32 UDP; ESP32 devices on different networks would need a private routed network/VPN that carries UDP to the gateway, or a redesigned HTTPS device transport. WAN latency can break the 60 ms ranging schedule even with routing. Vercel alone cannot replace the gateway. The devices must still be within UWB radio range of each other.

## v5.0 dashboard and weights

Six tabs: Live (zoom/pan, floor-plan overlay stretched to room bounds, rectangular geofence, visible trajectory length), History (bounded recording, import/export/playback), Calibration (known distances and unique hardware raw cycles, export CSV), Model (read-only inspection), Devices (heartbeat and OLED diagnostics), Settings (download geometry and save display preferences). Browser recordings are volatile; export before closing. History is bounded local JSONL. No write API, new npm packages, database, or persistent cloud storage. A read-only viewer token protects all tracking APIs when configured.

Default training exports format 3, storing common link coefficients once and optional overrides. The exporter tests six-decimal rounding against uncompressed predictions over a dense range grid, increases precision when necessary, and preserves format-2 likelihood in the gateway. Use `--export-format 2` for legacy deployments or `--legacy` for format 1. Fixed-only hardware calibration: `python train_active.py --csv calibration.csv --geometry fixed` (three tag links only; incompatible with movable-anchor geometry). Keep at least 20 observations per link per split, and use genuinely separate sessions. The bundled compact weights are synthetic diagnostics, not real-device calibration. No particle-filter rewrite or new ESP firmware is needed for this revision.

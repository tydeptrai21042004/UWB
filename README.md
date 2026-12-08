# UWB TagTrack v3 — three anchors, one tag, four Arduino sketches

This revision is based on the supplied active-tracking project, with the original DOCX passive U-FusePF research retained separately in `python_training/`. The deployed method is active direct ranging with learned per-link calibration and Student-t adaptive particle filtering. It does **not** claim to implement passive reflected-CIR human tracking using the carried tag. All four ESP32s display server-computed coordinates.

## Three folders

- `esp/`: exactly four independent `.ino` sketches, one for each board. No local header files, library copies or PlatformIO project.
- `web/`: Node.js TypeScript gateway, JSON model weights, dependency-free dashboard, Vercel config, tests. No Python code or Redis. Node 22.16+ supports execution of the erasable TypeScript source with `--experimental-strip-types`.
- `python_training/`: offline supervised active range model training, earlier Python reference and preserved original passive research experiments, data and proposal. Python is not required for live deployment.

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

All-anchor movement cannot be recovered in an absolute room frame from pairwise ranges alone. Relative-frame trajectories are not absolute physical paths. If all devices translate/rotate together, measurements cannot reveal that movement. Six links are measured sequentially, not simultaneously; fast motion during a cycle can reduce accuracy. The gateway rejects missing or inconsistent cycles rather than falsely claiming a valid position. It clears the trajectory on invalidation to avoid drawing a line across a data gap. The model uses 200 particles and deterministic seeded pseudorandom sampling. The TypeScript port uses a different RNG from NumPy, so complete trajectories are not bit-identical. Range calibration, confidence and scale computations were numerically checked against the Python reference.

## Deploy web to Vercel

Import your GitHub repository into Vercel. Set **Root Directory = `web`**, **Framework Preset = Other**, **Output Directory = `public`**, leave build/install commands empty, and deploy. `web/vercel.json` is included. There are no Vercel environment variables, databases or cloud services to configure. The static dashboard loads the bundled demo without hardware.

For a live session on the gateway computer, start the local Node server with the exact deployed origin:

```sh
npm run gateway -- --geometry geometry.json --allow-synthetic-live --origin https://YOUR-PROJECT.vercel.app
```

Open the Vercel site, enter `http://127.0.0.1:8000` as gateway URL, and click Connect live. Browser support for HTTPS-to-loopback/local-network access differs; grant local-network permission if requested. If blocked, use the local dashboard. On other LAN devices, the gateway must bind `0.0.0.0` and their browser must be allowed to access its LAN address. For remote internet users, a reachable HTTPS gateway or secure tunnel/VPN is necessary; this package intentionally does not create one or expose the radio to the internet. The optional viewer token and exact CORS origin should be used for nonlocal access. Do not expose the gateway without appropriate authentication and TLS.

Vercel hosts the website only. A persistent Node gateway is essential for UDP ranging, stateful Particle Filtering and OLED feedback; Vercel's immutable deployment filesystem is not a shared writable database. Running the gateway on Vercel is not supported. JSON state is written locally to `web/runtime/state.json` via atomic rename. Optional `--history-file runtime/history.jsonl` records accepted frames (file can grow; manage retention). The dashboard can download a JSON snapshot. No Redis, Firebase, MongoDB, SQLite or cloud API required. Vercel documentation: https://vercel.com/docs/builds/configure-a-build and https://vercel.com/docs/functions/runtimes.

## Offline training and JSON weights

```sh
cd python_training
python -m pip install -r active_requirements.txt
python train_active.py
```

The active trainer generates 24,000 synthetic measurements for 3 anchors + 1 carried tag. It fits six per-link robust linear bias/scale calibrators (three tag links and three anchor links). Validation estimates the Student-t scale; test data are held out. Training exports `../web/weights/active.json` (~1.1 KB). Restart the gateway to load new weights. The initial included weights are from the previous synthetic active training run. They are not passive CNN weights. For physical calibration, collect independent measurement sessions with known distances and prepare a CSV with header `split,link,measured_m,true_m`. Links: `0-1,0-2,1-2,0-4,1-4,2-4`. Splits `train,val,test` should be separated by session. At least 20 rows per link and split are required. Train using `python train_active.py --csv measured_ranges.csv`. Do not call simulated data measured. Real data are not bundled.

The original passive CNN/ellipse/PF experiments and proposal are included under `python_training/` as academic reference; they require the original data and dependencies, and are not used by the active gateway. See `python_training/ACTIVE_TRAINING.md` and the original proposal. Passive export goes to `python_training/passive_reference_web/weights/`, not the deployed active model. The supplied passive `.mat` example is synthetic. Do not use passive metrics to claim active tracking performance.

## Tests

```sh
cd web
npm test
npm run build
```

The host C++ firmware parser/math test requires `g++` (otherwise skipped). The gateway tests start real local UDP and HTTP sockets and emulate four devices. They do not simulate radio propagation or compile complete ESP32 firmware. The TypeScript is executed by Node's type-stripping runtime; a full TypeScript type-check/build using external type packages is not part of this dependency-free package.

```sh
cd python_training
python -m pip install -e .
python -m pip install pytest
python -m pytest -q
```

See `TEST_REPORT.md` for actual verification results. For the Python/TypeScript parity test, install Node 22.16+. The existing research tests also require the original PyTorch/SciPy dependencies.

## Main changes and remaining work

- Four standalone sketches, 14-byte direct-range UDP report instead of 216 bytes, retained legacy report decoding, OLED feedback and Wi-Fi auto-reconnect.
- Replaced Python web server with dependency-free Node/TypeScript. Robust range solver, learned range scale and confidence, Student-t particle filter, geometry checks, stale-data rejection, duplicate/incorrect sender rejection, JSON logging, dashboard particle toggle and uncertainty visualization.
- Added automated tests for all geometry modes, malformed packets, missing links, duplicate/forged source packets, dropout/recovery, viewer authentication, CORS, model parity, training validation, timing wrap and OLED parser.
- Hardware firmware compilation/flash, physical ranging, OLED testing and deployment to an actual Vercel account remain unverified. Physical accuracy cannot be concluded from synthetic software tests. The original UWB library version and exact board configuration are not supplied. Continuous mobile-anchor passive radar sensing is not implemented.

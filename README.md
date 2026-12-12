# UWB v6.0 — local passive U-FusePF

Four **fixed** ESP32/DW1000 nodes (IDs 0, 1, 2, 4), six bistatic CIR links, two original CNN ToF experts, the original reliability network, and a stateful adaptive Student-t particle filter. No tag on the person, no Vercel, no external API, no cloud storage. All four sketches use the same logic; `esp/tag/` is retained as a folder name only. This is a change from the former active tag-ranging application, not a compatible firmware update for that protocol.

## 1. Install and run locally

Use Python 3.10–3.12 recommended (CPU PyTorch is sufficient). From the repository root:

```sh
python -m pip install -r web/requirements.txt
python web/passive_server.py
```

Open http://localhost:8000 on the gateway or http://GATEWAY_LAN_IP:8000 on a phone connected to the same LAN. UDP 9000 and HTTP 8000 must be permitted by the local firewall. A laptop/PC running the gateway must remain on. The LAN can be an ordinary router without an Internet uplink. Package installation and Git downloads may require Internet once; operation does not. Use a trusted isolated LAN; this lightweight UDP/HTTP protocol is not authenticated or encrypted and must not be exposed publicly. `--host 127.0.0.1` is for same-host testing only, not ESP32 deployment.

## 2. Hardware

1. Survey all four fixed node positions in metres and edit `web/passive_geometry.json`. Every possible surviving triple must be noncollinear. The bundled 6 x 4 m rectangle is an example, not a measured room.
2. Configure Wi-Fi and the gateway IPv4 address in each of the four `.ino` files; flash all four. See `esp/README.md`.
3. With all four nodes powered and the room empty, click **Start empty-room calibration**. Thirty consecutive CIR profiles per link form background mean and variance; the gateway persists them in `web/local_data/background.npz`. Recalibrate with all nodes available after moving a node or changing the environment. Never calibrate with the target present.
4. Install trained weights as below. Once calibrated and with eight fresh profiles per link, the gateway estimates reflected ToF and updates the particle filter. The dashboard and OLED report the live status. A missing or invalid model produces no invented position.

## 3. Training and weight deployment

The original passive research training implementation is retained under `python_training/reference/`. Use it, not `train_active.py` (the latter belongs to the archived active scalar-range experiment).

```sh
python -m pip install -r python_training/reference/requirements.txt
python python_training/train_reference.py quick-run
python python_training/publish_passive.py python_training/reference/results/quick/checkpoints/case1_seed11 --provenance synthetic
```

For a longer run, use `full` instead of `quick-run`, select ONE trained case/seed using validation evidence, and pass that run's `results/full/checkpoints/caseX_seedY` directory to the publisher. For measured data, configure the reference MAT input and training/validation split, then use `--provenance measured` only if the actual training data are measured passive CIR/variance data. The bundled MAT is synthetic. Publishing does not train or select a best run.

The publisher verifies all three checkpoints and writes:

```text
web/weights/passive/
  paper_cir.pt
  paper_var.pt
  proposed_full.pt
  manifest.json
```

Commit all four files together to GitHub. On the local gateway machine, `git pull` and restart `python web/passive_server.py`. The gateway automatically reads this directory at startup; no source changes or separate weight conversion are required. No GitHub requests are made during tracking. Keep the manifest and checkpoints together. Missing files, mismatched SHA-256, incompatible architecture or indexing produce a visible load error. For older checkpoints without metadata, explicitly provide `--indexing corrected --min-scale-fraction 0.004` only if those match the original configuration.

Synthetic weights are deliberately rejected in ordinary operation; use `python web/passive_server.py --allow-synthetic` for a labelled diagnostic run. This does not establish physical accuracy. No trained checkpoints are fabricated or bundled in this update. `web/weights/active.json` belongs to the archived scalar-range implementation and is not read by the new gateway.

## 4. Mathematical and fault-tolerant behaviour

The live predictor imports the actual `PaperResidualCNN` and `UncertaintyFusionNet` classes from the research pipeline. It uses the original profile normalization, validation-MAE reliability priors, local reliability gates and uncertainty formula, adding the direct path ToF to the predicted excess ToF. The particle filter uses bistatic ellipses, not tag-to-anchor circles, with Student-t mixture likelihood on fresh valid observations only. Online motion/initialization and timing are deployment adaptations; the original offline experiment is preserved.

| State | Fresh valid links | Behaviour |
|---|---:|---|
| Normal | 6 | Full U-FusePF |
| Degraded | 3–5, spanning at least 3 nodes | Partial-observation update |
| Insufficient | fewer than 3 or fewer than 3 nodes | No live position; show last known with age |
| Recovering | returning links collecting 8 fresh profiles | Keep using surviving links |

Loss of any one of the four nodes leaves three links between the remaining nodes. No individual node is the coordinator; the gateway schedules pairs independently. Failed links are excluded immediately, HELLO age marks a device offline after 2.5 s, and recovering links rejoin after eight consecutive samples. Existing calibrated background is retained after power loss. This assumes initial background calibration completed successfully. If the server is restarted, background is restored from disk but the PF is reinitialized; local trajectory history is in memory and can be downloaded as a state JSON. If two nodes fail, unique passive 2D position is not established and live position is withheld. All estimates are conditional on a single person being present; no independently validated presence detector is implemented.

## 5. Verification

```sh
python -m unittest discover -s web/tests -p test_passive.py
cd web
node --experimental-strip-types --test tests/firmware_host.test.ts
```

The latter optional host check requires Node 22 and g++. Arduino compilation, DW1000 accumulator extraction, physical LoS/NLoS accuracy, RF slot timing and actual power-cycle recovery require physical commissioning. CIR alignment, gain, variance window and input distribution must be verified against measured training data. No physical accuracy claim follows from software tests. See `TEST_REPORT.md`.

## 6. Legacy source

The old Node scalar-range implementation and its offline calibration scripts remain for reproducibility only. They are not started by `npm start`, `npm run dev` or `npm run gateway`; these convenience commands now invoke the local Python passive gateway. The cloud APIs, Vercel configuration and HTTPS firmware have been removed. The new dashboard is served from `web/passive_public/`.

# v6.0 validation report

Fresh tests in the delivery environment (software, not physical RF tests):

- Python passive runtime: 6/6 unit tests passed; the outage test covers each of the four node IDs separately, immediate exclusion of missing links, heartbeat timeout and eight-frame recovery. Additional tests cover two-node loss, background persistence, stale/duplicate UDP packets, invalid geometry, checkpoint loading/fusion parity with original reference inference, publishing and corrupted hashes. The fault test uses a geometry-known prediction stub; the parity test uses randomly initialized checkpoint fixtures, not trained accuracy evidence.
- Firmware host checks: 2/2 passed (four standalone sketches, common implementation, binary CIR report size declaration, no cloud transport, C++ feedback parser). Host checks are not ESP32 compilation.
- JavaScript syntax: passed for passive dashboard.
- Local server smoke test: actual HTTP startup, dashboard, missing-weights rejection and calibration endpoint passed.

Not verified: Arduino toolchain compilation, DW1000 accumulator register access on hardware, physical RF communication or power-cycle tests, measured-data training or accuracy, real-world presence detection. No trained weights are bundled. The original synthetic thesis results must not be interpreted as hardware results. The default local server requires the four-file checkpoint bundle and an empty-room calibration. Legacy scalar range tests are not certification of the new passive runtime.

# U-FusePF – Visual room setup and radio recovery

Apply at repository root, overwrite files, commit/push, redeploy Vercel and close old tracking tabs. This cumulative patch includes the previous Stable Dual-Mode web changes, so it can also be applied to UWB-main(20261213-164549).zip directly. No firmware, DW1000 library, training or weight files are included or changed.

## Visual room setup
- Active and Passive have a room plan: width/length, corner/inset presets, select Node then click on room, or adjust X/Y individually. Positions persist locally per mode and physical ID combination. Changing the layout clears the measured-geometry confirmation; changing Tag loads the corresponding 3-Anchor layout. Editing is locked while acquisition is running.
- Default is illustrative 3×3 m, not a measurement. Confirm only after comparing with physical layout. Active can run an illustrative demonstration without confirming; research capture still requires confirmed measured geometry. Passive requires confirmation before background calibration. No Tag–Anchor distance entry.

## Passive radio
- A real frame on at least three different links in the past 45 s allows calibration; the stronger three-frame/45 s diagnostic remains distinct. Actual calibration still requires 5 distinct valid samples per link (Quick, default) or 20 (Stable); the live inference still requires 8 samples in the existing 15 s window, 2.5 s freshness and compatible links. No invented/duplicated CIR. Calibration can be completed with at least three calibrated links, if compatible geometry and fresh evidence permit tracking.
- Quick budget 120 s, Stable 240 s; maximum elapsed calibration 360 s including pauses. Temporary misses do not erase samples. The scheduler is preferred. After 20 s without any accepted CIR before calibration, try serialized direct acquisition once; if no success after at least 18 s and a complete sweep, return to the scheduler. Also return if direct becomes silent for 30 s before calibration. Do not switch acquisition domains during calibration or tracking. Scheduler errors renew the lease; skip OLED feedback when no valid position / during calibration, reducing HTTP load. A new connection resets the fallback trial. A scan stop must be acknowledged before manual pulse (except endpoint not implemented, legacy behavior).
- Read radio summary outside advanced details. Distinguish recent valid CIR, stable links, calibrated links, and inference-ready links. A 404 from /cir means no matching fresh frame, not that Wi-Fi is offline.

## Suggested physical test
1. Verify 4/4 correct Passive. Use Quick and select room layout. Keep other tabs closed.
2. Observe recent CIR count. If >=3, confirm physical geometry and start empty-room calibration. Keep room empty; use the partial finish button only if at least three links completed.
3. If there are no frames on both acquisition paths, power-cycle the boards, verify physical IDs, placement, antennas/power, and firmware version; check serial RX frames / TX done / CIR failures. Do not weaken freshness or replace measured frames. The prior observed rate (2–3 successes per 23–24 attempts) may still be insufficient for live inference; increasing calibration time cannot cure RF loss.
4. Active: select Tag via device setup, select room dimensions and Anchor layout, start. Existing robust filtering and mode recovery remain unchanged.

## Verification
Node 22.16.0: 56/56 repository regression tests pass (three new tests: sparse readiness, failed direct recovery, intermittent scheduler). Chromium isolated DOM smoke tests: both geometry editors, coordinate edit, preset, stored geometry reload and disabled state passed. Full-page navigation was blocked by the test environment; real ESP32 RF and Vercel deployment were not tested. No guaranteed RF success or accuracy improvement is claimed.

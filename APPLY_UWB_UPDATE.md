# Apply this update

Extract at the root of UWB-main, overwriting existing files. Includes 78 added or modified repository files, including four complete local DW1000 source trees. No trained weights, binaries, or unrelated source included. No deletions are required against the supplied UWB-main (1)(2).zip. If an older update added esp/vendor_dw1000.py or esp/vendor_dw1000.bat, those are obsolete and may be removed.

Install the ESP32 board package (not DW1000 via Library Manager). Open the four original .ino files with their src folders intact, compile and flash, then recalibrate the empty room from https://uwb-phi.vercel.app. The Wi-Fi credentials are in the sketches as requested. Keep the repo private and use a trusted LAN.

Git: git add README.md esp web/public web/tests/firmware_host.test.ts; git commit -m "Bundle DW1000 firmware and credit graduation project"; git push.

Checks: 5/5 Node/host tests passed (three firmware source/parser checks, two particle-filter checks). The actual existing weights load with provenance measured. All backend, Python training and weight files are byte-identical to the original ZIP. No live hardware or Arduino compiler was available. Browser tests used controlled in-page mock responses, not actual network traffic or radar measurements.

Browser test output:

```
Viewport 1440 1080 PASS {'scroll': 1440, 'inner': 1440, 'canvas': 829.71875}
Viewport 1024 768 PASS {'scroll': 1024, 'inner': 1024, 'canvas': 569.125}
Viewport 768 1024 PASS {'scroll': 768, 'inner': 768, 'canvas': 685.9375}
Viewport 390 844 PASS {'scroll': 390, 'inner': 390, 'canvas': 338}
Viewport 320 740 PASS {'scroll': 320, 'inner': 320, 'canvas': 268}
Normal tracking PASS
Node outage UI PASS
Recovery UI PASS
Export PASS
Insufficient links UI PASS
Disconnect PASS

```

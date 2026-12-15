# Four dual-mode ESP32–DW1000 devices

The four complete sketch folders contain the DW1000 0.9.0 source and Apache-2.0 license. No library downloader, Library Manager installation or Wi-Fi header is needed. The ESP32 board package from Espressif Systems is still required; it supplies Arduino, SPI, Wire, WiFi, WebServer and FreeRTOS. Open each sketch in Arduino IDE with its entire `src` folder and sibling `firmware.cpp` intact. The .ino is a thin entry sketch; the ordinary C++ translation unit avoids Arduino-generated prototypes. Select your actual board and port. Flash `anchor0`, `anchor1`, `anchor2` and `tag` to IDs 0,1,2,4. Flash once per device. Default is Mode 5 (Fixed-Tag, Node 4 as Tag) on first boot after this upgrade with the new config6 NVS key (old config5 ignored). Use `/modes.html` to set all four devices to all five modes (the mode persists and each changed device reboots). Only passive requires all four devices fixed; active requires 3 anchors fixed and the tag mobile.

## Settings taken from the supplied anchor/tag examples

| Function | GPIO / value |
|---|---|
| Reset | 25 |
| IRQ | 34 |
| Chip select | 27 |
| OLED SDA/SCL | 21/22 |
| SPI | Board default (generic classic ESP32: SCK 18, MISO 19, MOSI 23) |
| Radio | MODE_LONGDATA_FAST_ACCURACY, channel 5 |
| Serial | 115200 baud |

The examples use DW1000Ranging for active two-way range measurement. The dual firmware selects DW1000Ranging in active mode and raw DW1000 frame reception/CIR extraction in passive mode. Only one radio protocol starts per boot. The OLED range/peer and stale-state behaviour follow the examples; unchanged pages are not transmitted and refresh is limited to 1 Hz. Mode 5 reads scalar diagnostics in three SPI transactions rather than eight; Mode 1 reads TWR ranges only, with no extra RX metric or CIR reads in the active report callback. Mode 5 reads TWR range and lightweight RX/FP/quality scalars; neither mode captures CIR. /ranges retains cir:null for compatibility. There is no Adafruit dependency. The radio services its IRQ from the main task to avoid SPI transactions in interrupt context; the receiver is explicitly rearmed after processing. This is a local modification of the bundled driver, not a hardware-validated guarantee.

## Connect

Wi-Fi SSID `P412` and https://uwb-phi.vercel.app are configured in each firmware.cpp as requested. Boot, read the assigned IP from OLED or Serial Monitor, connect a phone/PC to SSID `P412`, open the Vercel site in a recent Chrome browser and enter four distinct private IPs. Allow local-network access. Only one controlling tab at a time. The read-only `/health` endpoint can be opened directly on the LAN. No device token; trusted LAN only. In passive mode the browser controls `/pulse`, reads matching `/cir` and sends `/feedback`; node loss skips incident links, and eight consecutive fresh samples are needed before a recovered link participates again. Recalibrate all six links in an empty room after flashing; old background calibration is deliberately not reused.

Keep the repository private because credentials are embedded; unauthenticated ESP32 HTTP endpoints must stay on a trusted LAN, not exposed to the Internet. Vercel inference still requires Internet. Actual board compilation, CIR capture and physical power-cycle tests remain required.

## Serial diagnostics

Open Serial Monitor at 115200 baud, then reset the board. Boot prints GPIO settings, DW1000 ID (expected 0xDECA0130), OLED status, Wi-Fi SSID and dashboard. A rotating set of eight short nonblocking logs gives Wi-Fi, TX, RX, CIR, HTTP, position and system statistics approximately every 2 seconds. Counters accumulate since boot. A CIR age of -1 means no successful CIR yet. RSSI is Wi-Fi signal strength only (0 placeholder when disconnected); no UWB distance is fabricated. Position is received from browser feedback, not inferred by ESP32. Status 1=tracking, 2=degraded; 0=waiting, 3=calibrating, 4=no fresh data, 5=server error. Synthetic flag identifies synthetic weights. Without a controlling browser, zero TX/CIR is normal. `http://<node-ip>/health` is a read-only connectivity check.

All four credentials are configured directly, with no password printed to Serial. Keep ZIP and repository private.

## Coordinator scheduler
See ../DEMO_MULTIMODE_UPDATE.md. Passive Node 0 schedules all twelve directed slots; /scan and /batch are the new acquisition endpoints.

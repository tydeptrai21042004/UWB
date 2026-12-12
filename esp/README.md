# Four fixed ESP32–DW1000 sensing nodes

The four complete sketch folders contain the DW1000 0.9.0 source and Apache-2.0 license. No library downloader, Library Manager installation or Wi-Fi header is needed. The ESP32 board package from Espressif Systems is still required; it supplies Arduino, SPI, Wire, WiFi, WebServer and FreeRTOS. Open each sketch in Arduino IDE with its entire `src` folder and sibling `firmware.cpp` intact. The .ino is a thin entry sketch; the ordinary C++ translation unit avoids Arduino-generated prototypes. Select your actual board and port. Flash `anchor0`, `anchor1`, `anchor2` and `tag` to IDs 0,1,2,4. All four must be fixed in the room (no worn tag).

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

The examples use DW1000Ranging for active two-way range measurement. The production firmware instead retains raw DW1000 frame reception and CIR extraction for the original passive U-FusePF CNN. The OLED heartbeat and stale-state behaviour follow the examples. There is no Adafruit dependency. The radio services its IRQ from the main task to avoid SPI transactions in interrupt context; the receiver is explicitly rearmed after processing. This is a local modification of the bundled driver, not a hardware-validated guarantee.

## Connect

Wi-Fi P412 and https://uwb-phi.vercel.app are configured in each .ino as requested. Boot, read the assigned IP from OLED or Serial Monitor, connect a phone/PC to P412, open the Vercel site in a recent Chrome browser and enter four distinct private IPs. Allow local-network access. Only one controlling tab at a time. The read-only `/health` endpoint can be opened directly on the LAN. No device token. The browser controls `/pulse`, reads matching `/cir` and sends `/feedback`; node loss skips incident links, and eight consecutive fresh samples are needed before a recovered link participates again. Recalibrate all six links in an empty room after flashing; old background calibration is deliberately not reused.

Keep the repository private because credentials are embedded; unauthenticated ESP32 HTTP endpoints must stay on a trusted LAN, not exposed to the Internet. Vercel inference still requires Internet. Actual board compilation, CIR capture and physical power-cycle tests remain required.

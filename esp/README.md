> **v5.1 cloud mode (default firmware):** All four ESP32 boards connect independently to Vercel via HTTPS. See [cloud setup](../CLOUD_SETUP.md) for the private Blob store, credentials, surveyed geometry, deployment and flashing. The instructions below describe the retained legacy local UDP mode (`CLOUD_MODE 0`).

# ESP32 firmware — four independent Arduino sketches

| Board | Open in Arduino IDE | Node ID |
|---|---|---|
| Fixed or movable anchor 0 | `anchor0/anchor0.ino` | 0 |
| Fixed or movable anchor 1 | `anchor1/anchor1.ino` | 1 |
| Fixed or movable anchor 2 | `anchor2/anchor2.ino` | 2 |
| Carried mobile tag | `tag/tag.ino` | 4 |

Each board has ONE self-contained `.ino` file. No local `.h`, `.cpp`, PlatformIO configuration, or extra sketch files are required. The implementation is identical except for the node ID and file name. Do not combine the four sketches into one Arduino sketch folder.

## Arduino IDE setup

1. Install the ESP32 Arduino board package (the previous project targeted Arduino-ESP32 2.x via PlatformIO espressif32 6.9.0). Choose your actual ESP32 board, e.g. ESP32 Dev Module.
2. Install the [thotro Arduino DW1000 library](https://github.com/thotro/arduino-dw1000) using the ZIP library installer or the same working version used with your original firmware. The sketches also use the ESP32 core's SPI, Wire, WiFi, WiFiUDP and FreeRTOS libraries. Exact installed DW1000 revision and hardware compilation have not been verified here.
3. Open only the matching sketch. Near the top, edit `WIFI_SSID`, `WIFI_PASSWORD`, `SERVER_IP` (the local gateway computer's IPv4 address), and `ANTENNA_DELAY` (per-device calibration). Keep the unique `NODE_ID`. Default server UDP port is 9000; node port 9001.
4. Check DW1000 wiring: reset 25, IRQ 34, CS 27; SPI uses board defaults. OLED SDA 21, SCL 22; 128×64 SSD1306, address auto-detection 0x3C/0x3D. Confirm these match your board.
5. Verify then upload one board at a time. Open Serial Monitor at 115200. Start the Node gateway on the same Wi-Fi. Allow UDP 9000 inbound on the gateway host firewall.

## Operation

The gateway sends `P,sequence,destination` to the initiator. Four UWB frames implement the asymmetric double-sided ranging exchange. The responder reports a packed little-endian `RNG1` message (14 bytes: magic[4], uint32 sequence, uint8 tx, uint8 rx, float32 distance metres). This replaces the previous 216-byte dummy-CIR report for active tracking; the gateway accepts the previous format too. `HELLO,node[,session,sequence]` announces presence and acknowledges OLED feedback. The gateway sends `S,1,session,sequence,mode,frame,status,synthetic,x,y,q,links,uncertainty` to every registered device. The OLED displays the same computed tag location; it does not compute the position independently. The OLED task is separate from UWB processing. After 2.5 seconds without valid feedback, coordinates are hidden. A different gateway session is accepted after the old session times out.

Fixed anchors: the tag initiates the three tag-to-anchor links. In movable-anchor modes, the anchors also initiate the three inter-anchor links. Do not move the anchors in fixed mode; in two-fixed mode, nodes 0 and 1 stay fixed and node 2 stays on its configured side of their baseline. Keep tag and anchors at approximately the same height.

## Hardware commissioning (not yet performed in this environment)

- Verify each sketch compiles on your actual ESP32/DW1000 library version.
- Check OLED detection, Wi-Fi association and HELLO registration for all four boards.
- Check direct ranges at several known distances, antenna calibration, packet timing and slot guard time. The current slot is 60 ms and session timeout 45 ms; physical ranging timing must be measured. Increase the gateway slot duration if needed; firmware session timeout may also need adjustment.
- Verify all 3 or 6 links, compare coordinates with tape-measured ground truth, test tag/anchor movement and deliberate Wi-Fi interruption.
- Verify the OLED invalidates old coordinates on dropout and resumes after recovery.
- The UDP transport is intended for a trusted LAN; do not expose UDP 9000 to the public internet.

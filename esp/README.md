# Four fixed CIR sensing nodes

| Sketch | Node ID |
|---|---:|
| anchor0/anchor0.ino | 0 |
| anchor1/anchor1.ino | 1 |
| anchor2/anchor2.ino | 2 |
| tag/tag.ino | 4 |

All four are fixed anchors in the passive model, including the board formerly called tag. No person carries a device. Install Arduino ESP32 core and the thotro DW1000 library, open each sketch separately, edit WIFI_SSID, WIFI_PASSWORD and SERVER_IP, verify, then flash. Default pins: reset 25, IRQ 34, CS 27, OLED SDA 21/SCL 22. Confirm wiring, supply voltage, pin mapping and library compatibility for your hardware. Default gateway port 9000; device port 9001. Serial 115200. Keep the board IDs unique. Reserve the local gateway IP at the router. No WAN access needed.

The gateway sends P,sequence,destination to the transmitter; the receiver captures the DW1000 complex accumulator immediately after reception and transmits 128 first-path-aligned magnitude samples in a 524-byte CIR1 packet. HELLO registration every 500 ms and Wi-Fi reconnection are independent of the other nodes. No node is a master. A separate OLED task shows current coordinates only when gateway status and feedback freshness permit. The nominal slot is 120 ms (six slots = 720 ms before processing). Eight consecutive valid profiles are required after a link recovers. Background requires 30 consecutive profiles per link while the room is empty. These timings and the register-level CIR capture are initial engineering settings, not hardware-validated values.

Commissioning checklist: compile all sketches with the actual ESP32/DW1000 library; verify first-path index and accumulator read clock configuration against hardware; inspect actual CIR values; verify all six links, calibrate in an empty room, compare against surveyed ground truth, disconnect and reconnect each node's power independently, and verify OLED stale-state clearing. Do not expose the unauthenticated LAN protocol to the public Internet.

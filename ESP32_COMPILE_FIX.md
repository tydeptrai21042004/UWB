# ESP32 compilation compatibility patch

Copy the contents of this archive over the repository root. Each complete esp sketch folder includes the original DW1000 source and license. Keep the repository private: original configured Wi-Fi credentials are preserved inside firmware.cpp.

In Arduino IDE, install the Espressif ESP32 board package, select your actual ESP32 board (ESP32 Dev Module for a compatible generic classic ESP32), and open each matching .ino from its own folder. Verify before uploading. No separate DW1000 or OLED library is required.

Changes: ordinary C++ implementation in firmware.cpp; board library discovery includes in .ino; core headers before DW1000 headers; updated existing firmware host tests. Original SPI.usingInterrupt ESP32 guard is already present and preserved. No change to node IDs, algorithms, configuration, endpoints, or pin assignments.

Optional Arduino CLI verification from repo root (after installing the ESP32 board core):
```
arduino-cli compile --fqbn esp32:esp32:esp32 esp/anchor0
arduino-cli compile --fqbn esp32:esp32:esp32 esp/anchor1
arduino-cli compile --fqbn esp32:esp32:esp32 esp/anchor2
arduino-cli compile --fqbn esp32:esp32:esp32 esp/tag
```
Use the FQBN matching your real board if different. Host parser checks passed for all four nodes. Full target compilation not run: Arduino CLI/ESP32 toolchain absent and network download unavailable. The supplied error message is only the generic exit status; the actual original failure is unconfirmed. If Verify fails, copy the first error line and surrounding diagnostic text, not only the exit status.

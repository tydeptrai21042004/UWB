# ESP32 Wi-Fi and serial diagnostic update

Apply over the repository root, or extract and open each complete sketch folder directly in Arduino IDE. Includes the earlier compilation-structure patch, the four complete local DW1000 drivers, and the corresponding host tests. No external Arduino libraries beyond the Espressif ESP32 board package are needed.

- Wi-Fi SSID `1` and supplied password configured in all four firmware.cpp files. Password not printed. Keep archive and repository private.
- Serial Monitor 115200 baud. Reset each board to see boot diagnostics. Regular logs rotate every 250 ms (one full cycle approximately 2 seconds) and skip a slot when UART space is unavailable rather than blocking the radio loop.
- No changes to radio frames, CIR sampling, node IDs, GPIOs, OLED content, HTTP API, model weights or web frontend. New counters and hardware ID diagnostic only; existing radio callbacks remain flag-only.
- Use the dashboard https://uwb-phi.vercel.app on the same Wi-Fi, enter the four IPs, allow local network access and start the browser's measurement/calibration workflow. Radio TX/CIR counts may remain zero while no browser requests measurements. Position feedback depends on that browser workflow.
- Tests: `node --experimental-strip-types --test web/tests/firmware_host.test.ts` passed 3/3 using Node 22 and g++. The target ESP32 compilation and physical hardware operation are not verified because the ESP32 toolchain and hardware are not available in this environment. See ESP32_COMPILE_FIX.md for CLI commands.

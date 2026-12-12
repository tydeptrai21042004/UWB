# v6.2 test evidence

Executed in the development container with Node 22.16 and PyTorch.

- 12 random CIR/variance input profiles, three temporary checkpoint networks with controlled expert output bias. Maximum absolute PyTorch vs JavaScript errors: fused delay 9.4416461e-7 ns, scale 4.2076829e-6 ns, CIR/variance weights 2.7729951e-8. All within rtol 1e-5, atol 2e-6. This verifies numerical parity on the test inputs, not measured-data accuracy.
- Full JavaScript `handle()` with actual exported fixture weights: six-link normal update, every single-node outage (four cases), recovery to six links, duplicate-link rejection, one-link no-position. All passed. Six-link runtime approximately 113 ms in one local process; not a Vercel latency measurement.
- Node PF tests 2/2 passed (serialized state, all four outages). Firmware host checks 2/2 passed (source layout and C++ feedback parser); not Arduino compilation.
- Synthetic weights blocked by default and missing weights reported. Temporary test weights deleted. No deployment weights are included.
- Frontend JS syntax and local HTTP API startup checked. Actual Vercel deployment, browser-to-ESP permissions, full Arduino compilation, physical CIR acquisition/alignment, real power cycling, and measured tracking accuracy not verified. The implementation uses a browser controller and requires Internet for hosted inference; optional local Node.js mode is Internet-independent. No claim of real-time latency or accurate physical localization after outage.

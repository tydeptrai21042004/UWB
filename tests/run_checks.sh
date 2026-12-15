#!/usr/bin/env bash
# Run the software suites from the root of the repository. No dataset downloads.
set -euo pipefail
cd "$(dirname "$0")/.."
root="$PWD"
export PYTHONPATH="$root/python_training/reference/src:$root/python_training${PYTHONPATH:+:$PYTHONPATH}"
echo '=== Web tests (Node 22) ==='
(cd web && npm test)
echo '=== Training, ESP host and export checks ==='
python -m pytest -q python_training esp/tests/test_mode_host.py esp/tests/test_active_reference_host.py tests/test_standalone.py
echo '=== Python passive server (separate process to avoid module name collision) ==='
PYTHONPATH="$root/python_training/reference/src" python -m pytest -q web/tests/test_passive.py
if [[ "${COMPILE_ESP:-0}" == 1 ]]; then
  : "${ESP_FQBN:?Set ESP_FQBN to the actual installed board identifier}"
  command -v arduino-cli >/dev/null
  for board in anchor0 anchor1 anchor2 tag; do
    echo "=== Arduino compile: $board ==="
    arduino-cli compile --fqbn "$ESP_FQBN" "$root/esp/$board"
  done
else
  echo 'SKIPPED: Arduino board compilation (set COMPILE_ESP=1 and ESP_FQBN)'
fi
echo 'Software checks passed. Live RF, browser rendering and measured dataset training remain separate tests.'

"""Explicit subprocess tests: legacy scripts execute assertions at module import."""
import os
from pathlib import Path
import subprocess
import sys
import pytest
ROOT=Path(__file__).resolve().parents[1]
@pytest.mark.parametrize('script', ['esp/tests/test_motion_sensing_host.py','esp/tests/test_passive_radio_host.py','python_training/test_js_export.py','python_training/test_active_residual_export.py'])
def test_standalone(script):
    env=dict(os.environ,PYTHONPATH=os.pathsep.join([str(ROOT/'python_training/reference/src'),str(ROOT/'python_training'),os.environ.get('PYTHONPATH','')]))
    subprocess.run([sys.executable,str(ROOT/script)],cwd=ROOT,env=env,check=True,timeout=180)

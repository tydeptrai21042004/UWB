"""Small MAT fixtures exercise the converter; not experimental data."""
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.io import savemat, loadmat

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/convert_original_matlab_data.py'


def test_conversion(tmp_path):
    links = ('01', '02', '04', '12', '14', '24')
    t = np.arange(8, dtype=float)
    grid = np.arange(5, dtype=float)
    bg = {'re_SampTime': grid}
    dyn = {}
    anchors = np.arange(12).reshape(4, 3)
    for i, link in enumerate(links):
        time = t + i * .01
        dyn['Dyn_re_tUWB'+link] = time
        dyn['Dyn_re_CIR'+link] = np.full((5, 8), 3+4j)
        dyn['Dyn_re_CIR_VAR'+link] = np.full((8, 5), 2.)
        dyn['Dyn_re_MU'+link] = np.column_stack((time, time*2, time*0))
        dyn['Dyn_real_ToF'+link] = time + 10
        bg['Bg_re_CIR'+link] = np.full(5, 3+4j)
        bg['Bg_re_CIR_VAR'+link] = np.full(5, 2.)
        bg['ToF_TRx'+link] = 5.
    for name, data in [('bg', bg), ('dyn', dyn), ('anchors', {'AnchorPos': anchors})]:
        savemat(tmp_path / (name+'.mat'), data, do_compression=True)
    out = tmp_path / 'out.mat'
    subprocess.run([sys.executable, str(SCRIPT), '--background', str(tmp_path/'bg.mat'), '--dynamic', str(tmp_path/'dyn.mat'), '--anchors', str(tmp_path/'anchors.mat'), '--output', str(out)], check=True)
    data = loadmat(out, squeeze_me=True)
    np.testing.assert_array_equal(data['anchors'], anchors[:, :2])
    assert data['cir_dynamic'].shape == (7, 6, 5)
    np.testing.assert_allclose(data['cir_dynamic'], 5)
    np.testing.assert_allclose(data['cir_background'], 5)
    np.testing.assert_allclose(data['var_dynamic'], 2)
    np.testing.assert_allclose(data['trajectory_xy'][:, 0], data['time_s'])
    assert data['time_s'][-1] <= t[-1]
    np.testing.assert_allclose(data['tof_total_ns'][:, 0], data['time_s']+10)

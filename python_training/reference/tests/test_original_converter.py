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



def test_official_measured_schema(tmp_path):
    # Exact variable names and profile width from the real MAT metadata.
    # Reduced time counts keep this regression test fast; no measured values.
    links = ('01', '02', '04', '12', '14', '24')
    grid = np.linspace(0., 50., 500).reshape(1, -1)
    bg, dyn = {}, {'re_SampTime': grid}
    anchors = np.array([[0., 0., 1.], [5., 0., 1.],
                        [0., 5., 1.], [5., 5., 1.]])
    counts = (17, 18, 15, 19, 16, 20)
    for i, (link, count) in enumerate(zip(links, counts)):
        time = np.arange(count, dtype=float) * .1 + i * .001
        dyn['Dyn_re_tUWB'+link] = time[:, None]
        dyn['Dyn_re_CIR'+link] = np.broadcast_to(grid + i + 1, (count, 500)).copy()
        dyn['Dyn_var_CIR'+link] = np.broadcast_to(grid + 100 + i, (count, 500)).copy()
        dyn['Dyn_re_MU'+link] = np.column_stack((time, time*2, np.ones(count)))
        dyn['Dyn_real_ToF'+link] = (time + 10 + i)[:, None]
        bg['Bg_re_CIR'+link] = grid + 2 + i
        bg['Bg_var_CIR'+link] = grid + 200 + i
        bg['ToF_TRx'+link] = 5. + i
    for name, data in [('bg', bg), ('dyn', dyn), ('anchors', {'AnchorPos': anchors})]:
        savemat(tmp_path / (name+'.mat'), data, do_compression=True)
    out = tmp_path / 'out.mat'
    subprocess.run([sys.executable, str(SCRIPT), '--background', str(tmp_path/'bg.mat'), '--dynamic', str(tmp_path/'dyn.mat'), '--anchors', str(tmp_path/'anchors.mat'), '--output', str(out)], check=True)
    data = loadmat(out, squeeze_me=True)
    t = data['time_s']
    assert len(t) >= 3
    assert data['cir_dynamic'].shape == (len(t), 6, 500)
    assert data['var_dynamic'].shape == (len(t), 6, 500)
    np.testing.assert_array_equal(data['anchors'], anchors[:, :2])
    np.testing.assert_allclose(data['delay_grid_ns'], grid.ravel())
    for i in range(6):
        np.testing.assert_allclose(data['cir_dynamic'][:, i], np.broadcast_to(grid + i + 1, (len(t), 500)), rtol=1e-6)
        np.testing.assert_allclose(data['var_dynamic'][:, i], np.broadcast_to(grid + 100 + i, (len(t), 500)), rtol=1e-6)
        np.testing.assert_allclose(data['var_background'][i], (grid + 200 + i).ravel(), rtol=1e-6)
        np.testing.assert_allclose(data['tof_total_ns'][:, i], t+10+i)
    np.testing.assert_allclose(data['trajectory_xy'][:, 0], t, rtol=1e-6)

import numpy as np
from types import SimpleNamespace
from uwb_tracking.classical_eth import residual_peak
from uwb_tracking.experiments import measured_case_split

def test_residual_peak_masks_absent_evidence():
    bg=np.array([[1.,2.,3.]])
    dyn=np.array([[[1.,5.,3.]],[[1.,2.,3.]]])
    pred=residual_peak(dyn,bg,np.array([0.,1.,2.]))
    assert pred[0,0]==1 and np.isnan(pred[1,0])

def test_author_time_partitions_are_disjoint():
    d=SimpleNamespace(description='Converted from the official UWB',time_s=np.array([0.,30.,47.6,50.,70.,73.8,80.,100.]),num_time=8)
    for c in (1,2,3):
        a,b=measured_case_split(d,c)
        assert len(a) and len(b) and not np.intersect1d(a,b).size
    assert list(measured_case_split(d,2)[1])==[3,4]

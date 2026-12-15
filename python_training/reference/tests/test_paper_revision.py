import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from prepare_bristol_measured import convert, CAPS, PAIRS, GRID
from prepare_eth_measured import CAPS as ETH_CAPS
from uwb_tracking.paper_baselines import REGISTRY, MAIN, cir_em
from uwb_tracking.data import subset_observations
from uwb_tracking.config import ExperimentConfig
from uwb_tracking.experiments import measured_data

def test_paper_registry_and_budget():
    assert len(MAIN)==4 and len(REGISTRY)==3
    assert len({r['doi'] for r in REGISTRY.values()})==3
    assert sum(CAPS.values())+sum(ETH_CAPS.values())==615_000_000

def test_bristol_converter_and_cirem(tmp_path):
    # Synthetic CSV only for the converter unit test. Never included in paper data.
    def fixture(n,dynamic):
        rows=[]
        for sec in range(n):
            for i,j in PAIRS:
                for repeat in range(5):
                    row=dict(timestamp=1700000000000+sec*1000+repeat*10,FP_index=750.25,rxPreamCount=100,Tx_ID=i,Rx_ID=j)
                    row.update({f'CIR{k}':f'{(10 if k==12 and dynamic else 1)+repeat*.1}+0i' for k in range(1,51)})
                    if dynamic:row.update(GT_X_coord=5.5+sec*.001,GT_Y_coord=2.)
                    rows.append(row)
        return pd.DataFrame(rows)
    bg=tmp_path/'bg.csv';dy=tmp_path/'dy.csv';fixture(8,False).to_csv(bg,index=False);fixture(100,True).to_csv(dy,index=False)
    data,audit=convert(bg,dy)
    assert measured_data(data) and data.num_time==98 and data.num_links==21
    assert data.cir_dynamic.shape==(98,21,len(GRID)) and audit['retained_windows']==98
    obs=subset_observations(data,np.arange(3));cfg=ExperimentConfig();cfg.particle_filter.bounds_xy=[[2,11],[0,4]]
    xy,valid=cir_em(data,obs,cfg);assert xy.shape==(3,2) and valid.all() and np.isfinite(xy).all()
    with pytest.raises(ValueError,match='complete measured'):convert(bg,_short(tmp_path,fixture))
def _short(tmp,fixture):
    p=tmp/'short.csv';fixture(5,True).to_csv(p,index=False);return p

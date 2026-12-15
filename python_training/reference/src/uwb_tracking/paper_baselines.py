"""One DOI per main comparator. CIR-EM uses inverse ellipse interpolation on a grid.
All methods are common-input Python adaptations, not certified original reproductions.
"""
import time
import numpy as np
from .metrics import tracking_metrics
from .classical_eth import NAME as LEDERGERBER
LI='Official Variance-CNN + repository PF'
CIREM='Ninnemann 2021 (adapted CIR-EM)'
OURS='U-FusePF proposed'
REGISTRY={LEDERGERBER:{'doi':'10.3390/s20061599','method':'variance threshold + independent PF','fidelity':'windowed variance and planar Gaussian PF adaptation'},CIREM:{'doi':'10.3390/s21072383','method':'CIR environmental mapping','fidelity':'background-subtracted amplitude, inverse ellipse interpolation on planar grid'},LI:{'doi':'10.1109/LAWP.2022.3141869','method':'variance CNN + repository PF','fidelity':'Python common-input reproduction; original MATLAB parity unverified'}}
MAIN=(*REGISTRY,OURS)

def cir_em(data,obs,cfg):
    bounds=np.asarray(cfg.particle_filter.bounds_xy)
    axes=[np.linspace(a,b,max(2,int(np.ceil((b-a)/.10))+1)) for a,b in bounds]
    grid=np.stack(np.meshgrid(*axes,indexing='ij'),-1).reshape(-1,2)
    delay=np.stack([(np.linalg.norm(grid-data.anchors[i],axis=1)+np.linalg.norm(grid-data.anchors[j],axis=1))/cfg.c_m_per_ns-data.tof_los_ns[k] for k,(i,j) in enumerate(data.link_pairs)])
    # Inverse-map all indirect path amplitudes to their ellipse family. Static
    # clutter subtraction is a documented adaptation for furnished rooms.
    samples=np.maximum(obs.cir_dynamic-data.cir_background[None],0)
    samples[...,0]=0
    xy=[]; supported=[]
    for frame in samples:
        heat=np.mean([np.interp(delay[k],data.delay_grid_ns,frame[k],left=0,right=0) for k in range(data.num_links)],axis=0)
        supported.append(bool(heat.max()>0))
        xy.append(grid[np.argmax(heat)] if supported[-1] else (xy[-1] if xy else grid.mean(0)))
    return np.asarray(xy),np.asarray(supported)

def evaluate_cirem(data,obs,case,seed,scenario,cfg):
    start=time.perf_counter();xy,supported=cir_em(data,obs,cfg);ms=1000*(time.perf_counter()-start)/len(xy)
    row=dict(case=case,seed=seed,scenario=scenario,method=CIREM,severity=1.,false_peak_correlation=0.,parameters=0,training_seconds=0.,validation_mae_ns=np.nan,inference_ms_per_link=np.nan,pf_ms_per_update=0.,total_ms_per_update=ms,resample_count=0,confidence_ece=np.nan,confidence_brier=np.nan,corruption_auroc=np.nan,corruption_auprc=np.nan,tof_detection_coverage=np.nan,tracking_evidence_coverage=float(supported.mean()),tof_mae_ns=np.nan,tof_rmse_ns=np.nan,tof_median_ae_ns=np.nan,tof_p90_ae_ns=np.nan,**tracking_metrics(xy,obs.true_xy))
    return row,xy

"""Ledergerber/D'Andrea (Sensors 2020) inspired threshold + PF adaptation.
Not a bitwise port of the original recursive spline/variance estimator.
Uses the same windowed magnitude variance supplied to the CNNs.
"""
import time
import numpy as np
from scipy.special import logsumexp
from .metrics import tof_metrics,tracking_metrics

NAME='Ledergerber 2020 (adapted variance threshold + PF)'

def threshold_delay(var, bg, grid, beta=1.3, nseg=5):
    positive=var>beta*np.maximum(bg[None,:,:],1e-10)
    segments=np.lib.stride_tricks.sliding_window_view(positive,nseg,axis=-1).all(-1)
    present=segments.any(-1)
    return np.where(present,grid[segments.argmax(-1)],np.nan)

def evaluate_classical(data,obs,case_id,seed,scenario,cfg):
    start=time.perf_counter()
    pred=threshold_delay(obs.var_dynamic,data.var_background,data.delay_grid_ns)
    delay_ms=1000*(time.perf_counter()-start)/pred.size
    valid=np.isfinite(pred); total=pred+data.tof_los_ns[None,:]
    rng=np.random.default_rng(seed+case_id+500)
    n=200; bounds=np.array(cfg.particle_filter.bounds_xy)
    particles=rng.uniform(bounds[:,0],bounds[:,1],size=(n,2))
    xy=np.empty_like(obs.true_xy); start=time.perf_counter()
    for k in range(len(xy)):
        dt=cfg.dt_s if k==0 else max(obs.time_s[k]-obs.time_s[k-1],1e-4)
        particles+=10*dt*rng.normal(size=particles.shape)
        particles=np.clip(particles,bounds[:,0],bounds[:,1])
        logw=np.zeros(n)
        for l,(i,j) in enumerate(data.link_pairs):
            if not valid[k,l]: continue
            expected=(np.linalg.norm(particles-data.anchors[i],axis=1)+np.linalg.norm(particles-data.anchors[j],axis=1))/cfg.c_m_per_ns
            # 1 ns Gaussian scale: explicit adaptation of paper gamma setting.
            logw-=.5*(total[k,l]-expected)**2
        w=np.exp(logw-logsumexp(logw));xy[k]=w@particles
        particles=particles[rng.choice(n,size=n,p=w,replace=True)]
    pf_ms=1000*(time.perf_counter()-start)/len(xy)
    true=obs.true_tof_ns-data.tof_los_ns[None,:]
    if data.description.startswith("Converted from the official"):true=np.abs(true)
    tm=tof_metrics(pred[valid],true[valid]) if valid.any() else {k:float('nan') for k in ('tof_mae_ns','tof_rmse_ns','tof_median_ae_ns','tof_p90_ae_ns')}
    row=dict(case=case_id,seed=seed,scenario=scenario,method=NAME,severity=1.,false_peak_correlation=0.,parameters=0,validation_mae_ns=float('nan'),training_seconds=0.,inference_ms_per_link=delay_ms,pf_ms_per_update=pf_ms,total_ms_per_update=delay_ms*data.num_links+pf_ms,resample_count=len(xy),confidence_ece=float('nan'),confidence_brier=float('nan'),corruption_auroc=float('nan'),corruption_auprc=float('nan'),tof_detection_coverage=float(valid.mean()),**tm,**tracking_metrics(xy,obs.true_xy))
    return row,xy


PEAK_NAMES={'cir':'CIR residual peak + PF (classical control)', 'var':'Variance residual peak + PF (classical control)'}

def residual_peak(dynamic,background,grid):
    """Largest positive background-subtracted peak; mask absent evidence."""
    residual=np.asarray(dynamic,dtype=float)-np.asarray(background,dtype=float)[None,:,:]
    positive=np.maximum(residual,0.)
    peak=positive.max(-1)
    return np.where(peak>0,grid[positive.argmax(-1)],np.nan)

def evaluate_residual_peak(data,obs,case_id,seed,scenario,cfg,kind):
    from .tracking import run_particle_filter
    start=time.perf_counter()
    dyn,bg=(obs.cir_dynamic,data.cir_background) if kind=='cir' else (obs.var_dynamic,data.var_background)
    pred=residual_peak(dyn,bg,data.delay_grid_ns)
    delay_ms=1000*(time.perf_counter()-start)/pred.size
    valid=np.isfinite(pred);total=pred+data.tof_los_ns[None,:]
    trajectory,diag=run_particle_filter(total,np.ones_like(total),data,obs.time_s,cfg.particle_filter,seed=seed+500+case_id,adaptive=False,global_scale_ns=1.,c_m_per_ns=cfg.c_m_per_ns,link_quality=valid.astype(float))
    true=obs.true_tof_ns-data.tof_los_ns[None,:]
    if data.description.startswith("Converted from the official"):true=np.abs(true)
    tm=tof_metrics(pred[valid],true[valid]) if valid.any() else {k:float('nan') for k in ('tof_mae_ns','tof_rmse_ns','tof_median_ae_ns','tof_p90_ae_ns')}
    row=dict(case=case_id,seed=seed,scenario=scenario,method=PEAK_NAMES[kind],severity=1.,false_peak_correlation=0.,parameters=0,validation_mae_ns=float('nan'),training_seconds=0.,inference_ms_per_link=delay_ms,pf_ms_per_update=diag.runtime_ms_per_update,total_ms_per_update=delay_ms*data.num_links+diag.runtime_ms_per_update,resample_count=diag.resample_count,confidence_ece=float('nan'),confidence_brier=float('nan'),corruption_auroc=float('nan'),corruption_auprc=float('nan'),tof_detection_coverage=float(valid.mean()),**tm,**tracking_metrics(trajectory,obs.true_xy))
    return row,trajectory

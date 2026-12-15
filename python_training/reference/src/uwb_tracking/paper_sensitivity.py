"""Preregistered, inference-only component and one-factor sensitivity evaluation.
All predictions are from the existing training split; no test-driven tuning.
"""
from dataclasses import replace
import numpy as np
import pandas as pd
from .metrics import tracking_metrics, tof_metrics
from .tracking import run_particle_filter

ABLATIONS = ('full','cir_only','variance_only','equal_fusion','global_prior_only',
             'local_gate_only','fixed_uncertainty','no_adaptive_pf')

def sensitivity_plan(pf):
    yield 'reference', 'default', pf, .25
    for field,values in [('num_particles',(100,400,800)),('student_nu',(2.,8.)),
                         ('outlier_prior',(.01,.10)),('resample_fraction',(.3,.8))]:
        for value in values:
            yield field, str(value), replace(pf, **{field:value}), .25
    for value in (0.,.5):
        yield 'disagreement_factor',str(value),pf,value

def fusion(cir,var,local_cir,local_var,prior_cir,prior_var,mode):
    if mode=='cir_only': return cir
    if mode=='variance_only': return var
    if mode=='equal_fusion': return (cir+var)/2
    if mode=='global_prior_only': a,b=prior_cir,prior_var
    elif mode=='local_gate_only': a,b=local_cir,local_var
    else: a,b=local_cir*prior_cir,local_var*prior_var
    return (a*cir+b*var)/np.maximum(a+b,1e-8)

def evaluate_extensions(*,data,obs,cfg,case,seed,cir,var,local_cir,local_var,
                        prior_cir,prior_var,local_scale,cir_scale,var_scale,global_scale):
    """Identical test frames/PF seed; modality-only variants retain own scale."""
    n,l=len(obs.time_s),data.num_links
    shape=lambda x: np.asarray(x).reshape(n,l)
    cir,var,local_cir,local_var,local_scale,cir_scale,var_scale=map(shape,(cir,var,local_cir,local_var,local_scale,cir_scale,var_scale))
    full=fusion(cir,var,local_cir,local_var,prior_cir,prior_var,'full')
    true=data.tof_los_ns[None,:]
    target=np.asarray(obs.true_tof_ns)-true
    def evaluate(group,variant,mean,scale,pf,adaptive,factor,**extra):
        xy,diag=run_particle_filter(mean+true,scale,data,obs.time_s,pf,seed=seed+700+case,adaptive=adaptive,global_scale_ns=global_scale,c_m_per_ns=cfg.c_m_per_ns)
        return dict(group=group,variant=variant,case=case,seed=seed,num_particles=pf.num_particles,student_nu=pf.student_nu,outlier_prior=pf.outlier_prior,resample_fraction=pf.resample_fraction,disagreement_factor=factor,adaptive=adaptive,pf_ms_per_update=diag.runtime_ms_per_update,resample_count=diag.resample_count,**extra,**tracking_metrics(xy,obs.true_xy),**tof_metrics(mean,target))
    rows=[]
    scale=np.sqrt(local_scale**2+(.25*(cir-var))**2)
    for mode in ABLATIONS:
        mean=fusion(cir,var,local_cir,local_var,prior_cir,prior_var,mode)
        uncertainty=cir_scale if mode=='cir_only' else var_scale if mode=='variance_only' else np.full_like(scale,global_scale) if mode=='fixed_uncertainty' else scale
        rows.append(evaluate('ablation',mode,mean,uncertainty,cfg.particle_filter,mode!='no_adaptive_pf',.25))
    for field,value,pf,factor in sensitivity_plan(cfg.particle_filter):
        if field=='reference': row={**rows[0],'group':'sensitivity','variant':'reference:default','parameter':field,'value':value}
        else: row=evaluate('sensitivity',f'{field}:{value}',full,np.sqrt(local_scale**2+(factor*(cir-var))**2),pf,True,factor,parameter=field,value=value)
        rows.append(row)
    return pd.DataFrame(rows)

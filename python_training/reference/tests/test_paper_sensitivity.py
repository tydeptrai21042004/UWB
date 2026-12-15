from types import SimpleNamespace
import numpy as np
from uwb_tracking.config import ExperimentConfig
from uwb_tracking.paper_sensitivity import ABLATIONS, sensitivity_plan, fusion, evaluate_extensions

def test_plan_one_factor():
    cfg=ExperimentConfig();cfg.particle_filter.num_particles=200
    plan=list(sensitivity_plan(cfg.particle_filter));assert len(plan)==12
    for field,_,pf,factor in plan:
        changes=[k for k,v in vars(pf).items() if v!=getattr(cfg.particle_filter,k)]
        assert changes==([field] if field not in ('reference','disagreement_factor') else [])
        assert factor==.25 or field=='disagreement_factor'

def test_fusion_component_switches():
    a=np.array([1.]);b=np.array([3.]);g=np.array([.75]);h=1-g
    assert fusion(a,b,g,h,2.,1.,'cir_only')==1
    assert fusion(a,b,g,h,2.,1.,'variance_only')==3
    assert fusion(a,b,g,h,2.,1.,'equal_fusion')==2
    assert np.allclose(fusion(a,b,g,h,2.,1.,'full'),1.2857142857)

def test_extensions_end_to_end_small_fixture():
    cfg=ExperimentConfig();cfg.particle_filter.num_particles=200
    anchors=np.array([[0,0],[3,0],[0,3],[3,3]],float);pairs=np.array([[0,1],[0,2],[1,3]])
    los=np.linalg.norm(anchors[pairs[:,0]]-anchors[pairs[:,1]],axis=1)/cfg.c_m_per_ns
    xy=np.array([[1.,1.],[1.1,1.],[1.2,1.]])
    true=np.stack([(np.linalg.norm(xy-anchors[i],axis=1)+np.linalg.norm(xy-anchors[j],axis=1))/cfg.c_m_per_ns for i,j in pairs],axis=1)
    data=SimpleNamespace(num_links=3,anchors=anchors,link_pairs=pairs,tof_los_ns=los)
    obs=SimpleNamespace(time_s=np.arange(3)*.1,true_xy=xy,true_tof_ns=true)
    a=(true-los).ravel();ones=np.ones_like(a)
    df=evaluate_extensions(data=data,obs=obs,cfg=cfg,case=1,seed=11,cir=a,var=a+.1,local_cir=ones*.5,local_var=ones*.5,prior_cir=1,prior_var=2,local_scale=ones,cir_scale=ones,var_scale=ones,global_scale=1.)
    assert len(df)==20 and set(df[df.group=='ablation'].variant)==set(ABLATIONS)
    assert np.isfinite(df.tracking_rmse_cm).all()
    assert df[df.variant=='full'].tracking_rmse_cm.iloc[0]==df[df.variant=='reference:default'].tracking_rmse_cm.iloc[0]

#!/usr/bin/env python3
"""Download the authors' processed measurements, convert and retrain passive methods.

Li et al., IEEE AWPL 2022, DOI 10.1109/LAWP.2022.3141869.
Underlying experiment: Ledergerber & D'Andrea, Sensors 2020, DOI 10.3390/s20061599.
This is a second preprocessing path for the same underlying ETH experiment,
not a second independent physical dataset. No synthetic data or pretrained weights.
"""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path
from scipy.io import whosmat
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from uwb_tracking.config import ExperimentConfig
from uwb_tracking.data import load_uwb_mat, geometry_tof
import numpy as np
from uwb_tracking.experiments import run_benchmark
FILE_ID='1jo-PErF5nnqWJ8UUdzZv_OpWcDMesgxB'

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def validate_dynamic(p):
    names={n for n,_,_ in whosmat(p)}
    required={f'Dyn_re_{kind}{link}' for kind in ('CIR','tUWB','MU') for link in ('01','02','04','12','14','24')}
    if not required<=names:raise ValueError(f'Missing author MAT variables: {sorted(required-names)}')

def main():
    p=argparse.ArgumentParser();p.add_argument('--cache',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--dynamic',type=Path);p.add_argument('--epochs',type=int,default=50);p.add_argument('--batch-size',type=int,default=128);p.add_argument('--cases',type=int,nargs='+',default=[1,2,3]);p.add_argument('--seeds',type=int,nargs='+',default=[11,22,33]);p.add_argument('--repository-protocol',action='store_true');p.add_argument('--prepare-only',action='store_true');a=p.parse_args()
    if a.epochs<1 or a.batch_size<1 or not set(a.cases)<={1,2,3}:p.error('Invalid settings')
    cache=a.cache.resolve();out=a.output.resolve();cache.mkdir(parents=True,exist_ok=True);out.mkdir(parents=True,exist_ok=True)
    bg=ROOT/'data/li2022/Bg_CIR_VAR.mat';anchors=ROOT/'data/li2022/AnchorPos.mat'
    dyn=a.dynamic.resolve() if a.dynamic else cache/'Dyn_CIR_VAR.mat'
    if not dyn.is_file():
        if a.dynamic:p.error('Explicit dynamic file does not exist')
        import gdown
        tmp=cache/'Dyn_CIR_VAR.download.mat'
        tmp.unlink(missing_ok=True)
        try:
            result=gdown.download(id=FILE_ID,output=str(tmp),quiet=False)
            if not result:raise RuntimeError('Author Google Drive download unavailable; retry or provide --dynamic')
            validate_dynamic(tmp);tmp.replace(dyn)
        finally:tmp.unlink(missing_ok=True)
    validate_dynamic(dyn)
    raw=[bg,anchors,dyn]
    audit={'source':'Li 2022 author-processed ETH measurements','dynamic_url':'https://drive.google.com/file/d/'+FILE_ID+'/view','independent_from_eth_raw':False,'files':{f.name:{'bytes':f.stat().st_size,'sha256':sha(f)} for f in raw},'synthetic':False,'pretrained':False,'protocol':'repository-style common timeline' if a.repository_protocol else 'time-separated validation common timeline'}
    data=cache/'li2022_standard.mat'
    # Reconvert if any raw file changed. Never silently reuse stale derived data.
    marker=cache/'conversion_audit.json'
    old=json.loads(marker.read_text()) if marker.exists() else {}
    if not data.exists() or old.get('files')!=audit['files']:
        subprocess.run([sys.executable,str(ROOT/'scripts/convert_original_matlab_data.py'),'--background',str(bg),'--dynamic',str(dyn),'--anchors',str(anchors),'--output',str(data)],check=True)
        marker.write_text(json.dumps(audit,indent=2))
    d=load_uwb_mat(data)
    if not d.description.startswith('Converted from the official'):raise ValueError('Unexpected dataset provenance')
    audit.update(frames=d.num_time,links=d.num_links,delay_bins=len(d.delay_grid_ns), projected_2d_tof_label_rmse_ns=float(np.sqrt(np.mean((geometry_tof(d.trajectory_xy,d.anchors,d.link_pairs)-d.tof_total_ns)**2))))
    (out/'dataset_audit.json').write_text(json.dumps(audit,indent=2))
    print('Measured frames:',d.num_time,'links:',d.num_links,flush=True)
    if a.prepare_only:return
    cfg=ExperimentConfig(data_path=str(data),output_dir=str(out),cases=a.cases,seeds=a.seeds,scenarios=['los'])
    cfg.model.epochs=a.epochs;cfg.model.batch_size=a.batch_size;cfg.model.augmentation_probability=0.;cfg.model.optimizer='adam';cfg.model.weight_decay=0.;cfg.model.early_stopping=False
    cfg.model.restore_best=not a.repository_protocol
    if a.repository_protocol:
        cfg.model.paper_batch_fraction=.10;cfg.model.paper_indexing_mode='repository';cfg.model.paper_validation_mode='sample'
    cfg.particle_filter.num_particles=200
    results,summary=run_benchmark(cfg)
    if len(results)!=4*len(a.cases)*len(a.seeds):raise RuntimeError('Unexpected benchmark row count')
    print(summary[['method','tracking_rmse_cm_mean','tracking_mae_cm_mean']].to_string(index=False))

if __name__=='__main__':main()

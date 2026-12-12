"""Run all paper-derived methods on the same real ETH dataset, without simulation."""
import argparse, subprocess, sys, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from uwb_tracking.config import ExperimentConfig
from uwb_tracking.data import load_uwb_mat
from uwb_tracking.experiments import run_benchmark

def main():
    p=argparse.ArgumentParser();p.add_argument('--cache',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--epochs',type=int,default=50);p.add_argument('--batch-size',type=int,default=128);p.add_argument('--cases',type=int,nargs='+',default=[1,2,3]);p.add_argument('--seeds',type=int,nargs='+',default=[11,22,33]);p.add_argument('--window',type=float,default=.1);p.add_argument('--min-packets',type=int,default=5);p.add_argument('--prepare-only',action='store_true');p.add_argument('--export-js',action='store_true');p.add_argument('--export-replay',action='store_true');a=p.parse_args()
    if a.epochs<1 or a.batch_size<1 or not set(a.cases)<={1,2,3}:p.error('Invalid training settings')
    a.cache=a.cache.resolve();a.output=a.output.resolve();a.output.mkdir(parents=True,exist_ok=True)
    data=a.cache/'eth_measured.mat'
    subprocess.run([sys.executable,str(ROOT/'scripts/prepare_eth_measured.py'),'--cache',str(a.cache),'--output',str(data),'--window',str(a.window),'--min-packets',str(a.min_packets)],check=True)
    d=load_uwb_mat(data)
    if not d.description.startswith('ETH Zurich measured'):raise ValueError('Not the ETH measured dataset')
    print('Measured frames:',d.num_time,'links:',d.num_links,flush=True)
    if a.prepare_only:return
    cfg=ExperimentConfig(data_path=str(data),output_dir=str(a.output),cases=a.cases,seeds=a.seeds,scenarios=['los'],dt_s=a.window)
    cfg.model.epochs=a.epochs;cfg.model.batch_size=a.batch_size;cfg.model.paper_batch_fraction=None;cfg.model.augmentation_probability=0.;cfg.model.paper_validation_mode='time';cfg.model.paper_indexing_mode='corrected';cfg.model.optimizer='adam';cfg.model.weight_decay=0.;cfg.model.early_stopping=False;cfg.model.restore_best=True
    cfg.particle_filter.num_particles=200
    (a.output/'dataset_audit.json').write_text(data.with_suffix('.json').read_text())
    results,summary=run_benchmark(cfg)
    print(summary[['method','tracking_rmse_cm_mean','tracking_mae_cm_mean']].to_string(index=False))
    if a.export_js:
        ckpt=a.output/'checkpoints'/f'case{a.cases[0]}_seed{a.seeds[0]}'
        subprocess.run([sys.executable,str(ROOT.parent/'export_js.py'),str(ckpt),'--provenance','measured','--indexing','corrected','--output',str(a.output/'web_weights')],check=True)
        print('Research weights exported; live device preprocessing compatibility must be validated before deployment.')
    if a.export_replay:
        subprocess.run([sys.executable,str(ROOT/'scripts/export_replay.py'),'--data',str(data),'--case',str(a.cases[0]),'--output',str(a.output/'measured_replay.json')],check=True)

if __name__=='__main__':main()

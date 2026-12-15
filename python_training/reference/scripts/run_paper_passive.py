"""Two independent measured datasets; 615 MB maximum raw bytes; no pretrained weights."""
import argparse, json, subprocess, sys
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from uwb_tracking.config import ExperimentConfig
from uwb_tracking.data import load_uwb_mat
from uwb_tracking.experiments import run_benchmark
from uwb_tracking.paper_baselines import MAIN, REGISTRY
from prepare_eth_measured import CAPS as ETH_CAPS
from prepare_bristol_measured import CAPS as BRISTOL_CAPS

def main():
    p=argparse.ArgumentParser();p.add_argument('--cache',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--epochs',type=int,default=50);p.add_argument('--batch-size',type=int,default=128);p.add_argument('--cases',nargs='+',type=int,default=[1,2,3]);p.add_argument('--seeds',nargs='+',type=int,default=[11,22,33]);p.add_argument('--prepare-only',action='store_true');a=p.parse_args()
    if a.epochs<1 or a.batch_size<1 or not set(a.cases)<={1,2,3} or len(set(a.cases))!=len(a.cases) or len(set(a.seeds))!=len(a.seeds):p.error('Invalid run parameters')
    assert sum(ETH_CAPS.values())+sum(BRISTOL_CAPS.values())<1_000_000_000
    a.cache=a.cache.resolve();a.output=a.output.resolve();a.output.mkdir(parents=True,exist_ok=True)
    results=[];audit={};prepared=[]
    for j,(name,script,dt) in enumerate([('eth','prepare_eth_measured.py',.1),('bristol','prepare_bristol_measured.py',1.)],1):
        print(f'[{j}/2] START {name}',flush=True);cache=a.cache/name;data=cache/'measured.mat';out=a.output/name;out.mkdir(parents=True,exist_ok=True)
        subprocess.run([sys.executable,'-u',str(ROOT/'scripts'/script),'--cache',str(cache),'--output',str(data)],check=True)
        d=load_uwb_mat(data);assert d.description.startswith(('ETH Zurich measured' if name=='eth' else 'Bristol measured'))
        audit[name]=json.loads(data.with_suffix('.json').read_text());(out/'dataset_audit.json').write_text(json.dumps(audit[name],indent=2))
        sizes=sum(f.stat().st_size for f in a.cache.rglob('*') if f.is_file());
        if sizes>1_000_000_000:raise RuntimeError(f'Raw + converted cache exceeds 1 GB: {sizes} bytes')
        prepared.append((name,data,out,dt))
        print(f'[{j}/2] PREPARED {name}: {d.num_time} frames, {d.num_links} links',flush=True)
    # Verify BOTH independent datasets before using GPU time.
    for j,(name,data,out,dt) in enumerate(prepared,1):
        if not a.prepare_only:
            print(f'[{j}/2] TRAIN {name}',flush=True)
            cfg=ExperimentConfig(data_path=str(data),output_dir=str(out),cases=a.cases,seeds=a.seeds,scenarios=['los'],dt_s=dt)
            cfg.model.epochs=a.epochs;cfg.model.batch_size=a.batch_size;cfg.model.augmentation_probability=0.;cfg.model.optimizer='adam';cfg.model.weight_decay=0.;cfg.model.early_stopping=False;cfg.model.restore_best=True;cfg.particle_filter.num_particles=200
            raw,_=run_benchmark(cfg);expected=len(MAIN)*len(a.cases)*len(a.seeds)
            if len(raw)!=expected or set(raw.method)!=set(MAIN) or raw.duplicated(['case','seed','method']).any():raise RuntimeError('Paper benchmark completeness failure')
            raw.insert(0,'dataset',name);results.append(raw);pd.concat(results,ignore_index=True).to_csv(a.output/'paper_results_raw.csv',index=False)
        print(f'[{j}/2] END {name}',flush=True)
    (a.output/'dataset_budget.json').write_text(json.dumps({'raw_byte_cap':sum(ETH_CAPS.values())+sum(BRISTOL_CAPS.values()),'cache_bytes':sum(f.stat().st_size for f in a.cache.rglob('*') if f.is_file()),'datasets':audit},indent=2))
    if results:
        table=pd.concat(results,ignore_index=True).groupby(['dataset','method','source_doi'],dropna=False)[['tracking_rmse_cm','tracking_mae_cm','tracking_median_cm','tracking_p90_cm','total_ms_per_update']].agg(['mean','std']);table.to_csv(a.output/'paper_summary.csv')
        # Citation keys refer to the included PAPER_BASELINES.bib.
        keys={'10.3390/s20061599':'ledergerber2020','10.3390/s21072383':'ninnemann2021','10.1109/LAWP.2022.3141869':'li2022'}
        lines=[r'\begin{tabular}{llrrrr}',r'\hline Dataset & Method & RMSE (cm) & MAE (cm) & P90 (cm) & ms/update \\',r'\hline']
        for (dataset,method,doi),row in table.iterrows():
            method_label=(r'\cite{'+keys[doi]+'}') if doi in keys else 'U-FusePF (Ours)'
            values=[row[(m,'mean')] for m in ['tracking_rmse_cm','tracking_mae_cm','tracking_p90_cm','total_ms_per_update']]
            lines.append(f'{dataset} & {method_label} & '+ ' & '.join(f'{v:.2f}' for v in values)+r' \\')
        lines.extend([r'\hline',r'\end{tabular}'])
        (a.output/'paper_summary.tex').write_text('\n'.join(lines)+'\n')
        import shutil
        shutil.copy2(ROOT/'docs/PAPER_BASELINES.bib',a.output/'references.bib')
        (a.output/'baseline_registry.json').write_text(json.dumps(REGISTRY,indent=2))
        print('COMPLETE',sum(len(x) for x in results),'rows',flush=True)
if __name__=='__main__':main()

"""Optional transfer from ETH weights to labelled local MAT; independent session splits required."""
import argparse,json,sys,subprocess
from pathlib import Path
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from uwb_tracking.data import load_uwb_mat
from uwb_tracking.config import ExperimentConfig
from uwb_tracking.training import train_models_for_case
from uwb_tracking.experiments import evaluate_scenario

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--data',required=True);p.add_argument('--splits',required=True,help='JSON with train/val/test indices and per-frame session IDs');p.add_argument('--init',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--epochs',type=int,default=10);a=p.parse_args();d=load_uwb_mat(a.data);s=json.loads(Path(a.splits).read_text());idx={k:np.asarray(s[k],dtype=int) for k in ('train','val','test')};sessions=np.asarray(s['sessions']);allidx=np.concatenate(list(idx.values()));
    if len(sessions)!=d.num_time or any(len(v)<10 for v in idx.values()) or len(set(allidx))!=len(allidx) or allidx.min()<0 or allidx.max()>=d.num_time:raise ValueError('Invalid independent indices')
    groups=[set(sessions[v]) for v in idx.values()]
    if any(groups[i]&groups[j] for i in range(3) for j in range(i+1,3)):raise ValueError('Session leakage')
    cfg=ExperimentConfig(data_path=a.data,output_dir=str(a.output),cases=[1],seeds=[11],scenarios=['los']);cfg.model.epochs=a.epochs;cfg.model.learning_rate=.0001;cfg.model.paper_validation_mode='time';cfg.model.augmentation_probability=.25;cfg.particle_filter.bounds_xy=np.column_stack([d.anchors.min(0)-.5,d.anchors.max(0)+.5]).tolist();a.output.mkdir(parents=True,exist_ok=True)
    models=train_models_for_case(d,np.sort(idx['train']),cfg,11,a.output/'checkpoint',init_dir=a.init,validation_indices=np.sort(idx['val']))
    # Evaluate each independent test session separately; avoid PF state crossing sessions.
    rows=[]
    for i,session in enumerate(sorted(groups[2])):
        ids=np.sort(idx['test'][sessions[idx['test']]==session]);r,_=evaluate_scenario(d,ids,models,cfg,i+1,11,'los',False,a.output);rows.extend(dict(x,session=str(session)) for x in r)
    pd.DataFrame(rows).to_csv(a.output/'local_test.csv',index=False)
    subprocess.run([sys.executable,str(ROOT.parent/'export_js.py'),str(a.output/'checkpoint'),'--provenance','measured','--indexing','corrected','--output',str(a.output/'web_weights')],check=True)
if __name__=='__main__':main()

"""Export held-out, unmodified measured CIR/variance profiles; no position predictions."""
import argparse,json,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from uwb_tracking.data import load_uwb_mat,get_case_split

def export(data,case,output,max_frames=300):
    d=load_uwb_mat(data)
    if not d.description.startswith('ETH Zurich measured'):raise ValueError('Only the ETH measured dataset can be exported with this label')
    _,idx=get_case_split(d.num_time,case);idx=idx[:max_frames]
    pairs=[(0,1),(0,2),(0,3),(1,2),(1,3),(2,3)]
    mapping=[next(k for k,p in enumerate(d.link_pairs) if tuple(sorted(p))==pair) for pair in pairs]
    bg=[[d.cir_background[k].tolist(),d.var_background[k].tolist()] for k in mapping]
    frames=[]
    for t in idx:
        frames.append({'time_s':float(d.time_s[t]-d.time_s[idx[0]]),'truth':d.trajectory_xy[t].tolist(),'links':[{'pair':j,'profiles':[d.cir_dynamic[t,k].tolist(),bg[j][0],d.var_dynamic[t,k].tolist(),bg[j][1]]} for j,k in enumerate(mapping)]})
    payload={'schema':'ufusepf-replay-v1','source':d.description,'case':case,'geometry':{'node_ids':[0,1,2,4],'anchors':d.anchors.tolist(),'bounds_xy':np.column_stack([d.anchors.min(0)-1,d.anchors.max(0)+1]).tolist()},'grid_ns':d.delay_grid_ns.tolist(),'frames':frames}
    Path(output).write_text(json.dumps(payload,separators=(',',':'),allow_nan=False));print('Exported',len(frames),'held-out measured frames to',output)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',required=True);p.add_argument('--case',type=int,default=1);p.add_argument('--output',required=True);p.add_argument('--max-frames',type=int,default=300);a=p.parse_args();export(a.data,a.case,a.output,a.max_frames)

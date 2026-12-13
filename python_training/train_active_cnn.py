"""Active U-FusePF: same residual experts and uncertainty network as passive thesis.
Train on labelled active measured windows. The experts regress signed range bias
(m); the observation likelihood uses direct range, not bistatic ToF.
"""
import argparse, base64, hashlib, json, random, sys
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset
sys.path.insert(0,str(Path(__file__).resolve().parent/'reference/src'))
from uwb_tracking.models.paper_cnn import PaperResidualCNN
from uwb_tracking.models.proposed import UncertaintyFusionNet
from uwb_tracking.training import proposed_loss, student_t_nll
LENGTH=500
MIN_SCALE=.00025
SCALE_M=100.
FORMAT='active-ufusepf-residual-v2'

def norm(x):
    x=np.asarray(x,dtype=np.float32)
    return (x-x.min())/max(float(x.max()-x.min()),1e-8)

def features(window):
    w=np.asarray(window,dtype=np.float32)
    if w.shape!=(8,128) or not np.isfinite(w).all() or (w<0).any() or (w.max(1)<=0).any() or (w>1e6).any(): raise ValueError('Invalid CIR window')
    w=w/w.max(1,keepdims=True)
    # Historical reference is causal, not an empty-room background.
    rows=[w[-1],w[:-1].mean(0),w[4:].var(0),w[:4].var(0)]
    x=np.stack([norm(np.interp(np.linspace(0,127,LENGTH),np.arange(128),r)) for r in rows])
    return x.astype(np.float32)

def load(paths,augment=0.,seed=11):
    rng=np.random.default_rng(seed)
    rows={s:[] for s in ('train','val','test')}; sessions={}; seen=set(); skipped=0
    for path in paths:
        for line in Path(path).open(encoding="utf-8"):
            if not line.strip():continue
            r=json.loads(line);s=r['split']; session=r['session']; i=r.get('anchor_id',r.get('anchor')); z=float(r.get('measured_m',r.get('range_m')));y=float(r.get('true_m',r.get('truth_m')))
            if s not in rows or not isinstance(session,str) or not session.strip() or i not in (0,1,2) or not (.03<z<100 and .03<y<100): raise ValueError('Invalid labelled row')
            if sessions.setdefault(session,s)!=s:raise ValueError('Session leakage: '+session)
            if 'cir_window' not in r:raise ValueError('Old active export missing raw 8x128 CIR window; recollect with updated UI')
            if 'boot' in r and 'seq' in r:
                key=(r['boot'],i,r['seq'])
                if key in seen: raise ValueError('Duplicate measurement '+str(key))
                seen.add(key)
            rows[s].append((features(r['cir_window']),z,y,i))
            if s=='train' and rng.random()<augment:
                w=np.asarray(r['cir_window'],dtype=np.float32);w=w/w.max(1,keepdims=True)
                # Small alignment jitter, noise, variable packet gain; no test/validation augmentation.
                shift=int(rng.integers(-2,3));w=np.roll(w,shift,axis=1)
                if shift>0:w[:,:shift]=0
                if shift<0:w[:,shift:]=0
                w=np.maximum(0,w*rng.uniform(.8,1.2,(8,1))+rng.normal(0,.015,w.shape)).astype(np.float32)
                if (w.max(1)>0).all():rows[s].append((features(w),z,y,i))
    for s,rr in rows.items():
        if any(sum(r[3]==i for r in rr)<20 for i in (0,1,2)):raise ValueError(f'{s}: need >=20 labelled windows per anchor')
    return {s:TensorDataset(torch.tensor(np.stack([r[0] for r in rr])),torch.tensor([r[1] for r in rr]),torch.tensor([r[2] for r in rr])) for s,rr in rows.items()},sessions

def paper_input(x,i):return x[:,2*i:2*i+2].transpose(1,2).unsqueeze(1)
def diff_norm(a,b):
    d=(a-b).abs();lo=d.amin(1,keepdim=True);return (d-lo)/(d.amax(1,keepdim=True)-lo).clamp_min(1e-8)
def fusion_input(x):return torch.stack([x[:,0],x[:,1],diff_norm(x[:,0],x[:,1]),x[:,2],x[:,3],diff_norm(x[:,2],x[:,3])],1)
def corrected(nets,x,z):return torch.stack([(z-n(paper_input(x,i))['mean_index']).clamp_min(.01) for i,n in enumerate(nets)],1)
def combine(d,local,prior):
    w=torch.stack([local['gate_cir'],local['gate_var']],1)*prior
    w=w/w.sum(1,keepdim=True).clamp_min(1e-12)
    mu=(w*d).sum(1)
    s=torch.sqrt((local['scale_fraction']*SCALE_M).clamp_min(.025)**2+(.25*(d[:,0]-d[:,1]))**2)
    return mu,s,w

def evaluate(nets,fusion,data,device,prior=None,batch=128):
    values=[]
    for n in nets:n.eval()
    if fusion is not None:fusion.eval()
    with torch.no_grad():
        for x,z,y in DataLoader(data,batch_size=batch):
            x,z,y=x.to(device),z.to(device),y.to(device);d=corrected(nets,x,z)
            if fusion is None: o=torch.cat([d,z[:,None],y[:,None]],1)
            else:
                mu,s,w=combine(d,fusion(fusion_input(x)),prior);o=torch.cat([d,z[:,None],y[:,None],mu[:,None],s[:,None],w],1)
            values.append(o.cpu().numpy())
    return np.concatenate(values)

def snapshot(n):return {k:v.detach().cpu().clone() for k,v in n.state_dict().items()}
def tensors(n):
    out={}
    for k,v in n.state_dict().items():
        if k.endswith('num_batches_tracked'):continue
        a=np.asarray(v.detach().cpu(),dtype='<f4');out[k]={'shape':list(a.shape),'f32':base64.b64encode(a.tobytes()).decode()}
    return out

def metrics(p,y):return {'mae_m':float(np.mean(abs(p-y))),'rmse_m':float(np.sqrt(np.mean((p-y)**2))),'p90_m':float(np.quantile(abs(p-y),.9))}

def train(paths,out,epochs=50,batch=128,seed=11,device=None,smoke=False,source="user",init=None,augment=0.,lr=.001):
    if epochs<1 or batch<2:raise ValueError('Positive epochs and batch >=2 required')
    torch.manual_seed(seed);np.random.seed(seed);random.seed(seed)
    target_geometry=None
    if source=='valencia':
        geometries=set()
        for path in paths:
            with Path(path).open() as f:
                for line in f:
                    if not line.strip(): continue
                    row=json.loads(line)
                    if row.get('source')!='10.5281/zenodo.22690295': raise ValueError('Expected Valencia source rows')
                    geometries.add(row.get('target_geometry'))
        if len(geometries)!=1 or not geometries.issubset({'horizontal_xy','euclidean_3d'}): raise ValueError('Expected one explicit Valencia target geometry; reconvert data with updated parser')
        target_geometry=next(iter(geometries))
    device=device or ('cuda' if torch.cuda.is_available() else 'cpu');data,sessions=load(paths,augment,seed)
    x_train=data['train'].tensors[0]
    nets=[PaperResidualCNN(LENGTH,paper_input(x_train,i).mean(0,keepdim=True)).to(device) for i in range(2)]
    initial=None
    if init:
        initial=torch.load(init,map_location='cpu',weights_only=True)
        if initial.get('format')!=FORMAT:raise ValueError('Incompatible active checkpoint')
        for n,state in zip(nets,initial['networks'][:2]):n.load_state_dict(state)
    opt=[torch.optim.Adam(n.parameters(),lr=lr) for n in nets];best=[float('inf')]*2;states=[None,None]
    loader=DataLoader(data['train'],batch_size=batch,shuffle=True)
    for ep in range(epochs):
        for n in nets:n.train()
        for x,z,y in loader:
            x,z,y=x.to(device),z.to(device),y.to(device)
            for i,(n,o) in enumerate(zip(nets,opt)):
                o.zero_grad();bias=n(paper_input(x,i))['mean_index'];loss=nn.functional.smooth_l1_loss(bias,z-y);loss.backward();o.step()
        v=evaluate(nets,None,data['val'],device,batch=batch)
        for i,n in enumerate(nets):
            mae=float(np.mean(abs(v[:,i]-v[:,3])))
            if mae<best[i]:best[i]=mae;states[i]=snapshot(n)
        print(f'experts {ep+1}/{epochs} validation best MAE {best}',flush=True)
    for n,state in zip(nets,states):n.load_state_dict(state);n.eval();n.requires_grad_(False)
    v=evaluate(nets,None,data['val'],device,batch=batch);prior=torch.tensor(1/(np.mean(abs(v[:,:2]-v[:,3,None]),axis=0)**2+1e-4),device=device)
    fusion=UncertaintyFusionNet(min_scale_fraction=MIN_SCALE).to(device)
    if initial:fusion.load_state_dict(initial['networks'][2])
    opt=torch.optim.Adam(fusion.parameters(),lr=lr);best_loss=float('inf');fs=None
    for ep in range(epochs):
        fusion.train()
        for x,z,y in loader:
            x,z,y=x.to(device),z.to(device),y.to(device)
            with torch.no_grad():d=corrected(nets,x,z)
            local=fusion(fusion_input(x));mu,s,_=combine(d,local,prior)
            # Final fusion trains the deployed mean and scale; auxiliary branch remains supervised.
            loss=student_t_nll(y,mu,s).mean()+nn.functional.smooth_l1_loss(mu,y)+.1*proposed_loss(local,y/SCALE_M,4.)
            opt.zero_grad();loss.backward();opt.step()
        v=evaluate(nets,fusion,data['val'],device,prior,batch);e=v[:,4]-v[:,3];s=v[:,5];score=float(np.mean(np.log(s)+2.5*np.log1p((e/s)**2/4)+np.abs(e)))
        if score<best_loss:best_loss=score;fs=snapshot(fusion)
        print(f'fusion {ep+1}/{epochs} validation objective {score:.6f}',flush=True)
    fusion.load_state_dict(fs);fusion.eval();v=evaluate(nets,fusion,data['test'],device,prior,batch)
    report={'sessions':sessions,'counts':{k:len(v) for k,v in data.items()},'seed':seed,'epochs':epochs,'test':{k:metrics(v[:,i],v[:,3]) for k,i in [('raw',2),('cir',0),('variance',1),('fusion',4)]},'input_sha256':{str(p):hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths},'scope':'held-out range correction; not trajectory accuracy','source':source,'smoke':smoke,'initial_checkpoint':str(init) if init else None,'augmentation_probability':augment,'learning_rate':lr}
    if target_geometry is not None:
        report['target_geometry']=target_geometry
        if target_geometry=='horizontal_xy': report['scope']='held-out horizontal-distance correction; not physical 3-D range or trajectory accuracy'
    out=Path(out);out.mkdir(parents=True,exist_ok=True);prior=prior.cpu().tolist()
    torch.save({'networks':states+[fs],'prior':prior,'format':FORMAT},out/'checkpoint.pt')
    model={'format':FORMAT,'mode':'active','provenance':'synthetic-smoke' if smoke else ({'bregar':'measured-public-bregar','valencia':'measured-public-valencia','user':'measured-user-labelled'}[source]),'window':8,'samples':128,'length':LENGTH,'prior':prior,'min_scale_fraction':MIN_SCALE,'scale_m':SCALE_M,'networks':[tensors(n) for n in [*nets,fusion]]}
    if target_geometry is not None: model['target_geometry']=target_geometry
    raw=json.dumps(model,separators=(',',':'),allow_nan=False).encode();(out/'model.json').write_bytes(raw);(out/'manifest.json').write_text(json.dumps({'format':FORMAT,'mode':'active','sha256':hashlib.sha256(raw).hexdigest(),'provenance':model['provenance']},indent=2));(out/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2));return model

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--data',nargs='+',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--epochs',type=int,default=50);p.add_argument('--batch-size',type=int,default=128);p.add_argument('--seed',type=int,default=11);p.add_argument('--smoke',action='store_true',help='Mark output nondeployable');p.add_argument('--source',choices=['user','bregar','valencia'],default='user');p.add_argument('--init',type=Path);p.add_argument('--augment',type=float,default=0.);p.add_argument('--lr',type=float,default=.001);a=p.parse_args();train(a.data,a.output,a.epochs,a.batch_size,a.seed,smoke=a.smoke,source=a.source,init=a.init,augment=a.augment,lr=a.lr)

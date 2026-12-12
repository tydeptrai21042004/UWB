"""Local deployment of the three original U-FusePF networks, not range regression."""
from pathlib import Path
import json, sys, hashlib
import numpy as np
import torch
from scipy.special import logsumexp
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'python_training/reference/src'))
from uwb_tracking.models import PaperResidualCNN, UncertaintyFusionNet
from uwb_tracking.data import _minmax_rows
from uwb_tracking.tracking.particle_filter import _student_t_logpdf, _systematic_resample
C=0.299792458
FILES=('paper_cir.pt','paper_var.pt','proposed_full.pt')
class PassiveModel:
    def __init__(self, directory, allow_synthetic=False):
        directory=Path(directory)
        m=json.loads((directory/'manifest.json').read_text())
        if m.get('method')!='U-FusePF' or m.get('format')!=1 or m.get('provenance') not in ('synthetic','measured'):
            raise ValueError('Invalid U-FusePF manifest')
        if m['provenance']=='synthetic' and not allow_synthetic: raise ValueError('Synthetic weights blocked for live operation; use --allow-synthetic for diagnostics')
        self.manifest=m
        ck=[]
        for name in FILES:
            p=directory/name
            if hashlib.sha256(p.read_bytes()).hexdigest()!=m['sha256'][name]: raise ValueError('Checkpoint hash mismatch: '+name)
            ck.append(torch.load(p,map_location='cpu',weights_only=True))
        self.length=int(ck[0]['input_length']); self.start=float(ck[0]['delay_start_ns']); self.end=float(ck[0]['delay_max_ns']); self.step=float(ck[0]['delay_step_ns'])
        if not 32<=self.length<=4096 or not 0<=self.start<self.end<=126 or not np.isclose(self.step,(self.end-self.start)/(self.length-1)): raise ValueError('Unsupported delay grid')
        for c,k in zip(ck,('paper_cir','paper_var','fusion')):
            if c['input_kind']!=k or any(not np.isclose(c[n],ck[0][n]) for n in ('input_length','delay_start_ns','delay_max_ns','delay_step_ns')): raise ValueError('Incompatible checkpoints')
        if m['indexing'] not in ('corrected','repository'): raise ValueError('Invalid indexing')
        self.offset=1 if m['indexing']=='corrected' else 0
        self.prior=1/(np.array([ck[0]['validation_mae_ns'],ck[1]['validation_mae_ns']],dtype=float)**2+1e-4)
        self.mult=float(ck[2]['scale_multiplier'])
        if not np.all(np.isfinite(self.prior)) or not np.isfinite(self.mult) or self.mult<=0: raise ValueError('Invalid reliability calibration')
        fraction=float(m['min_scale_fraction'])
        if not np.isfinite(fraction) or not 0<fraction<1: raise ValueError('Invalid minimum scale fraction')
        for c in ck:
            if c.get('paper_indexing_mode',m['indexing'])!=m['indexing'] or not np.isclose(c.get('min_scale_fraction',fraction),fraction): raise ValueError('Manifest conflicts with checkpoint metadata')
        self.networks=[PaperResidualCNN(self.length),PaperResidualCNN(self.length),UncertaintyFusionNet(fraction,ablation='full')]
        for net,c in zip(self.networks,ck):
            net.load_state_dict(c['state_dict'],strict=True); net.eval()
            if any(not torch.isfinite(t).all() for t in net.state_dict().values()): raise ValueError('Non-finite checkpoint tensor')
    @torch.inference_mode()
    def predict(self, profiles, grid):
        # profiles: batch x [dynamic CIR, background CIR, dynamic variance, background variance] x delay
        profiles=np.asarray(profiles,dtype=np.float32); grid=np.asarray(grid,dtype=float)
        if profiles.ndim!=3 or profiles.shape[1:]!=(4,len(grid)) or not np.isfinite(profiles).all() or self.start<grid[0]-1e-6 or self.end>grid[-1]+1e-6: raise ValueError('Invalid or insufficient CIR grid')
        target=np.linspace(self.start,self.end,self.length)
        a=np.stack([np.stack([np.interp(target,grid,row) for row in sample]) for sample in profiles]).astype(np.float32)
        a=_minmax_rows(np.abs(a)); c,b,v,w=a.transpose(1,0,2)
        cir=torch.from_numpy(np.stack([c,b],axis=-1)[:,None]); var=torch.from_numpy(np.stack([v,w],axis=-1)[:,None]); fused=torch.from_numpy(np.stack([c,b,_minmax_rows(abs(c-b)),v,w,_minmax_rows(abs(v-w))],axis=1))
        dc=self.start+self.step*(self.networks[0](cir)['mean_index'].numpy()-self.offset)
        dv=self.start+self.step*(self.networks[1](var)['mean_index'].numpy()-self.offset)
        o=self.networks[2](fused); q=np.stack([o['gate_cir'].numpy(),o['gate_var'].numpy()],axis=1)*self.prior
        q/=np.maximum(q.sum(1,keepdims=True),1e-8)
        delay=q[:,0]*dc+q[:,1]*dv
        local=np.maximum(o['scale_fraction'].numpy()*self.end*self.mult,.05)
        scale=np.sqrt(local**2+(.25*abs(dc-dv))**2)
        return delay,scale,q

class PassivePF:
    def __init__(self, anchors,bounds,n=400,seed=11):
        self.a=np.asarray(anchors); self.b=np.asarray(bounds); self.n=n; self.rng=np.random.default_rng(seed); self.reset()
    def reset(self):
        self.p=np.zeros((self.n,4)); self.p[:,:2]=self.rng.uniform(self.b[:,0],self.b[:,1],(self.n,2)); self.w=np.full(self.n,1/self.n)
    def update(self, observations, dt):
        dt=max(.001,min(dt,2)); r=self.rng; p=self.p
        p[:,:2]+=dt*p[:,2:]+.08*r.normal(size=(self.n,2)); p[:,2:]+=.2*r.normal(size=(self.n,2)); p[:,:2]=np.clip(p[:,:2],self.b[:,0],self.b[:,1])
        lw=np.log(np.maximum(self.w,1e-300))
        for i,j,total,scale in observations:
            expected=(np.linalg.norm(p[:,:2]-self.a[i],axis=1)+np.linalg.norm(p[:,:2]-self.a[j],axis=1))/C
            e=total-expected; lw+=np.logaddexp(np.log(.95)+_student_t_logpdf(e,scale,4),np.log(.05)+_student_t_logpdf(e,7,3))
        self.w=np.exp(lw-logsumexp(lw)); mean=self.w@p[:,:2]; unc=float(np.sqrt(self.w@np.sum((p[:,:2]-mean)**2,axis=1)))
        ess=1/np.sum(self.w**2)
        if ess<.6*self.n:
            self.p=p[np.minimum(_systematic_resample(self.w,r),self.n-1)]; self.w.fill(1/self.n)
        return mean.tolist(),unc

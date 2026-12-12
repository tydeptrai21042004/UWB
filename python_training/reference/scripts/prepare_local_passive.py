"""Convert labelled ESP32 fixed-point recording to MAT and explicit session split JSON."""
import argparse,json,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from uwb_tracking.data import UWBData,geometry_tof,export_standard_mat,load_uwb_mat

def prepare(path,reference,output,splits):
    d=json.loads(Path(path).read_text());ref=load_uwb_mat(reference);grid=np.asarray(d['grid_ns'],float);target=ref.delay_grid_ns
    if d.get('schema')!='ufusepf-replay-v1' or d.get('source')!='User-labelled ESP32 passive recording' or len(grid)!=128 or not np.allclose(grid,np.arange(128)*1e9/998.4e6) or target[0]<grid[0] or target[-1]>grid[-1]:raise ValueError('Expected labelled local recording on compatible grid')
    pairs=np.asarray([[0,1],[0,2],[0,3],[1,2],[1,3],[2,3]]);anchors=np.asarray(d['geometry']['anchors'],float);times=[];truth=[];profiles=[];sessions=[];spl={k:[] for k in ('train','val','test')};session_split={}
    for i,f in enumerate(d['frames']):
        split=f['split'];session=f['session'];assert split in spl and session and session_split.setdefault(session,split)==split,'Session split leakage'
        rows=sorted(f['links'],key=lambda x:x['pair']);assert [r['pair'] for r in rows]==list(range(6)),'Six fresh links required';p=np.asarray([r['profiles'] for r in rows],float);assert p.shape==(6,4,128) and np.isfinite(p).all() and (p>=0).all(),'Invalid profiles';profiles.append(p);times.append(float(f['time_s']));truth.append(f['truth']);sessions.append(session);spl[split].append(i)
    p=np.asarray(profiles);truth=np.asarray(truth,float);times=np.asarray(times,float)
    if anchors.shape!=(4,2) or truth.shape!=(len(times),2) or not np.isfinite(anchors).all() or not np.isfinite(truth).all() or not np.isfinite(times).all() or np.any(np.diff(times)<=0) or any(len(v)<10 for v in spl.values()):raise ValueError('Need >=10 complete, ordered observations per independent split')
    if not np.allclose(p[:, :, 1],p[0,:,1]) or not np.allclose(p[:,:,3],p[0,:,3]):raise ValueError('A single stable background is required per local MAT; do not merge incompatible sessions')
    tof=geometry_tof(truth,anchors,pairs);los=np.linalg.norm(anchors[pairs[:,0]]-anchors[pairs[:,1]],axis=1)/.299792458
    if np.max(tof-los)>target[-1]+1e-6:raise ValueError('Labels outside pretrained delay range')
    # Resampling from native ESP32 spacing to ETH delay grid for checkpoint compatibility.
    p=np.apply_along_axis(lambda row:np.interp(target,grid,row),-1,p).astype(np.float32)
    out=UWBData(anchors,pairs,times,target,truth,tof,los,p[0,:,1],p[0,:,3],p[:,:,0],p[:,:,2],description='User-labelled ESP32 passive fixed-point recordings');out.validate();export_standard_mat(out,output);Path(splits).write_text(json.dumps({**spl,'sessions':sessions},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--recording',required=True);p.add_argument('--reference',required=True);p.add_argument('--output',required=True);p.add_argument('--splits',required=True);a=p.parse_args();prepare(a.recording,a.reference,a.output,a.splits)

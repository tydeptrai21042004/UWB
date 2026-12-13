"""ETH Zurich raw measured UWB + Vicon -> UWBData. No generated signals."""
from pathlib import Path
import argparse, hashlib, json, itertools, sys, time
import numpy as np
import pandas as pd
import requests
from scipy.spatial.transform import Rotation
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from uwb_tracking.data import UWBData, geometry_tof, export_standard_mat, load_uwb_mat

BASE = 'https://www.research-collection.ethz.ch'
FILES = {'UWBDefaultCH4.pkl': ('24f2ca95-1832-43fc-aff5-052fdb223a06', 47.49),
         'ViconDefaultCH4.pkl': ('eeb78105-40c1-45cb-9b2f-1b89bae551a0', 28.38)}
CAPS = {'UWBDefaultCH4.pkl':65_000_000,'ViconDefaultCH4.pkl':40_000_000}
IDS = (0, 1, 2, 4)
TS = 1e9 / (2 * 4 * 124.8e6)
# All grid coordinates are inside every packet's measured positive-delay support.
GRID = np.arange(0., 26.0001, .25)
C = .299792458
DOI = 'https://doi.org/10.3929/ethz-b-000397625'

def sha(path):
    with open(path,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def acquire(cache):
    cache.mkdir(parents=True,exist_ok=True)
    manifest = cache/'raw_manifest.json'
    old = json.loads(manifest.read_text()) if manifest.exists() else {}
    result = {}
    for name,(uid,mb) in FILES.items():
        dst = cache/name
        if dst.exists() and old.get(name,{}).get('sha256') == sha(dst) and 0.8*mb*1e6 < dst.stat().st_size < min(1.3*mb*1e6,CAPS[name]):
            print('Cached verified:',dst,flush=True)
        else:
            tmp = dst.with_suffix('.part')
            errors=[]
            for url in (f'{BASE}/server/api/core/bitstreams/{uid}/content',f'{BASE}/bitstreams/{uid}/download'):
                for attempt in range(3):
                    try:
                        with requests.get(url,stream=True,timeout=(20,120)) as r:
                            r.raise_for_status()
                            if 'text/html' in r.headers.get('Content-Type','').lower(): raise ValueError('HTML instead of dataset')
                            total=int(r.headers.get('Content-Length') or 0)
                            if total>CAPS[name]: raise ValueError('ETH file exceeds byte cap')
                            received=0; last_progress=time.monotonic()
                            with tmp.open('wb') as f:
                                for chunk in r.iter_content(1024*1024):
                                    if not chunk: continue
                                    received+=len(chunk)
                                    if received>CAPS[name]: raise ValueError('ETH file exceeds byte cap')
                                    f.write(chunk)
                                    if time.monotonic()-last_progress>=10:
                                        print(f'{name}: {received/1e6:.2f} MB downloaded',flush=True); last_progress=time.monotonic()
                            print(f'{name}: {received/1e6:.2f} MB downloaded (finished)',flush=True)
                        size=tmp.stat().st_size
                        if not .8*mb*1e6 < size < 1.3*mb*1e6: raise ValueError(f'unexpected size {size}')
                        tmp.replace(dst); break
                    except (requests.RequestException, OSError, ValueError) as e:
                        errors.append(str(e)); tmp.unlink(missing_ok=True); time.sleep(1+attempt)
                else: continue
                break
            else: raise RuntimeError(f'Official ETH download failed: {name}: {errors}')
        result[name]={'sha256':sha(dst),'bytes':dst.stat().st_size,'source':f'{BASE}/server/api/core/bitstreams/{uid}/content'}
        manifest.write_text(json.dumps({**old,**result},indent=2))
    return result

def require(df, fields):
    missing=set(fields)-set(df.columns)
    if missing: raise ValueError(f'Missing official dataset fields: {missing}')

def seconds(series,t0):
    # Official laptop reception timestamps are integer nanoseconds.
    if pd.api.types.is_datetime64_any_dtype(series):
        series=series.astype('int64')
    return (np.asarray(series,dtype=np.int64)-t0).astype(np.float64)*1e-9

def decode_packet(raw,count,fp):
    if not np.isfinite(count) or count<=0 or not np.isfinite(fp): return None
    try:
        buf=bytes(raw)
        if len(buf)!=125: return None
        iq=np.frombuffer(buf[1:],dtype='<i2').reshape(31,2).astype(np.float64)/count
        t=(np.arange(31)-3-float(fp/64)%1)*TS
        if GRID[0]<t[0] or GRID[-1]>t[-1]: return None
        # Align complex samples before taking magnitude; no extrapolated bins.
        a=np.interp(GRID,t,iq[:,0])+1j*np.interp(GRID,t,iq[:,1])
        return np.abs(a).astype(np.float32)
    except (TypeError, ValueError, OverflowError): return None

def positions(df, offset):
    qcols=['q0','q1','q2','q3'] if 'q0' in df else ['q_w','q_x','q_y','q_z']
    require(df,['x','y','z',*qcols])
    p=df[['x','y','z']].to_numpy(dtype=float)
    q=df[qcols].to_numpy(dtype=float)
    valid=np.isfinite(p).all(1)&np.isfinite(q).all(1)&(np.linalg.norm(q,axis=1)>1e-8)
    # Author example uses A_IB = A_BI.T.
    rot=Rotation.from_quat(q[valid][:,[1,2,3,0]])
    return valid,p[valid]+rot.inv().apply(np.broadcast_to(offset,(int(valid.sum()),3)).copy())

def stats(x,t,edges,min_packets):
    # Independent, nonoverlapping bins. No samples from another partition.
    idx=np.searchsorted(edges,t,side='right')-1
    means=np.full((len(edges)-1,len(GRID)),np.nan,dtype=np.float32)
    var=means.copy(); counts=np.zeros(len(means),int)
    for k in np.unique(idx):
        if k<0 or k>=len(means): continue
        a=x[idx==k]; counts[k]=len(a)
        if len(a)>=min_packets:
            means[k]=a.mean(axis=0); var[k]=a.var(axis=0,ddof=1)
    return means,var,counts

def convert(uwb,mc,dt=.1,min_packets=5):
    require(uwb,['time','txId','rxId','fp_loc','rxpacc','p_acc_mem'])
    require(mc,['time','vid','x','y','z'])
    t0=int(np.asarray(uwb['time'],dtype=np.int64).min())
    t=seconds(uwb['time'],t0)
    if not 105 < np.max(t) < 150: raise ValueError('Unexpected experiment duration or timestamp units')
    anchors=[]
    for vid in IDS:
        rows=mc.loc[mc.vid==160+vid]
        _,p=positions(rows,np.array([.14,.063,.010]))
        if len(p)<10: raise ValueError(f'Missing anchor Vicon data {vid}')
        anchors.append(p[:,:2].mean(0))
    anchors=np.asarray(anchors)
    target=mc.loc[mc.vid==177]
    valid,p=positions(target,np.array([.2775,.15,0.]))
    mt=seconds(target['time'],t0)[valid]; p=p[:,:2]
    order=np.argsort(mt); mt=mt[order];p=p[order]
    mt,unique=np.unique(mt,return_index=True);p=p[unique]
    if len(mt)<100: raise ValueError('Missing Vicon target trajectory')
    # Paper: first 17 seconds stationary; walking 17–104s. First 2s excluded from calibration.
    bg_edges=np.arange(2.,12.+dt/2,dt)
    dyn_edges=np.arange(17.,104.+dt/2,dt)
    centers=(dyn_edges[:-1]+dyn_edges[1:])/2
    pairs=np.array(list(itertools.combinations(range(4),2)),dtype=np.int64)
    all_c=[];all_v=[];bg_c=[];bg_v=[]; audit={}
    tx=np.asarray(uwb.txId);rx=np.asarray(uwb.rxId)
    for i,j in pairs:
        dirs=[]
        for a,b in [(IDS[i],IDS[j]),(IDS[j],IDS[i])]:
            ids=np.flatnonzero((tx==a)&(rx==b)&(t>=2)&(t<104))
            decoded=[]; ts=[]
            for k in ids:
                v=decode_packet(uwb['p_acc_mem'].iloc[k],uwb['rxpacc'].iloc[k],uwb['fp_loc'].iloc[k])
                if v is not None and np.isfinite(v).all(): decoded.append(v);ts.append(t[k])
            if not decoded: raise ValueError(f'No valid packets for {a}->{b}')
            x=np.stack(decoded); tt=np.asarray(ts)
            bc,bv,bn=stats(x,tt,bg_edges,min_packets)
            dc,dv,dn=stats(x,tt,dyn_edges,min_packets)
            if not np.isfinite(bc).all(1).any(): raise ValueError(f'No calibration windows {a}->{b}')
            dirs.append((np.nanmean(bc,0),np.nanmean(bv,0),dc,dv))
            audit[f'{a}->{b}']={'packets':len(ids),'valid_packets':len(x),'valid_calibration_windows':int((bn>=min_packets).sum()),'valid_dynamic_windows':int((dn>=min_packets).sum())}
        # Average the two directional statistics, not their raw amplitudes; reject incomplete windows.
        bg_c.append((dirs[0][0]+dirs[1][0])/2);bg_v.append((dirs[0][1]+dirs[1][1])/2)
        all_c.append((dirs[0][2]+dirs[1][2])/2);all_v.append((dirs[0][3]+dirs[1][3])/2)
    cir=np.stack(all_c,axis=1);var=np.stack(all_v,axis=1)
    nearest=np.clip(np.searchsorted(mt,centers),1,len(mt)-1)
    # Interpolate only locally supported motion-capture labels, never extrapolate.
    gt_ok=(centers>=mt[0])&(centers<=mt[-1])&((mt[nearest]-mt[nearest-1])<=.1)
    xy=np.column_stack([np.interp(centers,mt,p[:,k]) for k in range(2)])
    los=np.linalg.norm(anchors[pairs[:,0]]-anchors[pairs[:,1]],axis=1)/C
    tof=geometry_tof(xy,anchors,pairs,C)
    inrange=((tof-los)>=-1e-7).all(1)&((tof-los)<=GRID[-1]).all(1)
    good=np.isfinite(cir).all((1,2))&np.isfinite(var).all((1,2))&gt_ok&inrange
    if good.sum()<90: raise ValueError(f'Only {good.sum()} complete measured windows; inspect packet audit {audit}')
    data=UWBData(anchors,pairs,centers[good],GRID.copy(),xy[good],tof[good],los,np.stack(bg_c),np.stack(bg_v),cir[good],var[good],description='ETH Zurich measured UWB CIR and Vicon; geometry-derived 2D ToF labels; DOI 10.3929/ethz-b-000397625')
    data.validate()
    for field in ('cir_background','var_background','cir_dynamic','var_dynamic','trajectory_xy','tof_total_ns'):
        if not np.isfinite(getattr(data,field)).all(): raise ValueError(f'Invalid {field}')
    return data,{'source':DOI,'raw_packets':len(uwb),'window_s':dt,'grid_ns':GRID.tolist(),'candidate_frames':len(good),'retained_frames':int(good.sum()),'rejected_frames':int((~good).sum()),'calibration_seconds':[2,12],'walking_seconds':[17,104],'labels':'Vicon-derived planar bistatic total ToF; not measured reflected ToF','directions':audit}

def main():
    p=argparse.ArgumentParser();p.add_argument('--cache',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--window',type=float,default=.1);p.add_argument('--min-packets',type=int,default=5);a=p.parse_args()
    if not .05<=a.window<=.5 or a.min_packets<2: p.error('Invalid window/min-packets')
    manifest=acquire(a.cache)
    key={'raw':manifest,'converter_sha256':sha(Path(__file__)),'window':a.window,'min_packets':a.min_packets}
    report=a.output.with_suffix('.json')
    if a.output.exists() and report.exists():
        old=json.loads(report.read_text())
        if old.get('cache_key')==key and old.get('converted_sha256')==sha(a.output):
            print('Reusing verified converted measured data:',a.output);return
    # Only these official ETH downloads are unpickled. Do not use untrusted pickle files.
    uwb=pd.read_pickle(a.cache/'UWBDefaultCH4.pkl');mc=pd.read_pickle(a.cache/'ViconDefaultCH4.pkl')
    data,audit=convert(uwb,mc,a.window,a.min_packets)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    export_standard_mat(data,a.output);load_uwb_mat(a.output)
    report.write_text(json.dumps({**audit,'cache_key':key,'converted_sha256':sha(a.output)},indent=2))
    print(json.dumps(audit,indent=2),flush=True)

if __name__=='__main__': main()

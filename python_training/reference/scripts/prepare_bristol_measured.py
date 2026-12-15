"""Bocus/Piechocki 2022 (figshare 6078021): bounded CSV prefixes, real data only.
Use one second non-overlapping bins and reciprocal-link pooled magnitude stats.
"""
import argparse, hashlib, json, sys, itertools
from pathlib import Path
import numpy as np
import pandas as pd
import requests
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from uwb_tracking.data import UWBData, geometry_tof, export_standard_mat
ARTICLES={'background':21113686,'target':21113683}
CAPS={'background':60_000_000,'target':450_000_000}
ANCHORS=np.array([[5.55,1.40],[5.30,2.34],[11.05,2.65],[10.84,3.91],[2.26,1.50],[7.20,2.97],[2.91,.58]])
PAIRS=np.array(list(itertools.combinations(range(7),2))); GRID=np.arange(0,45.01,.5); C=.299792458

def acquire(kind,cache):
    dst=cache/(kind+'.csv'); manifest=dst.with_suffix('.json'); cap=CAPS[kind]
    if dst.exists() and manifest.exists():
        m=json.loads(manifest.read_text())
        if dst.stat().st_size<=cap and m['sha256']==digest(dst):return dst,m
    meta=requests.get(f'https://api.figshare.com/v2/articles/{ARTICLES[kind]}',timeout=30);meta.raise_for_status()
    files=[f for f in meta.json()['files'] if f['name'].lower().endswith('.csv')]
    if len(files)!=1:raise ValueError('Expected one official CSV file')
    url=files[0]['downloadUrl'] if 'downloadUrl' in files[0] else files[0]['download_url'];tmp=dst.with_suffix('.part')
    try:
        with requests.get(url,stream=True,headers={'Range':f'bytes=0-{cap-1}','Accept-Encoding':'identity'},timeout=(30,120)) as r:
            r.raise_for_status()
            if r.status_code==206 and not r.headers.get('Content-Range','').startswith('bytes 0-'):raise ValueError('Unexpected range response')
            if 'html' in r.headers.get('Content-Type','').lower():raise ValueError('HTML instead of CSV')
            remaining=cap
            with tmp.open('wb') as f:
                for chunk in r.iter_content(256*1024):
                    f.write(chunk[:remaining]);remaining-=min(remaining,len(chunk))
                    if remaining==0:break
        # Discard final partial line. Never download the full 2.31 GB target.
        with tmp.open('rb+') as f:
            size=f.seek(0,2);f.seek(max(0,size-65536)); tail=f.read();last=tail.rfind(b'\n')
            if last<0:raise ValueError('CSV line exceeds safety bound')
            f.truncate(max(0,size-65536)+last+1)
        tmp.replace(dst)
    finally:tmp.unlink(missing_ok=True)
    m={'article':ARTICLES[kind],'url':url,'bytes':dst.stat().st_size,'sha256':digest(dst),'prefix':True,'cap':cap};manifest.write_text(json.dumps(m,indent=2));return dst,m

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def decode(values,fp):
    # Dataset reports PAC-normalized complex CIR. Do not divide by PAC twice.
    a=np.asarray([[complex(str(v).strip().replace('i','j').replace(' ','')) for v in row] for row in values],dtype=np.complex64)
    x=(np.arange(50)[None,:]-3-(fp%1)[:,None])*1.0016
    return np.stack([np.abs(np.interp(GRID,t,y.real)+1j*np.interp(GRID,t,y.imag)) for t,y in zip(x,a)]).astype(np.float32)

def read_bristol_chunks(path, required, chunksize=10000):
    """Resolve documented fields without altering values or inferring a time axis."""
    import re
    import unicodedata
    def key(name):
        return re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKC', str(name)).casefold())
    # The published dataset specifies timestamps in milliseconds.
    time_aliases = {'timestamp', 'timestampms', 'timestampmillisecond',
                    'timestampmilliseconds', 'time', 'timems', 'timemilliseconds',
                    'rxtimestamp', 'rxtimestampms', 'receivetimestamp', 'receivetimestampms'}
    header = pd.read_csv(path, nrows=0, encoding='utf-8-sig').columns.tolist()
    mapping = {}
    for field in required:
        accepted = time_aliases if field == 'timestamp' else {key(field)}
        matches = [col for col in header if key(col) in accepted]
        if len(matches) != 1:
            raise ValueError(f'{path}: expected exactly one column for {field!r}, '
                             f'found {matches!r}; actual CSV header={header!r}')
        mapping[matches[0]] = field
    if len(mapping) != len(required):
        raise ValueError(f'{path}: ambiguous column mapping: {mapping!r}')
    print(f'[BRISTOL CSV] {path.name}: timestamp column = '
          f'{next(k for k,v in mapping.items() if v == "timestamp")!r}', flush=True)
    for chunk in pd.read_csv(path, usecols=list(mapping), chunksize=chunksize,
                             encoding='utf-8-sig'):
        yield chunk.rename(columns=mapping)

def accumulate(path,dynamic):
    groups={}; labels={}; origin=None; last=None; n=0
    pair_index={tuple(p):i for i,p in enumerate(PAIRS)}
    cols=['timestamp',*[f'CIR{i}' for i in range(1,51)],'FP_index','rxPreamCount','Tx_ID','Rx_ID']+(['GT_X_coord','GT_Y_coord'] if dynamic else [])
    for frame in read_bristol_chunks(path, cols):
        n+=len(frame); t=pd.to_numeric(frame.timestamp,errors='raise').to_numpy(float)
        if not np.isfinite(t).all():raise ValueError('Bad timestamps')
        if origin is None:origin=t.min()
        # Source order may have small interleaving; reject nonchronological prefixes.
        if last is not None and t.min()<last-5000:raise ValueError('CSV is not chronological; cannot use prefix protocol')
        last=t.max();bins=np.floor((t-origin)/1000).astype(int)
        if bins.min()< -5 or bins.max()>10000:raise ValueError('Unexpected millisecond timestamp units')
        tx=frame.Tx_ID.to_numpy(int);rx=frame.Rx_ID.to_numpy(int);fp=frame.FP_index.to_numpy(float)
        valid=(frame.rxPreamCount.to_numpy(float)>=64)&np.isfinite(fp)&(tx!=rx)&(tx>=0)&(rx>=0)&(tx<7)&(rx<7)
        ids=np.flatnonzero(valid)
        if not len(ids):continue
        mag=decode(frame[[f'CIR{i}' for i in range(1,51)]].to_numpy()[ids],fp[ids]); good=np.isfinite(mag).all(1);ids=ids[good];mag=mag[good]
        link=np.array([pair_index[tuple(sorted((tx[i],rx[i])))] for i in ids]); keys=bins[ids]*len(PAIRS)+link
        for key in np.unique(keys):
            v=mag[keys==key].astype(np.float64); a=groups.setdefault(int(key),[0,np.zeros(len(GRID)),np.zeros(len(GRID))]);a[0]+=len(v);a[1]+=v.sum(0);a[2]+=(v*v).sum(0)
        if dynamic:
            xy=frame[['GT_X_coord','GT_Y_coord']].to_numpy(float)[ids]
            for k in np.unique(bins[ids]):
                v=xy[(bins[ids]==k)&np.isfinite(xy).all(1)];a=labels.setdefault(int(k),[0,np.zeros(2)]);a[0]+=len(v);a[1]+=v.sum(0)
    return groups,labels,n

def stats(group):
    n,s,q=group;return s/n,np.maximum((q-s*s/n)/(n-1),0)

def convert(bg,dyn):
    b,_,nb=accumulate(bg,False);d,y,nd=accumulate(dyn,True);L=len(PAIRS)
    bc=[];bv=[]
    for l in range(L):
        a=[stats(v) for k,v in b.items() if k%L==l and v[0]>=5]
        if len(a)<5:raise ValueError(f'Insufficient background windows for link {l}')
        bc.append(np.mean([x[0] for x in a],0));bv.append(np.mean([x[1] for x in a],0))
    ts=[];xy=[];cir=[];var=[]
    # Remove first/last bins (possibly partial), require measured samples on all links.
    for k in sorted(y)[1:-1]:
        if not y[k][0] or not all(d.get(k*L+l,[0])[0]>=5 for l in range(L)):continue
        a=[stats(d[k*L+l]) for l in range(L)];ts.append(k+.5);xy.append(y[k][1]/y[k][0]);cir.append([x[0] for x in a]);var.append([x[1] for x in a])
    if len(ts)<90:raise ValueError(f'Only {len(ts)} complete measured Bristol windows; no synthetic fallback')
    xy=np.asarray(xy);los=np.linalg.norm(ANCHORS[PAIRS[:,0]]-ANCHORS[PAIRS[:,1]],axis=1)/C;tof=geometry_tof(xy,ANCHORS,PAIRS,C)
    # Retain all complete measured test windows; do not select easy cases using labels.
    outside=((tof-los)>GRID[-1]).any(1)
    data=UWBData(ANCHORS,PAIRS,np.asarray(ts),GRID,xy,tof,los,np.array(bc),np.array(bv),np.asarray(cir,dtype=np.float32),np.asarray(var,dtype=np.float32),description='Bristol measured Bocus 2022; deterministic CSV prefixes; planar geometry labels')
    data.validate();return data,{'raw_background_rows':nb,'raw_target_rows':nd,'complete_windows':len(ts),'retained_windows':len(ts),'window_s':1.,'links':L,'source':'10.1038/s41597-022-01776-7','subset':'first bytes, chronological, no activity selection','out_of_delay_support_windows':int(outside.sum()),'labels':'2D geometry-derived bistatic path delay; targets clipped for training, all test labels retained'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--cache',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.cache.mkdir(parents=True,exist_ok=True);a.output.parent.mkdir(parents=True,exist_ok=True)
    bg,bm=acquire('background',a.cache);dy,dm=acquire('target',a.cache)
    data,audit=convert(bg,dy);export_standard_mat(data,a.output);audit['files']=[bm,dm];a.output.with_suffix('.json').write_text(json.dumps(audit,indent=2));print(audit,flush=True)
if __name__=='__main__':main()

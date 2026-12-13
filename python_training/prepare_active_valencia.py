"""Valencia DW1000 real measurements, Zenodo 22690295 (CC BY 4.0).
Raw schema: https://github.com/JCSantamariaP/uwb-cir-evaluation/blob/main/code/build_cir_dataset.py
No fabricated ranges, packets, labels or padding. Fail closed on unsupported data.
"""
import argparse, csv, hashlib, io, json, math, random, re, zipfile
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
import requests

DOI = '10.5281/zenodo.22690295'
URL = 'https://zenodo.org/records/22690295/files/data.zip?download=1'
MD5 = 'c8b732c64623becb5382bc1dff7eb6f7'
MAX_BYTES = 45_000_000
DTU = 1 / (499.2e6 * 128)
C = 299702547.0
MASK = (1 << 40) - 1
SPLITS = ('train', 'val', 'test')
ANCHORS = (1, 2, 3)


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'md5').hexdigest()


def download(cache):
    cache.mkdir(parents=True, exist_ok=True)
    p = cache / 'valencia_data.zip'
    if p.is_file() and p.stat().st_size <= MAX_BYTES and digest(p) == MD5:
        print('Verified cached archive:', p, flush=True)
        return p
    tmp = p.with_suffix('.part')
    with requests.get(URL, stream=True, timeout=(30,120)) as r:
        r.raise_for_status()
        total = int(r.headers.get('Content-Length') or 0)
        if total > MAX_BYTES: raise ValueError('Active dataset exceeds 45 MB cap')
        received = 0
        with tmp.open('wb') as f:
            for chunk in r.iter_content(1024*1024):
                if not chunk: continue
                received += len(chunk)
                if received > MAX_BYTES: raise ValueError('Active dataset exceeds 45 MB cap')
                f.write(chunk)
                print(f'Valencia download: {received/1e6:.2f} / {(total or MAX_BYTES)/1e6:.2f} MB', flush=True)
    if digest(tmp) != MD5: raise ValueError('Valencia archive MD5 mismatch')
    tmp.replace(p)
    return p


def integer(v):
    if isinstance(v, bool): raise ValueError('boolean')
    if isinstance(v, str):
        v = v.strip()
        if v.lower().startswith('0x'): return int(v,16)
        if re.fullmatch(r'[0-9]+',v): return int(v)
        if re.fullmatch(r'[0-9a-fA-F]+',v): return int(v,16)
    if isinstance(v, (int,float)) and math.isfinite(v) and int(v)==v: return int(v)
    raise ValueError('unsupported integer field')


def anchor_id(v):
    if isinstance(v,str): v=re.sub(r'^(?:idA|anchor|A)\s*','',v.strip(),flags=re.I)
    return integer(v)


def measured_range(r):
    # Standard asymmetric DS-TWR: poll TX/RX, response TX/RX, final TX/RX.
    t1,t2,t3,t4,t5,t6=(integer(r[f't{i}']) for i in range(1,7))
    if any(not 0<=t<=MASK for t in (t1,t2,t3,t4,t5,t6)): raise ValueError('timestamp outside 40-bit counter')
    ra,rb,da,db=((t4-t1)&MASK,(t6-t3)&MASK,(t5-t4)&MASK,(t3-t2)&MASK)
    if min(ra,rb,da,db)<=0 or max(ra,rb,da,db)*DTU>1: raise ValueError('invalid exchange intervals')
    z=(ra*rb-da*db)/(ra+rb+da+db)*DTU*C
    if not .03<z<100: raise ValueError('nonphysical measured range')
    return z


def aligned_cir(r):
    a=np.asarray(r['CIR_R'],dtype=np.float64); b=np.asarray(r['CIR_I'],dtype=np.float64)
    if a.shape!=(1016,) or b.shape!=a.shape: raise ValueError('incomplete CIR')
    fp=float(r['fp_ind'])/64.0
    if not math.isfinite(fp): raise ValueError('invalid FP')
    start=int(math.floor(fp)); u=fp-start
    if start<0 or start+128>=len(a): raise ValueError('insufficient measured CIR support')
    mag=np.hypot(a[start:start+129],b[start:start+129]); p=(1-u)*mag[:-1]+u*mag[1:]
    if not np.isfinite(p).all() or p.max()<=0: raise ValueError('invalid CIR')
    return (p/p.max()).astype(np.float32).tolist()


def record(line):
    try: return json.loads(line)
    except json.JSONDecodeError:
        # Only the documented missing closing bracket, never repair truncated samples.
        fixed=re.sub(r'(-?\d+)\}\s*$',r'\1]}',line)
        if fixed==line: raise
        return json.loads(fixed)


def normkey(s): return re.sub(r'[^a-z0-9]','',s.lower())


def table(arc, name, kind):
    text=arc.read(name).decode('utf-8-sig')
    delim=csv.Sniffer().sniff(text[:4096],delimiters=',;\t').delimiter
    reader=csv.DictReader(io.StringIO(text),delimiter=delim)
    fields={normkey(k):k for k in reader.fieldnames or []}
    def col(*aliases, optional=False):
        for a in aliases:
            if a in fields: return fields[a]
        if optional: return None
        raise ValueError(f'Unsupported {kind} ground-truth header: {reader.fieldnames}; missing {aliases}')
    ident=col('id','anchorid','idanchor','idancla','anclaid','anchor','ancla','ida','pointid','idpoint','idpunto','puntoid','point','punto','idp')
    axes=[col('x','xm','xcoord','coordx','xmeters','xposition'),col('y','ym','ycoord','coordy','ymeters','yposition')]
    z=col('z','zm','zcoord','coordz','zmeters','height','heightm',optional=True)
    if z: axes.append(z)
    result={}
    for row in reader:
        k=anchor_id(row[ident]) if kind=='anchors' else integer(re.sub(r'^(?:id|P)\s*','',row[ident].strip(),flags=re.I))
        p=np.array([float(row[a].strip().replace(',','.')) for a in axes])
        if not np.isfinite(p).all(): raise ValueError('Nonfinite ground truth')
        if k in result and not np.array_equal(result[k],p): raise ValueError(f'Ambiguous {kind} id {k}')
        result[k]=p
    return result


def validate_calibration(arc,names):
    values=defaultdict(list)
    for name in names:
        m=re.search(r'/calibration_anc0/[^/]*idA0_(\d+(?:\.\d+)?)m\.txt$', '/'+name,re.I)
        if not m: continue
        distance=float(m[1])
        for line in arc.read(name).decode('utf-8').splitlines():
            try: values[distance].append(measured_range(record(line)))
            except (ValueError,KeyError,TypeError,OverflowError): continue
    med={d:float(np.median(v)) for d,v in values.items() if len(v)>=8}
    if len(med)<3: raise ValueError('Cannot validate timestamp reconstruction on >=3 known calibration distances')
    d=np.array(sorted(med)); y=np.array([med[x] for x in d]); slope,offset=np.polyfit(d,y,1)
    # Source documents approximately 0.8 m hardware bias; do not learn from test labels.
    if not (.8<=slope<=1.2 and abs(offset)<=2 and np.max(np.abs(y-d-offset))<=.8):
        raise ValueError(f'Unexpected DS-TWR calibration: slope={slope}, offset={offset}, medians={med}')
    return {'medians_m':med,'slope':float(slope),'offset_m':float(offset),'offset_removed':False}


def assign(groups):
    # Position-disjoint partitions; group sizes only, no target ranges or model scores.
    keys=sorted(groups)
    counts={k:np.bincount([r['anchor'] for r in groups[k]],minlength=3) for k in keys}
    if len(keys)<3: raise ValueError('Need at least three distinct positions')
    total=sum(counts.values())
    if min(total)<60: raise ValueError(f'Insufficient windows per anchor for three splits: {total.tolist()}')
    rng=random.Random(11); best=None
    for _ in range(5000):
        order=keys.copy(); rng.shuffle(order)
        n=len(order); nv=max(1,round(.25*n)); nt=max(1,round(.25*n))
        parts=[order[nv+nt:],order[:nv],order[nv:nv+nt]]
        cc=np.array([sum((counts[k] for k in p),np.zeros(3,dtype=int)) for p in parts])
        if np.min(cc)<20: continue
        score=float(np.abs(cc/total-np.array([[.5],[.25],[.25]])).sum())
        if best is None or score<best[0]: best=(score,parts)
    if best is None: raise ValueError('No position-disjoint split with >=20 windows per anchor and split')
    return {k:s for s,p in zip(SPLITS,best[1]) for k in p}


def convert(archive,out,max_windows=1000):
    if max_windows<20: raise ValueError('max-windows must be >=20')
    out.parent.mkdir(parents=True,exist_ok=True)
    groups=defaultdict(list); skips=Counter(); counts=Counter()
    with zipfile.ZipFile(archive) as arc:
        names=sorted(arc.namelist()); dw=[n for n in names if '/dw1000/' in '/'+n.lower()]
        gt={}
        for kind in ('anchors','points'):
            matches=[n for n in names if n.lower().endswith(f'/groundtruth/{kind}.csv')]
            if len(matches)!=1: raise ValueError(f'Expected one {kind}.csv')
            gt[kind]=table(arc,matches[0],kind)
        anchors,points=gt['anchors'],gt['points']
        if not all(a in anchors for a in ANCHORS): raise ValueError('A1-A3 missing in ground truth')
        dims={len(v) for v in [*anchors.values(),*points.values()]}
        if len(dims)!=1: raise ValueError('Anchor and point coordinate dimensions differ')
        calibration=validate_calibration(arc,dw)
        print('DS-TWR calibration:',calibration,flush=True)
        captures=[n for n in dw if re.search(r'/(lab|corridor)/[^/]+_id\d+\.txt$',n,re.I)]
        for i,name in enumerate(captures,1):
            m=re.search(r'/(lab|corridor)/[^/]+_id(\d+)\.txt$',name,re.I); point=int(m[2]); windows=defaultdict(list)
            if point not in points: raise ValueError(f'No ground truth for point {point}')
            position=tuple(points[point].tolist())
            for seq,line in enumerate(arc.read(name).decode('utf-8').splitlines()):
                try: r=record(line); a=anchor_id(r['Anc'])
                except (ValueError,KeyError,TypeError,OverflowError): skips['invalid_record']+=1;windows.clear();continue
                if a not in ANCHORS: continue
                try:
                    z=measured_range(r); p=aligned_cir(r); y=float(np.linalg.norm(points[point]-anchors[a]))
                    if not .03<y<100: raise ValueError('invalid truth')
                except (ValueError,KeyError,TypeError,OverflowError): skips['invalid_packet']+=1;windows[a]=[];continue
                w=windows[a];w.append(p)
                if len(w)==8:
                    groups[position].append({'schema':'active-ufusepf-residual-v2','source':DOI,'session':'valencia-position-'+','.join(map(str,position)),'anchor':ANCHORS.index(a),'range_m':z,'truth_m':y,'cir_window':w.copy(),'source_file':name,'source_row':seq,'source_anchor':a,'source_point':point});w.clear()
            print(f'Valencia capture {i}/{len(captures)} | windows={sum(map(len,groups.values()))}',flush=True)
    mapping=assign(groups); tmp=out.with_suffix('.part')
    with tmp.open('w') as f:
        for k,rows in sorted(groups.items()):
            for r in rows:
                s=mapping[k];a=r['anchor']
                if counts[s,a]>=max_windows: continue
                r['split']=s;f.write(json.dumps(r,separators=(',',':'),allow_nan=False)+'\n');counts[s,a]+=1
    if any(counts[s,a]<20 for s in SPLITS for a in range(3)): raise ValueError('Insufficient split windows')
    tmp.replace(out)
    audit={'doi':DOI,'archive_md5':digest(archive),'archive_bytes':archive.stat().st_size,'chipset':'DW1000','anchors':list(ANCHORS),'source_files':len(captures),'counts':{f'{s}/A{a+1}':v for (s,a),v in counts.items()},'skips':dict(skips),'split':'position-disjoint, deterministic 50/25/25 target proportions; no model-based selection','positions_per_split':dict(Counter(mapping.values())),'geometry_dimensions':next(iter(dims)),'calibration':calibration,'window':'8 ordered valid packets of same link in one capture, 128 measured samples from fractional FP','scope':'external measured range correction; live hardware transfer not verified'}
    out.with_suffix('.audit.json').write_text(json.dumps(audit,indent=2));print(json.dumps(audit,indent=2),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cache',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--max-windows',type=int,default=1000);p.add_argument('--archive',type=Path);a=p.parse_args();archive=a.archive or download(a.cache)
    if archive.stat().st_size>MAX_BYTES or digest(archive)!=MD5: raise ValueError('Expected official pinned Valencia archive')
    convert(archive,a.output,a.max_windows)

"""Valencia DW1000 real measurements, Zenodo 22690295 (CC BY 4.0).
Raw schema: https://github.com/JCSantamariaP/uwb-cir-evaluation/blob/main/code/build_cir_dataset.py
No fabricated ranges, packets, labels or padding. Fail closed on unsupported data.
"""
import argparse, csv, hashlib, io, json, math, random, re, zipfile, traceback, unicodedata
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
    if isinstance(v,str): v=re.sub(r'^(?:idA|anchor|ancla|A)\s*','',v.strip(),flags=re.I)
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
    line=line.strip()
    try: return json.loads(line)
    except json.JSONDecodeError:
        # Only the documented missing closing bracket, never repair truncated samples.
        fixed=re.sub(r'(-?\d+)\}\s*$',r'\1]}',line)
        if fixed==line: raise
        return json.loads(fixed)


def normkey(s):
    s=unicodedata.normalize('NFKD',s.lower())
    return re.sub(r'[^a-z0-9]','',s)


def scenario_name(value):
    key=normkey(str(value or ''))
    if key in ('lab','laboratory','laboratorio'): return 'lab'
    if key in ('corridor','hallway','pasillo','corredor'): return 'corridor'
    if not key: return None
    # Retain other named scenarios (e.g. calibration); never match them to lab/corridor.
    return key


def lookup(table_data, scenario, ident, kind):
    key=(scenario,ident)
    if key in table_data: return table_data[key]
    if (None,ident) in table_data: return table_data[None,ident]
    raise ValueError(f'No {kind} ground truth for scenario={scenario!r}, id={ident}; available={sorted(str(k) for k in table_data)}')


def table(arc, name, kind):
    text=arc.read(name).decode('utf-8-sig')
    try: delim=csv.Sniffer().sniff(text[:4096],delimiters=',;\t').delimiter
    except csv.Error:
        header=text.splitlines()[0] if text.splitlines() else ''
        delim=max((',', ';', '\t'),key=header.count)
        if not header.count(delim): raise ValueError(f'Cannot identify {kind} delimiter: {header!r}')
    reader=csv.DictReader(io.StringIO(text),delimiter=delim)
    fields={normkey(k):k for k in reader.fieldnames or []}
    def col(*aliases, optional=False):
        for a in aliases:
            if a in fields: return fields[a]
        if optional: return None
        raise ValueError(f'Unsupported {kind} ground-truth header: {reader.fieldnames}; missing {aliases}')
    print(f'{kind} CSV {name}: columns={reader.fieldnames}',flush=True)
    ident=col('id','anchorid','idanchor','idancla','anclaid','anchor','ancla','ida','pointid','idpoint','idpunto','puntoid','point','punto','idp','idpos','idposition','positionid','posicion','idposicion','posicionid','name','nombre','anc','anclaid','idpunto','puntoid')
    def axis(a, optional=False):
        for unit,factor in (('mm',.001),('cm',.01),('m',1.),('',1.)):
            key=col(a+unit,'coord'+a+unit,a+'coord'+unit,'coordenada'+a+unit,'position'+a+unit,a+'position'+unit,a+'metros' if unit=='m' else a+'_'+unit,a+'meters' if unit=='m' else a+'_'+unit,optional=True)
            if key is not None: return key,factor
        if a=='z':
            for key,factor in (('heightm',1.),('heightcm',.01),('heightmm',.001),('height',1.),('altura',1.),('alturam',1.),('alturacm',.01)):
                if key in fields: return fields[key],factor
        if optional: return None
        raise ValueError(f'Missing {a} coordinate in {kind}: {reader.fieldnames}')
    scenario_col=col('scenario','escenario','environment','entorno','scene','room',optional=True)
    axes=[axis('x'),axis('y')]
    z=axis('z',optional=True)
    if z: axes.append(z)
    result={}
    for row in reader:
        if not any(v and str(v).strip() for v in row.values()): continue
        k=anchor_id(row[ident]) if kind=='anchors' else integer(re.sub(r'^(?:id(?:P)?|P(?:oint|unto)?)\s*','',row[ident].strip(),flags=re.I))
        k=(scenario_name(row.get(scenario_col)) if scenario_col else None,k)
        p=np.array([float(row[a].strip().replace(',','.'))*factor for a,factor in axes])
        if not np.isfinite(p).all(): raise ValueError('Nonfinite ground truth')
        if k in result and not np.array_equal(result[k],p): raise ValueError(f'Ambiguous {kind} id {k}')
        result[k]=p
    return result


def ground_truth_distance(point, anchor):
    """Match the available geometry without inventing a tag height.

    For the official Valencia archive the tag points are x/y only. Use the
    horizontal target expected by the deployed 2-D particle filter, NOT a
    claimed three-dimensional propagation distance. Preserve full 3-D labels
    when both input tables actually supply three coordinates.
    """
    point, anchor = np.asarray(point), np.asarray(anchor)
    if point.shape not in ((2,), (3,)) or anchor.shape not in ((2,), (3,)):
        raise ValueError('Unsupported ground-truth coordinate shape')
    if not np.isfinite(point).all() or not np.isfinite(anchor).all():
        raise ValueError('Nonfinite ground truth')
    if point.shape == anchor.shape == (3,):
        return float(np.linalg.norm(point-anchor)), 'euclidean_3d'
    return float(np.linalg.norm(point[:2]-anchor[:2])), 'horizontal_xy'


def validate_calibration(arc,names):
    values=defaultdict(list); rejected=Counter(); files=0
    for name in names:
        m=re.search(r'/calibration_anc0/[^/]*idA0_(\d+(?:\.\d+)?)m\.txt$', '/'+name,re.I)
        if not m: continue
        distance=float(m[1]); files+=1
        for line in arc.read(name).decode('utf-8-sig',errors='replace').splitlines():
            if not line.strip(): continue
            try: values[distance].append(measured_range(record(line)))
            except (ValueError,KeyError,TypeError,OverflowError) as e: rejected[f'{type(e).__name__}: {str(e)[:120]}']+=1
    print(f'Calibration: {files} captures; valid packets by distance={dict((d,len(v)) for d,v in values.items())}; rejected={dict(rejected)}',flush=True)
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
    groups=defaultdict(list); dense=defaultdict(list); skips=Counter(); counts=Counter(); valid_packets=Counter()
    with zipfile.ZipFile(archive) as arc:
        names=sorted(arc.namelist()); dw=[n for n in names if '/dw1000/' in '/'+n.lower()]
        print(f'Archive entries={len(names)}; DW1000 entries={len(dw)}',flush=True)
        gt={}
        for kind in ('anchors','points'):
            matches=[n for n in names if n.lower().endswith(f'/groundtruth/{kind}.csv')]
            if len(matches)!=1: raise ValueError(f'Expected one {kind}.csv')
            gt[kind]=table(arc,matches[0],kind)
        anchors,points=gt['anchors'],gt['points']
        print(f'Ground truth: anchor keys={sorted(map(str,anchors))}; points={len(points)}',flush=True)
        dims=set(); target_geometries=set()
        print('Anchor geometry:', {str(k):v.tolist() for k,v in anchors.items()},flush=True)
        calibration=validate_calibration(arc,dw)
        print('DS-TWR calibration:',calibration,flush=True)
        captures=[n for n in dw if re.search(r'/(lab|corridor)/[^/]+_id\d+\.txt$',n,re.I)]
        if not captures: raise ValueError('No DW1000 lab/corridor captures matched')
        for i,name in enumerate(captures,1):
            m=re.search(r'/(lab|corridor)/[^/]+_id(\d+)\.txt$',name,re.I); scenario=m[1].lower(); point=int(m[2]); windows=defaultdict(list); run_lengths=defaultdict(int)
            if arc.getinfo(name).file_size==0:
                skips['empty_capture']+=1; continue
            point_xyz=lookup(points,scenario,point,'point')
            # Same physical coordinates within a scenario must stay in one partition,
            # even if orientation or measurement-point ID changes.
            position=(scenario,*point_xyz.tolist())
            for seq,line in enumerate(arc.read(name).decode('utf-8-sig',errors='replace').splitlines()):
                if not line.strip(): continue
                try: r=record(line); a=anchor_id(r['Anc'])
                except (ValueError,KeyError,TypeError,OverflowError) as e:
                    skips['invalid_record:'+type(e).__name__+':'+str(e)[:100]]+=1;windows.clear();run_lengths.clear();continue
                if a not in ANCHORS: continue
                try:
                    anchor_xyz=lookup(anchors,scenario,a,'anchor')
                    y, target_geometry = ground_truth_distance(point_xyz, anchor_xyz)
                    z=measured_range(r); p=aligned_cir(r)
                    if not .03<y<100: raise ValueError('invalid truth')
                except (ValueError,KeyError,TypeError,OverflowError) as e:
                    skips['invalid_packet:'+type(e).__name__+':'+str(e)[:100]]+=1;windows[a]=[];run_lengths[a]=0;continue
                dims.add(2 if target_geometry=='horizontal_xy' else 3); target_geometries.add(target_geometry); valid_packets[a]+=1; run_lengths[a]+=1
                w=windows[a];w.append(p)
                if len(w)>8: del w[0]
                if len(w)==8:
                    row={'schema':'active-ufusepf-residual-v2','source':DOI,'session':'valencia-position-'+','.join(map(str,position)),'anchor':ANCHORS.index(a),'range_m':z,'truth_m':y,'target_geometry':target_geometry,'cir_window':w.copy(),'source_file':name,'source_row':seq,'source_anchor':a,'source_point':point,'source_scenario':scenario}
                    dense[position].append(row)
                    if run_lengths[a]%8==0: groups[position].append(row)
            print(f'Valencia capture {i}/{len(captures)} | nonoverlap={sum(map(len,groups.values()))} | sliding={sum(map(len,dense.values()))}',flush=True)
    print(f'Valid packets per physical anchor: {dict(valid_packets)}; rejection counts: {dict(skips)}',flush=True)
    if not valid_packets:
        raise ValueError(f'No valid measured packets; first rejection categories: {dict(skips.most_common(8))}')
    if len(target_geometries)!=1:
        raise ValueError(f'Mixed target geometries in one training dataset: {sorted(target_geometries)}')
    stride=8
    try: mapping=assign(groups)
    except ValueError as e:
        print(f'Non-overlap split unavailable: {e}. Trying stride-1 measured windows, still position-disjoint.',flush=True)
        groups=dense; stride=1; mapping=assign(groups)
    print(f'Selected stride={stride}; positions per split={dict(Counter(mapping.values()))}',flush=True)
    tmp=out.with_suffix('.part')
    with tmp.open('w') as f:
        for k,rows in sorted(groups.items()):
            for r in rows:
                s=mapping[k];a=r['anchor']
                if counts[s,a]>=max_windows: continue
                r['split']=s;f.write(json.dumps(r,separators=(',',':'),allow_nan=False)+'\n');counts[s,a]+=1
    if any(counts[s,a]<20 for s in SPLITS for a in range(3)): raise ValueError('Insufficient split windows')
    tmp.replace(out)
    audit={'doi':DOI,'archive_md5':digest(archive),'archive_bytes':archive.stat().st_size,'chipset':'DW1000','anchors':list(ANCHORS),'source_files':len(captures),'counts':{f'{s}/A{a+1}':v for (s,a),v in counts.items()},'skips':dict(skips),'valid_packets_per_anchor':dict(valid_packets),'window_stride_packets':stride,'overlapping_windows':stride<8,'split':'position-disjoint, deterministic 50/25/25 target proportions; no model-based selection','positions_per_split':dict(Counter(mapping.values())),'geometry_dimensions':next(iter(dims)) if len(dims)==1 else sorted(dims),'target_geometry':next(iter(target_geometries)),'target_geometry_note':'Horizontal x/y target for 2-D PF when tag height is unavailable; raw DS-TWR slant range remains measured, not projected. No inferred height.' if 'horizontal_xy' in target_geometries else '3-D Euclidean target from supplied coordinates','ground_truth_key':'scenario + numeric ID; unscoped fallback only if table explicitly unscoped','calibration':calibration,'window':'8 ordered valid packets of same link in one capture, 128 measured samples from fractional FP; stride recorded separately; overlapping windows are not independent observations','scope':'external measured range correction; live hardware transfer not verified'}
    out.with_suffix('.audit.json').write_text(json.dumps(audit,indent=2));print(json.dumps(audit,indent=2),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cache',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--max-windows',type=int,default=1000);p.add_argument('--archive',type=Path);a=p.parse_args()
    try:
        archive=a.archive or download(a.cache)
        if archive.stat().st_size>MAX_BYTES or digest(archive)!=MD5: raise ValueError('Expected official pinned Valencia archive')
        with zipfile.ZipFile(archive) as arc:
            info={}
            for name in arc.namelist():
                if name.lower().endswith(('/groundtruth/anchors.csv','/groundtruth/points.csv')):
                    info[name]=arc.read(name).decode('utf-8-sig',errors='replace')
            (a.cache/'valencia_ground_truth.json').write_text(json.dumps(info,indent=2),encoding='utf-8')
        convert(archive,a.output,a.max_windows)
    except Exception:
        a.cache.mkdir(parents=True,exist_ok=True)
        (a.cache/'valencia_conversion_error.txt').write_text(traceback.format_exc(),encoding='utf-8')
        raise
    else:
        (a.cache/'valencia_conversion_error.txt').unlink(missing_ok=True)

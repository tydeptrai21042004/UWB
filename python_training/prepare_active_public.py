"""Download and convert Bregar (2023), DOI 10.5281/zenodo.8280736 (CC BY 4.0).
Research pretraining: channel 5, A1–A3, split by environment, 8 ordered real packets
per fixed position/link. No padding or fabricated variance. Archive streamed in place.
"""
import argparse,csv,hashlib,io,json,math,re,zipfile
from pathlib import Path
from collections import Counter
import numpy as np
import requests
URL='https://zenodo.org/records/8280736/files/data_set.zip?download=1'
MD5='030cce5aadeab7b1b3dbd6901a49bfc2'
DOI='10.5281/zenodo.8280736'
FIELDS='TAG_ID ANCHOR_ID X_TAG Y_TAG Z_TAG X_ANCHOR Y_ANCHOR Z_ANCHOR NLOS RANGE FP_INDEX RSS RSS_FP FP_POINT1 FP_POINT2 FP_POINT3 STDEV_NOISE CIR_POWER MAX_NOISE RXPACC CHANNEL_NUMBER FRAME_LENGTH PREAMBLE_LENGTH BITRATE PRFR PREAMBLE_CODE CIR'.split()

def header_layout(fields):
    # Zenodo documents that RANGE is present in the data but omitted in the header.
    # Only repair this specific known schema; do not guess arbitrary CSV layouts.
    if 'TAG_ID' not in fields:raise ValueError('missing TAG_ID')
    offset=fields.index('TAG_ID')
    if offset not in (0,1):raise ValueError('unexpected leading columns')
    prefix=fields[offset:]
    missing=FIELDS[:9]+FIELDS[10:]
    for expected,layout in ((FIELDS,'complete'),(missing,'range_header_omitted')):
        # CIR may be represented by multiple header cells; only validate metadata.
        metadata=expected[:-1]
        if prefix[:len(metadata)]==metadata:
            return offset,layout
    raise ValueError('unknown metadata layout')

def digest(path):
    h=hashlib.md5()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()

def download(cache):
    cache.mkdir(parents=True,exist_ok=True);p=cache/'data_set.zip'
    if p.exists() and digest(p)==MD5:return p
    tmp=p.with_suffix('.part')
    with requests.get(URL,stream=True,timeout=(30,120)) as r:
        r.raise_for_status()
        with tmp.open('wb') as f:
            for b in r.iter_content(4*1024*1024):
                if b:f.write(b)
    if digest(tmp)!=MD5:raise ValueError('Zenodo archive checksum mismatch')
    tmp.replace(p);return p

def packet(row,offset):
    # Documented order: TAG_ID, ANCHOR_ID, XYZ_TAG, XYZ_ANCHOR, NLOS, RANGE,
    # FP_INDEX, ... PREAMBLE_CODE, CIR. RANGE may be omitted from the header only.
    r=row[offset:];z=float(r[9]);fp=float(r[10]);xyz=np.array([float(v) for v in r[2:8]])
    if r[8].strip().lower() not in ('true','false','0','1','0.0','1.0') or float(r[20])!=5:raise ValueError('unexpected NLOS/channel fields')
    truth=float(np.linalg.norm(xyz[:3]-xyz[3:]));
    if not (.03<z<100 and .03<truth<100 and math.isfinite(fp)):raise ValueError('range')
    vals=r[26:];
    if len(vals)==1:vals=re.split(r'[\s,;]+',vals[0].strip('[] '))
    # Complex-valued CIR, not I/Q interleaved or a pre-cropped unknown grid.
    first=int(math.floor(fp));frac=fp-first
    if first<1 or first+128>=min(992,len(vals)):raise ValueError('unsupported CIR/FP grid')
    a=np.array([abs(complex(v.strip().replace(' ','').replace('i','j'))) for v in vals[first:first+129]],dtype=np.float64)
    p=(1-frac)*a[:-1]+frac*a[1:];peak=p.max()
    if not np.isfinite(p).all() or peak<=0:raise ValueError('CIR')
    return z,truth,(p/peak).tolist()

def convert(archive,out,max_windows=3000):
    counts=Counter();skips=Counter();layouts=Counter();files=0;out.parent.mkdir(parents=True,exist_ok=True);tmp=out.with_suffix('.part')
    with zipfile.ZipFile(archive) as arc,tmp.open('w') as f:
        for name in sorted(arc.namelist()):
            m=re.search(r'(?:^|/)(?:location|environment)([0-3])/data/[^/]+/ch5_A([1-3])\.csv$',name,re.I)
            if not m or '/raw_data/' not in '/'+name:continue
            env,anchor=int(m[1]),int(m[2])-1;split=('train','train','val','test')[env]
            if counts[split,anchor]>=max_windows:continue
            files+=1;window=[]
            with arc.open(name) as raw:
                stream=io.TextIOWrapper(raw,encoding='utf-8-sig',errors='strict');version=stream.readline();header=stream.readline();delim=';' if header.count(';')>header.count(',') else ','
                fields=[v.strip().upper() for v in next(csv.reader([header],delimiter=delim))]
                try:offset,layout=header_layout(fields)
                except ValueError as error:raise ValueError(f'Unknown source CSV header in {name}: {header[:300]}') from error
                layouts[layout]+=1
                for seq,row in enumerate(csv.reader(stream,delimiter=delim)):
                    if counts[split,anchor]>=max_windows:break
                    try:
                        # Retain the original supported row offsets. The missing
                        # header does not remove or shift any actual row values.
                        try:z,y,c=packet(row,offset)
                        except (ValueError,IndexError,TypeError):
                            if offset!=0 or not row or not re.fullmatch(r'\d+',row[0].strip()):raise
                            z,y,c=packet(row,offset+1)
                    except (ValueError,IndexError,TypeError,OverflowError):skips['invalid_packet']+=1;window=[];continue
                    window.append(c)
                    if len(window)==8:
                        f.write(json.dumps({'schema':'active-ufusepf-residual-v2','source':DOI,'session':f'bregar-env{env}','split':split,'anchor':anchor,'range_m':z,'truth_m':y,'cir_window':window,'source_file':name,'source_row':seq},separators=(',',':'))+'\n');counts[split,anchor]+=1;window=[]
    if any(counts[s,i]<20 for s in ('train','val','test') for i in range(3)):
        raise ValueError(f'Insufficient compatible source windows: {dict(counts)}; skipped={dict(skips)}. No padding or fake measurements.')
    tmp.replace(out);audit={'doi':DOI,'archive_md5':MD5,'source_files':files,'counts':{f'{s}/A{i+1}':v for (s,i),v in counts.items()},'skips':dict(skips),'header_layouts':dict(layouts),'split':'environment 0/1 train; 2 validation; 3 test','channel':5,'window':'8 sequential rows within one fixed point and link; 128 samples from fractional first path','scope':'external measured research pretraining; hardware transfer not verified'};out.with_suffix('.audit.json').write_text(json.dumps(audit,indent=2));print(json.dumps(audit,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cache',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--max-windows',type=int,default=3000);p.add_argument('--archive',type=Path);a=p.parse_args();convert(a.archive or download(a.cache),a.output,a.max_windows)

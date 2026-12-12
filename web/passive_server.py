"""Offline UDP CIR gateway + HTTP dashboard. One scheduler, no anchor coordinator."""
import argparse, collections, itertools, json, os, secrets, socket, struct, threading, time
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import numpy as np
import torch
from passive_model import PassiveModel, PassivePF, C
ROOT=Path(__file__).resolve().parent
IDS=(0,1,2,4); PAIRS=list(itertools.combinations(range(4),2)); BINS=128; STEP=1e9/998.4e6; GRID=np.arange(BINS)*STEP
PACKET=struct.Struct('<4sIBBH128f'); SLOT=.12; WINDOW=8; BG_COUNT=30; OFFLINE=2.5
class Gateway:
    def __init__(self,geometry,model=None,background_path=None):
        self.a=np.asarray(geometry['anchors'],float); self.b=np.asarray(geometry['bounds_xy'],float)
        if geometry['node_ids']!=list(IDS) or self.a.shape!=(4,2) or self.b.shape!=(2,2) or not np.isfinite(self.a).all() or not np.isfinite(self.b).all() or np.any(self.b[:,0]>=self.b[:,1]) or np.linalg.matrix_rank(self.a-self.a.mean(0))<2: raise ValueError('Invalid geometry')
        if any(np.linalg.matrix_rank(self.a[list(t)]-self.a[list(t)].mean(0))<2 for t in itertools.combinations(range(4),3)): raise ValueError('Every surviving triple must be noncollinear')
        self.model=model; self.pf=PassivePF(self.a,self.b); self.peers={}; self.seen={}; self.rings={p:collections.deque(maxlen=WINDOW) for p in PAIRS}; self.bg={}; self.cal=None; self.history=collections.deque(maxlen=1000); self.last=None; self.last_at=None; self.lock=threading.RLock(); self.state={'status':'waiting','position':None,'links':[]}; self.seq=secrets.randbits(31); self.pending=None; self.session=secrets.randbits(31)+1; self.feedback_seq=0
        self.background_path=Path(background_path) if background_path else None
        if self.background_path and self.background_path.exists():
            try:
                z=np.load(self.background_path,allow_pickle=False)
                if np.array_equal(z['anchors'],self.a) and z['profiles'].shape==(6,2,BINS) and np.isfinite(z['profiles']).all() and np.all(z['profiles']>=0): self.bg=dict(zip(PAIRS,z['profiles']))
            except (OSError,ValueError,KeyError): pass
    def save_background(self):
        if self.background_path:
            self.background_path.parent.mkdir(parents=True,exist_ok=True)
            tmp=self.background_path.with_suffix('.tmp')
            with tmp.open('wb') as f: np.savez(f,anchors=self.a,profiles=np.stack([self.bg[p] for p in PAIRS]))
            os.replace(tmp,self.background_path)
    def calibrate(self):
        with self.lock:
            if self.background_path: self.background_path.unlink(missing_ok=True)
            self.cal={p:collections.deque(maxlen=BG_COUNT) for p in PAIRS}; self.bg.clear(); self.last=None; self.last_at=None; self.history.clear(); self.pf.reset()
            for r in self.rings.values(): r.clear()
    def ingest(self,packet,addr,now):
        with self.lock:
            if packet.startswith(b'HELLO,'):
                try: i=int(packet[6:]); assert i in IDS
                except (ValueError,AssertionError): return None
                self.peers[i]=addr; self.seen[i]=now; return None
            if len(packet)!=PACKET.size or self.pending is None: return None
            magic,seq,i,j,count,*samples=PACKET.unpack(packet)
            if magic!=b'CIR1' or count!=BINS or (seq,i,j)!=self.pending or self.peers.get(j)!=addr: return None
            a=np.asarray(samples,float)
            if not np.isfinite(a).all() or np.any(a<0) or np.max(a)<=0: return None
            self.seen[j]=now; self.pending=None
            return (IDS.index(i),IDS.index(j)),a
    def update(self,frames,now):
        with self.lock:
            online=[i for i in IDS if now-self.seen.get(i,-1e9)<OFFLINE]
            for p in PAIRS:
                if p not in frames:
                    self.rings[p].clear()
                    if self.cal is not None and p not in self.bg: self.cal[p].clear()
                    continue
                a=frames[p]; self.rings[p].append(a)
                if self.cal is not None and p not in self.bg:
                    self.cal[p].append(a)
                    if len(self.cal[p])==BG_COUNT:
                        arr=np.stack(self.cal[p]); self.bg[p]=(arr.mean(0),arr.var(0))
            if self.cal is not None and len(self.bg)==6: self.save_background(); self.cal=None
            valid=[p for p in PAIRS if p in frames and p in self.bg and len(self.rings[p])==WINDOW and all(IDS[i] in online for i in p)]
            status='waiting for calibrated CIR'; position=None; unc=None; links=[]
            if self.cal is not None: status='calibrating: keep room empty'
            elif self.model is None: status='weights missing or invalid'
            elif len(valid)>=3 and len(set(itertools.chain.from_iterable(valid)))>=3:
                profiles=[np.stack([frames[p],self.bg[p][0],np.var(np.stack(self.rings[p]),axis=0),self.bg[p][1]]) for p in valid]
                delay,scale,q=self.model.predict(profiles,GRID); obs=[]
                for (i,j),d,s,w in zip(valid,delay,scale,q):
                    if not np.isfinite(d) or not np.isfinite(s) or d<0 or d>self.model.end or s<=0: continue
                    total=float(d+np.linalg.norm(self.a[i]-self.a[j])/C); obs.append((i,j,total,float(s))); links.append({'id':f'{IDS[i]}–{IDS[j]}','tof_ns':total,'scale_ns':float(s),'cir_weight':float(w[0])})
                if len(obs)>=3 and len({i for x in obs for i in x[:2]})>=3:
                    if self.last_at is None or now-self.last_at>5: self.pf.reset()
                    position,unc=self.pf.update(obs,.72 if self.last_at is None else now-self.last_at); self.last=position; self.last_at=now; self.history.append(position); status='normal' if len(obs)==6 else 'degraded'
                else: status='insufficient valid predictions'
            elif self.bg: status='insufficient fresh links'
            self.state={'status':status,'position':position,'uncertainty_m':unc,'last_known':self.last,'last_age_s':None if self.last_at is None else now-self.last_at,'online':online,'links':links,'calibrated_links':len(self.bg),'calibration_progress':{f'{IDS[i]}–{IDS[j]}':len(self.cal[(i,j)]) for i,j in PAIRS} if self.cal is not None else None,'history':list(self.history),'anchors':self.a.tolist(),'bounds':self.b.tolist(),'model':None if self.model is None else self.model.manifest,'updated':time.time()}
    def loop(self,sock):
        while True:
            frames={}
            for i,j in PAIRS:
                self.seq=(self.seq+1)&0xffffffff; now=time.monotonic(); deadline=now+SLOT
                with self.lock:
                    tx,rx=IDS[i],IDS[j]; self.pending=(self.seq,tx,rx)
                    if tx in self.peers and rx in self.peers and all(now-self.seen.get(k,-1e9)<OFFLINE for k in (tx,rx)):
                        try: sock.sendto(f'P,{self.seq},{rx}'.encode(),self.peers[tx])
                        except OSError: pass
                while time.monotonic()<deadline:
                    sock.settimeout(max(.001,deadline-time.monotonic()))
                    try: packet,addr=sock.recvfrom(2048)
                    except socket.timeout: break
                    result=self.ingest(packet,addr,time.monotonic())
                    if result is not None: frames[result[0]]=result[1]
                with self.lock: self.pending=None
            try:
                self.update(frames,time.monotonic())
                with self.lock:
                    self.feedback_seq=(self.feedback_seq+1)&0xffffffff; st=self.state; pos=st['position'] or [0,0]; status=1 if st['status']=='normal' else 2 if st['status']=='degraded' else 3 if self.cal is not None else 4
                    msg=f"S,1,{self.session},{self.feedback_seq},1,0,{status},{int(self.model is not None and self.model.manifest['provenance']=='synthetic')},{pos[0]:.4f},{pos[1]:.4f},-1,{len(st['links'])},{st['uncertainty_m'] if st['uncertainty_m'] is not None else -1:.4f}".encode()
                    for i in st['online']:
                        try: sock.sendto(msg,self.peers[i])
                        except OSError: pass
            except Exception as e:
                with self.lock: self.state={'status':'inference error: '+str(e),'position':None,'updated':time.time()}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--host',default='0.0.0.0'); p.add_argument('--port',type=int,default=8000); p.add_argument('--udp-port',type=int,default=9000); p.add_argument('--geometry',type=Path,default=ROOT/'passive_geometry.json'); p.add_argument('--weights',type=Path,default=ROOT/'weights/passive'); p.add_argument('--background',type=Path,default=ROOT/'local_data/background.npz'); p.add_argument('--allow-synthetic',action='store_true'); a=p.parse_args(); torch.set_num_threads(2)
    try: model=PassiveModel(a.weights,a.allow_synthetic); error=None
    except Exception as e: model=None; error=str(e); print('Model not loaded:',error,flush=True)
    g=Gateway(json.loads(a.geometry.read_text()),model,a.background); s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.bind((a.host,a.udp_port)); threading.Thread(target=g.loop,args=(s,),daemon=True).start()
    class Handler(BaseHTTPRequestHandler):
        def reply(self,body,mime='application/json',code=200):
            self.send_response(code); self.send_header('Content-Type',mime); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
        def do_GET(self):
            if self.path=='/api/state':
                with g.lock: data=dict(g.state,weight_error=error)
                self.reply(json.dumps(data,allow_nan=False).encode()); return
            if self.path in ('/','/index.html','/app.js','/style.css'):
                name='index.html' if self.path=='/' else self.path[1:]; self.reply((ROOT/'passive_public'/name).read_bytes(),{'index.html':'text/html; charset=utf-8','app.js':'text/javascript','style.css':'text/css'}[name]); return
            self.reply(b'{}',code=404)
        def do_POST(self):
            if self.path=='/api/calibrate': g.calibrate(); self.reply(b'{"ok":true}'); return
            self.reply(b'{}',code=404)
    print(f'Local dashboard: http://localhost:{a.port}; UDP {a.udp_port}',flush=True); ThreadingHTTPServer((a.host,a.port),Handler).serve_forever()
if __name__=='__main__': main()

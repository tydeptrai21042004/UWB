import {createServer} from 'node:http';
import {createSocket} from 'node:dgram';
import {readFileSync, mkdirSync, writeFileSync, renameSync} from 'node:fs';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {parseArgs} from 'node:util';
import {randomInt,timingSafeEqual} from 'node:crypto';
import {Model,Tracker,RNG,IDS,TAG_LINKS,ANCHOR_LINKS,key,norm} from './lib/engine.ts';
import type {XY,Mode,Raw} from './lib/engine.ts';
import {hello,rangeReport,feedback} from './lib/protocol.ts';
import {appendHistory} from './lib/history.ts';
const root=dirname(fileURLToPath(import.meta.url));
const {values:v}=parseArgs({options:{mode:{type:'string',default:'replay'},'active-geometry':{type:'string',default:'fixed'},geometry:{type:'string',default:resolve(root,'geometry.example.json')},weights:{type:'string',default:resolve(root,'weights/active.json')},'state-file':{type:'string',default:resolve(root,'runtime/state.json')},'history-file':{type:'string'},'history-max-bytes':{type:'string',default:'5242880'},'no-history':{type:'boolean',default:false},'udp-port':{type:'string',default:'9000'},port:{type:'string',default:'8000'},host:{type:'string',default:'127.0.0.1'},'slot-ms':{type:'string',default:'60'},'allow-synthetic-live':{type:'boolean',default:false},origin:{type:'string',multiple:true,default:[]},'viewer-token':{type:'string',default:process.env.UWB_VIEW_TOKEN||''}}});
const int=(s:string,min:number,max:number)=>{const x=Number(s);if(!Number.isInteger(x)||x<min||x>max)throw Error('Invalid numeric configuration '+s);return x;};
const slotMs=int(v['slot-ms']!,60,2000),udpPort=int(v['udp-port']!,1,65535),port=int(v.port!,1,65535),mode=v.mode!,geometryMode=v['active-geometry'] as Mode;
const statePath=resolve(v['state-file']!),historyPath=resolve(v['history-file']??resolve(dirname(statePath),'history.jsonl')),historyMax=int(v['history-max-bytes']!,1024,100*1024*1024);
if(!v['no-history']&&[historyPath,historyPath+'.1'].some(p=>p===statePath||p===statePath+'.tmp'))throw Error('History and state files must be separate');
if(!['active','replay'].includes(mode))throw Error('Expected --mode active or replay');
const model=new Model(JSON.parse(readFileSync(v.weights!,'utf8'))),g=JSON.parse(readFileSync(v.geometry!,'utf8'));
if(JSON.stringify(g.anchor_ids)!=='[0,1,2]'||g.tag_id!==4||!Array.isArray(g.bounds_xy)||g.bounds_xy.length!==2||!g.bounds_xy.every((p:any)=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite)&&p[1]>p[0]))throw Error('Invalid geometry schema');
if(mode==='active'&&model.meta.provenance==='synthetic'&&!v['allow-synthetic-live'])throw Error('Synthetic weights are diagnostic only; pass --allow-synthetic-live or use measured weights');
const tracker=new Tracker(model,g.anchors,geometryMode),pairs=geometryMode==='fixed'?TAG_LINKS:[...TAG_LINKS,...ANCHOR_LINKS],frame=geometryMode==='relative'?'relative':'room',session=randomInt(1,2**31),nodes=new Map<number,{address:string,port:number,seen:number}>(),acks=new Map<number,{seq:number,seen:number}>();
const clock=()=>performance.now()/1000;let fs=0,seq=randomInt(1,2**30),trajectory:XY[]=[],state:any={status:'starting',position:null,anchors:g.anchors,links:[],particles:[],updated:null,uncertainty_m:null},lastSave=0,errorSum=0,errorN=0,cycles=0,missed=0,invalidPackets=0,acceptedReports=0;
function snapshot(){let s={...state,trajectory:[...trajectory],mode,frame,geometry_mode:geometryMode,provenance:model.meta.provenance,model_format:model.meta.format,model_method:model.meta.format===2?'U-FusePF active scalar-range adaptation':'legacy range calibration',data_source:mode==='replay'?'synthetic-replay':'live-ranging',anchor_ids:[0,1,2],tag_id:4,bounds:g.bounds_xy,expected_links:pairs.length,nodes:IDS.filter(i=>nodes.has(i)&&clock()-nodes.get(i)!.seen<3),oled_feedback:Object.fromEntries(IDS.map(i=>[i,{acknowledged:nodes.has(i)&&clock()-nodes.get(i)!.seen<3&&acks.has(i)&&clock()-acks.get(i)!.seen<3&&((fs-acks.get(i)!.seq)>>>0)<=10}])),diagnostics:{cycles,missed,invalid_packets:invalidPackets,accepted_reports:acceptedReports}};if(s.updated!==null&&Date.now()/1000-s.updated>2)s={...s,status:'no fresh data',position:null,particles:[],links:[],uncertainty_m:null};return s;}
function invalidate(reason:string){tracker.reset();trajectory=[];state={...state,status:'no fresh data: '+reason,position:null,updated:null,links:[],particles:[],uncertainty_m:null,runtime_ms:null,range_residual_m:null,ground_truth:null};}
let lastHistoryError=0;
function recordHistory(){if(v['no-history'])return;try{appendHistory(historyPath,snapshot(),historyMax);}catch(e){if(clock()-lastHistoryError>=5||lastHistoryError===0){console.error('History save:',(e as Error).message);lastHistoryError=clock();}}}
function publish(raw:Raw,truth?:XY){try{const start=performance.now(),s=tracker.update(raw,clock());trajectory=[...trajectory,s.position].slice(-600);state={...s,status:'tracking',updated:Date.now()/1000,runtime_ms:performance.now()-start,ground_truth:truth??null};if(truth){errorSum+=norm(s.position,truth)**2;state.rmse_cm=100*Math.sqrt(errorSum/++errorN);}recordHistory();}catch(e){invalidate((e as Error).message);}}
function save(){if(clock()-lastSave<.3)return;lastSave=clock();const p=statePath;try{mkdirSync(dirname(p),{recursive:true});writeFileSync(p+'.tmp',JSON.stringify(snapshot()));renameSync(p+'.tmp',p);}catch(e){console.error('State save:',(e as Error).message);}}
const udp=mode==='active'?createSocket('udp4'):null;let pending:{seq:number,tx:number,rx:number,deadline:number}|null=null,raw:Raw={},slot=0,started=false;
if(udp){
 udp.on('error',e=>{console.error(e);invalidate('UDP error');});
 udp.on('message',(buf,addr)=>{
  const h=hello(buf),now=clock();if(h){const old=nodes.get(h.id);if(old&&(old.address!==addr.address||old.port!==addr.port)&&now-old.seen<3){invalidPackets++;return;}if(old&&(old.address!==addr.address||old.port!==addr.port))acks.delete(h.id);nodes.set(h.id,{address:addr.address,port:addr.port,seen:now});if(h.session===session&&h.seq!==null&&((fs-h.seq)>>>0)<=20)acks.set(h.id,{seq:h.seq,seen:now});return;}
  const r=rangeReport(buf),node=r?nodes.get(r.rx):undefined;if(!r||!pending||now>=pending.deadline||r.seq!==pending.seq||r.tx!==pending.tx||r.rx!==pending.rx||!node||node.address!==addr.address||node.port!==addr.port||now-node.seen>=3){invalidPackets++;return;}raw[key(r.tx,r.rx)]=r.d;acceptedReports++;pending=null;
 });
 udp.bind(udpPort,'0.0.0.0',()=>{
  console.log(`UDP gateway on ${udpPort}`);
  const tick=()=>{if(slot===0){if(started){cycles++;if(Object.keys(raw).length===pairs.length)publish(raw);else{missed++;invalidate('incomplete ranging cycle');}}raw={};started=true;}
   const [tx,rx]=pairs[slot],now=clock(),a=nodes.get(tx),b=nodes.get(rx);seq=(seq+1)>>>0;pending=null;
   if(a&&b&&now-a.seen<3&&now-b.seen<3){pending={seq,tx,rx,deadline:now+slotMs/1000};udp.send(`P,${seq},${rx}`,a.port,a.address,err=>{if(err)console.error('poll send:',err.message);});}slot=(slot+1)%pairs.length;};
  tick();setInterval(tick,slotMs);setInterval(()=>{fs=(fs+1)>>>0;const msg=feedback(snapshot(),session,fs);for(const a of nodes.values())if(clock()-a.seen<3)udp.send(msg,a.port,a.address,err=>{if(err)console.error('feedback send:',err.message);});},300);
 });
}else{const rng=new RNG(99);let k=0;setInterval(()=>{const t=k++*.045,a:XY[]=g.anchors.map((p:XY)=>[...p]);a.push([3+1.5*Math.cos(t),2+1.1*Math.sin(t)]);if(geometryMode!=='fixed'){a[2][0]+=.5*Math.sin(t);a[2][1]+=.25*Math.cos(t);}if(frame==='relative'){a[0][0]+=.2*Math.sin(t);a[0][1]+=.2*Math.cos(t);a[1][0]+=.15*Math.sin(t);a[1][1]+=.1*Math.cos(t);}const ix:Record<number,number>={0:0,1:1,2:2,4:3};const r=Object.fromEntries(pairs.map(([i,j])=>[key(i,j),Math.max(.04,norm(a[ix[i]],a[ix[j]])+.055+.06*rng.normal())]));let truth=a[3];if(frame==='relative'){const l=norm(a[0],a[1]),u=(a[1][0]-a[0][0])/l,w=(a[1][1]-a[0][1])/l,dx=truth[0]-a[0][0],dy=truth[1]-a[0][1];truth=[dx*u+dy*w,-dx*w+dy*u];}publish(r,truth);},180);}
setInterval(save,300);
const equal=(a:string,b:string)=>{const x=Buffer.from(a),y=Buffer.from(b);return x.length===y.length&&timingSafeEqual(x,y);};
const http=createServer((req,res)=>{const origin=req.headers.origin;if(origin&&v.origin!.includes(origin)){res.setHeader('Access-Control-Allow-Origin',origin);res.setHeader('Vary','Origin');res.setHeader('Access-Control-Allow-Methods','GET, OPTIONS');res.setHeader('Access-Control-Allow-Headers','Authorization');if(req.headers['access-control-request-private-network']==='true')res.setHeader('Access-Control-Allow-Private-Network','true');}res.setHeader('Cache-Control','no-store');res.setHeader('X-Content-Type-Options','nosniff');if(req.method==='OPTIONS'){res.writeHead(origin&&v.origin!.includes(origin)?204:403).end();return;}if(req.method!=='GET'){res.writeHead(405).end();return;}const path=(req.url||'').split('?')[0];if(['/api/state','/state.json'].includes(path)){if(v['viewer-token']&&!equal(req.headers.authorization||'','Bearer '+v['viewer-token'])){res.writeHead(401).end();return;}res.setHeader('Content-Type','application/json');res.end(JSON.stringify(snapshot()));return;}const files:Record<string,[string,string]>={'/':['index.html','text/html; charset=utf-8'],'/index.html':['index.html','text/html; charset=utf-8'],'/demo.json':['demo.json','application/json']};if(files[path]){res.setHeader('Content-Type',files[path][1]);res.end(readFileSync(resolve(root,'public',files[path][0])));return;}res.writeHead(404).end('Not found');});
http.listen(port,v.host,()=>console.log(`Dashboard http://${v.host}:${port} (${mode}/${geometryMode})`));

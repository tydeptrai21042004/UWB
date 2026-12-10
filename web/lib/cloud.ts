import {Model,Tracker,geometry,validXY,IDS,type Raw,type XY} from './engine.ts';
export const TTL=30, WINDOW=20, MAX_SAMPLES=64;
export type Sample={seq:number,t:number,d:number};
export type Device={id:number,seen:number,samples:Sample[],ack:number|null};
export type Store={read(id:number):Promise<Device|null>,write(d:Device):Promise<void>};
export type Geometry={anchors:XY[],bounds_xy:XY[],anchor_ids:number[],tag_id:number};
const uint=(x:any)=>Number.isInteger(x)&&x>=0&&x<=0xffffffff;
export function validateGeometry(g:Geometry){if(JSON.stringify(g?.anchor_ids)!=='[0,1,2]'||g.tag_id!==4||!Array.isArray(g.bounds_xy)||g.bounds_xy.length!==2||!g.bounds_xy.every(p=>validXY(p)&&p[1]>p[0]))throw Error('Invalid geometry');geometry(g.anchors,{},'fixed');return g;}
export function validateDevice(body:any,now:number):Device {
 if(!body||!IDS.includes(body.id)||!Array.isArray(body.samples)||body.samples.length>MAX_SAMPLES||!(body.ack===null||uint(body.ack))||(body.id===4&&body.samples.length))throw Error('Invalid device payload');
 const seqs=new Set<number>();const samples:Sample[]=body.samples.map((s:any)=>{if(!s||!uint(s.seq)||seqs.has(s.seq)||!Number.isFinite(s.t)||s.t>now+3||s.t<now-120||!Number.isFinite(s.d)||s.d<=.03||s.d>=100)throw Error('Invalid range sample');seqs.add(s.seq);return {seq:s.seq,t:s.t,d:s.d};});
 return {id:body.id,seen:now,samples,ack:body.ack};
}
export function reconstruct(model:Model,g:Geometry,devices:(Device|null)[],now:number,allowSynthetic=false){
 const nodes=devices.filter((d):d is Device=>!!d&&now-d.seen>=0&&now-d.seen<=TTL), by=new Map(nodes.map(d=>[d.id,d]));
 const base={mode:'active',transport:'cloud-https',freshness_s:TTL,poll_ms:10000,frame:'room',geometry_mode:'fixed',provenance:model.meta.provenance,model_format:model.sourceFormat,model_method:'U-FusePF active scalar-range adaptation',data_source:'live-ranging',anchor_ids:[0,1,2],tag_id:4,bounds:g.bounds_xy,anchors:g.anchors,expected_links:3,nodes:nodes.map(d=>d.id),oled_feedback:Object.fromEntries(IDS.map(id=>{const a=by.get(id)?.ack;return [id,{acknowledged:a!=null&&(((Math.floor(now*1000)>>>0)-a)>>>0)<=TTL*1000}];})),diagnostics:{cycles:0,missed:0,invalid_packets:0,accepted_reports:0},status:'no fresh data',position:null,updated:null,raw_frame:null,particles:[],links:[],trajectory:[],uncertainty_m:null,runtime_ms:null,range_residual_m:null};
 if(nodes.length!==4)return {state:{...base,status:'no fresh data: waiting for all four devices'},history:[]};
 const maps=[0,1,2].map(i=>new Map(by.get(i)!.samples.filter(s=>now-s.t>=-3&&now-s.t<=WINDOW).map(s=>[s.seq,s])));
 const frames=[...maps[0].values()].flatMap(s=>{const b=maps[1].get(s.seq),c=maps[2].get(s.seq);if(!b||!c)return [];const ts=[s.t,b.t,c.t];if(Math.max(...ts)-Math.min(...ts)>2)return [];return [{id:String(s.seq),updated:Math.min(now,Math.max(...ts)),ranges:{'0-4':s.d,'1-4':b.d,'2-4':c.d} as Raw}];}).sort((a,b)=>a.updated-b.updated);
 if(!frames.length)return {state:{...base,status:'no fresh data: waiting for matching UWB cycle'},history:[]};
 const raw=frames.at(-1)!;
 if(model.meta.provenance==='synthetic'&&!allowSynthetic)return {state:{...base,raw_frame:raw,status:'calibration only: synthetic weights; train or enable diagnostic mode'},history:[]};
 const tracker=new Tracker(model,g.anchors,'fixed'),history:any[]=[];let trajectory:XY[]=[],last=-Infinity,failed=false;
 for(const f of frames){if(f.updated<=last)continue;try{if(f.updated-last>2)trajectory=[];const start=performance.now(),s=tracker.update(f.ranges,f.updated);trajectory.push(s.position);history.push({...base,...s,updated:f.updated,raw_frame:f,status:'tracking',trajectory:[...trajectory],runtime_ms:performance.now()-start,diagnostics:{...base.diagnostics,cycles:frames.length,accepted_reports:frames.length*3}});failed=false;}catch{tracker.reset();trajectory=[];failed=true;}last=f.updated;}
 const state=failed||!history.length?{...base,raw_frame:raw,status:'no fresh data: inconsistent ranges'}:history.at(-1);return {state,history};
}

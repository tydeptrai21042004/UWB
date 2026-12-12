import {loadModel,predict} from './passive-js.mjs';
import {C,IDS,PAIRS,stepPF} from './passive-pf.mjs';
import {readFileSync} from 'node:fs';
const geometry=JSON.parse(readFileSync(new URL('../passive_geometry.json',import.meta.url),'utf8'));
const grid=Array.from({length:128},(_,i)=>i*1e9/998.4e6);
export function validateGeometry(g){
  const point=a=>Array.isArray(a)&&a.length===2&&a.every(v=>Number.isFinite(v)&&Math.abs(v)<=100);
  if(!g||!Array.isArray(g.anchors)||g.anchors.length!==4||!g.anchors.every(point)||!Array.isArray(g.bounds_xy)||g.bounds_xy.length!==2||!g.bounds_xy.every(b=>point(b)&&b[0]<b[1])||g.node_ids&&JSON.stringify(g.node_ids)!==JSON.stringify(IDS))throw Error('Invalid passive geometry');
  for(let i=0;i<4;i++){let [a,b,c]=g.anchors.filter((_,j)=>i!==j);if(Math.abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))<1e-6)throw Error('Every surviving triple must be noncollinear');}
  return {node_ids:IDS,anchors:g.anchors,bounds_xy:g.bounds_xy};
}
validateGeometry(geometry);let model;const getModel=()=>model??=loadModel(undefined,process.env.ALLOW_SYNTHETIC==='1');
export function handle(body){return evaluate(body,false);}
export function replay(body){return evaluate(body,true);}
function evaluate(body,isReplay){
  if(!body||!Array.isArray(body.links)||body.links.length>6)throw Error('Expected at most six links');
  const g=validateGeometry(body.geometry??geometry),m=getModel(),seen=new Set(),links=[];
  const method=body.method??'original';if(!['original','link-adaptive'].includes(method))throw Error('Unknown method');
  const delays=isReplay?body.grid_ns:grid;
  if(!Array.isArray(delays)||delays.length<2||delays.length>512||!delays.every((v,i)=>Number.isFinite(v)&&v>=0&&v<=130&&(!i||v>delays[i-1])))throw Error('Invalid delay grid');
  for(let l of body.links){const pair=PAIRS[l?.pair];
    if(!Number.isInteger(l?.pair)||!pair||seen.has(l.pair)||!Array.isArray(l.profiles)||l.profiles.length!==4||!l.profiles.every(r=>Array.isArray(r)&&r.length===delays.length&&r.every(v=>Number.isFinite(v)&&v>=0&&v<=1e12)))throw Error('Invalid link payload');
    if(l.quality!==undefined&&(!Number.isFinite(l.quality)||l.quality<0||l.quality>1))throw Error('Invalid link quality');
    seen.add(l.pair);const [i,j]=pair,o=predict(m,l.profiles,delays),q=method==='link-adaptive'?(l.quality??1):1;
    if(!Number.isFinite(o.delay)||o.delay<0||o.delay>m.end||!Number.isFinite(o.scale)||o.scale<=0||q===0)continue;
    const a=g.anchors;links.push({i,j,id:IDS[i]+'–'+IDS[j],tof_ns:o.delay+Math.hypot(a[i][0]-a[j][0],a[i][1]-a[j][1])/C,scale_ns:o.scale,cir_weight:o.weights[0],quality:q});
  }
  const valid=links.length>=3&&new Set(links.flatMap(l=>[l.i,l.j])).size>=3;
  return {status:valid?(links.length===6?'normal':'degraded'):'insufficient fresh links',position:null,uncertainty_m:null,pf:null,...(valid?stepPF(links,g,body.pf,isReplay&&Number.isFinite(body.replay_ms)&&body.replay_ms>=0?body.replay_ms:Date.now()):{}),links,model:{method:m.method,provenance:m.provenance},method,anchors:g.anchors,bounds:g.bounds_xy,replay:isReplay};
}
export function info(){try{let m=getModel();return {ready:true,method:m.method,provenance:m.provenance,geometry};}catch(e){return {ready:false,error:e.code==='ENOENT'?'No exported model. Publish web/weights/js/model.json and manifest.json.':e.message,geometry};}}

import {loadModel,predict} from './passive-js.mjs';
import {C,IDS,PAIRS,stepPF} from './passive-pf.mjs';
import {passiveRaw,passiveResult,maxExcess} from '../public/fallback.mjs';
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
export function evaluate(body,isReplay=false,load=getModel,infer=predict){
  if(!body||!Array.isArray(body.links)||body.links.length>6)throw Error('Expected at most six links');
  const g=validateGeometry(body.geometry??geometry),seen=new Set(),links=[];
  const estimator=isReplay?'cnn':(body.estimator??'auto');if(!['auto','cnn','classical'].includes(estimator))throw Error('Unknown estimator');
  let m=null;if(estimator!=='classical'){try{m=load();}catch(e){if(estimator==='cnn')throw e;}}
  const method=body.method??'original';if(!['original','link-adaptive'].includes(method))throw Error('Unknown method');
  const delays=isReplay?body.grid_ns:grid;
  if(!Array.isArray(delays)||delays.length<2||delays.length>512||!delays.every((v,i)=>Number.isFinite(v)&&v>=0&&v<=130&&(!i||v>delays[i-1])))throw Error('Invalid delay grid');
  for(let l of body.links){const pair=PAIRS[l?.pair];
    if(!Number.isInteger(l?.pair)||!pair||seen.has(l.pair)||!Array.isArray(l.profiles)||l.profiles.length!==4||!l.profiles.every(r=>Array.isArray(r)&&r.length===delays.length&&r.every(v=>Number.isFinite(v)&&v>=0&&v<=1e12)))throw Error('Invalid link payload');
    if(l.quality!==undefined&&(!Number.isFinite(l.quality)||l.quality<0||l.quality>1))throw Error('Invalid link quality');
    seen.add(l.pair);const [i,j]=pair,q=method==='link-adaptive'?(l.quality??1):1;if(l.quality===0)continue;
    let o=null,reason='model unavailable';
    if(m){try{const z=infer(m,l.profiles,delays);if(!Number.isFinite(z.delay)||z.delay<0||z.delay>m.end||!Number.isFinite(z.scale)||z.scale<=0||(estimator==='auto'&&(z.delay>maxExcess(g.anchors,g.bounds_xy,i,j)+2||z.scale>8)))throw Error('Unreliable CNN output');o={...z,source:'cnn'};}catch(e){if(estimator==='cnn'){if(e.message==='Unreliable CNN output')continue;throw e;}reason=e.message;}}
    if(!o&&estimator!=='cnn'){const z=passiveRaw(l,g,delays);if(z)o={...z,reason:estimator==='classical'?'manual baseline':reason};}
    if(!o)continue;
    const a=g.anchors;links.push({i,j,id:IDS[i]+'–'+IDS[j],tof_ns:o.delay+Math.hypot(a[i][0]-a[j][0],a[i][1]-a[j][1])/C,scale_ns:o.scale,cir_weight:o.weights[0],quality:q,source:o.source,reason:o.reason});
  }
  return {...passiveResult(links,g,body.pf,isReplay&&Number.isFinite(body.replay_ms)&&body.replay_ms>=0?body.replay_ms:Date.now(),isReplay?undefined:body.tracking_profile),model:m?{method:m.method,provenance:m.provenance}:null,method,replay:isReplay,execution:'server'};
}
export function info(){try{let m=getModel();return {ready:true,method:m.method,provenance:m.provenance,geometry};}catch(e){return {ready:false,error:e.code==='ENOENT'?'No exported model. Publish web/weights/js/model.json and manifest.json.':e.message,geometry};}}

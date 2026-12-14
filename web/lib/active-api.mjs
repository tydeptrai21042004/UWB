import {loadActive,predictActive} from './active-cnn.mjs';
import {activeRaw,activeResult,geometryCheck} from '../public/fallback.mjs';
let model;const get=()=>model??=loadActive();
export function info(){try{const m=get();return {ready:true,provenance:m.provenance,method:'Active U-FusePF CNN',fallback:true};}catch(e){return {ready:false,fallback:true,error:'Active CNN weights unavailable; automatic raw ranging is available.'};}}
const validVec=v=>Array.isArray(v)&&v.length===128&&v.every(x=>Number.isFinite(x)&&x>=0&&x<=1.00001)&&v.some(x=>x>0);
export function handle(body){return evaluateActive(body,get,predictActive);}
export function evaluateActive(body,load,predict){
 const a=body?.anchors,b=body?.bounds;geometryCheck(a,b,3);
 if(!Array.isArray(body.links)||body.links.length>3)throw Error('Expected 3 links');
 const mode=body.mode??'auto';if(!['raw','cnn','auto'].includes(mode))throw Error('Unknown mode');
 let m=null;if(mode!=='raw'){try{m=load();}catch(e){if(mode==='cnn')throw e;}}
 const seen=new Set(),links=[];
 for(const l of body.links){
  if(!Number.isInteger(l.anchor)||l.anchor<0||l.anchor>2||seen.has(l.anchor)||!Number.isFinite(l.range_m)||l.range_m<=0||l.range_m>100)throw Error('Invalid observation');seen.add(l.anchor);
  if(l.quality!==undefined&&(!Number.isFinite(l.quality)||l.quality<0||l.quality>1))throw Error('Invalid link quality');
  if(l.quality===0)continue;
  let o=null,reason='model unavailable';
  if(m){try{if(!Array.isArray(l.cir_window)||l.cir_window.length!==8||!l.cir_window.every(validVec))throw Error('CNN needs eight genuine CIR profiles');
    const z=predict(m,l.cir_window,l.range_m);const far=Math.max(...[b[0][0],b[0][1]].flatMap(x=>[b[1][0],b[1][1]].map(y=>Math.hypot(x-a[l.anchor][0],y-a[l.anchor][1]))));
    const raw=activeRaw(l);
    if(!Number.isFinite(z.distance_m)||z.distance_m<=0||!Number.isFinite(z.scale_m)||z.scale_m<=0||(mode==='auto'&&(z.distance_m>far+1||z.scale_m>1.5||(body.tracking_profile==='stable'&&Math.abs(z.distance_m-raw.distance_m)>Math.max(.65,3*raw.scale_m)))))throw Error('Unreliable CNN output');o={...z,scale_m:Number.isFinite(l.range_noise_m)&&l.range_noise_m>=0&&l.range_noise_m<=.35?Math.max(z.scale_m,l.range_noise_m):z.scale_m,source:'cnn'};
  }catch(e){if(mode==='cnn')throw e;reason=e.message;}}
  if(!o)o={...activeRaw(l),reason:mode==='raw'?'manual baseline':reason};
  links.push({i:l.anchor,...o,quality:body.link_adaptive?l.quality??1:1});
 }
 return {...activeResult(links,a,b,body.pf,body.tracking_profile),execution:'server'};
}

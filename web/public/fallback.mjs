import {stepPF as activePF} from './active-pf.mjs';
import {stepPF as passivePF,C,IDS,PAIRS} from './passive-pf.mjs';
export const GRID=Array.from({length:128},(_,i)=>i*1e9/998.4e6);
const point=p=>Array.isArray(p)&&p.length===2&&p.every(x=>Number.isFinite(x)&&Math.abs(x)<=100);
export function geometryCheck(a,b,n){
  if(!Array.isArray(a)||a.length!==n||!a.every(point)||!Array.isArray(b)||b.length!==2||!b.every(x=>point(x)&&x[0]<x[1]))throw Error('Invalid geometry');
  for(let i=0;i<n;i++)for(let j=i+1;j<n;j++)for(let k=j+1;k<n;k++)if(Math.abs((a[j][0]-a[i][0])*(a[k][1]-a[i][1])-(a[j][1]-a[i][1])*(a[k][0]-a[i][0]))<1e-6)throw Error('Collinear anchors');
}
export function thresholdDelay(v,b,grid=GRID,beta=1.3,n=5){
  if(!Array.isArray(v)||!Array.isArray(b)||v.length!==grid.length||b.length!==grid.length||!v.every(x=>Number.isFinite(x)&&x>=0)||!b.every(x=>Number.isFinite(x)&&x>=0))return null;
  let count=0;for(let i=0;i<v.length;i++){count=v[i]>beta*Math.max(b[i],1e-10)?count+1:0;if(count===n)return grid[i-n+1];}return null;
}
export function maxExcess(a,b,i,j){const [x,y]=b;return (Math.max(...[x[0],x[1]].flatMap(u=>[y[0],y[1]].map(v=>Math.hypot(u-a[i][0],v-a[i][1])+Math.hypot(u-a[j][0],v-a[j][1]))))-Math.hypot(a[i][0]-a[j][0],a[i][1]-a[j][1]))/C;}
export const activeRaw=l=>({distance_m:Number.isFinite(l.filtered_range_m)&&l.filtered_range_m>0&&l.filtered_range_m<=100?l.filtered_range_m:l.range_m,scale_m:Number.isFinite(l.range_scale_m)?Math.max(.15,Math.min(2,l.range_scale_m)):.45,source:'classical'});
export function passiveRaw(l,g,grid=GRID){
  const [i,j]=PAIRS[l.pair],delay=thresholdDelay(l.profiles[2],l.profiles[3],grid);
  if(delay===null||delay>maxExcess(g.anchors,g.bounds_xy,i,j)+2)return null;
  return {delay,scale:Math.max(2,2*(grid[1]-grid[0])),weights:[null,null],source:'classical'};
}
export function sourceMode(links){const n=links.filter(l=>l.source==='cnn').length;return !links.length?'none':n===links.length?'cnn':n?'hybrid':'fallback';}
export function activeResult(links,a,b,pf,profile){const valid=links.length===3;return {mode:sourceMode(links),estimator:sourceMode(links),status:valid?'normal':'insufficient fresh links',links,position:null,pf:null,uncertainty_m:null,...(valid?activePF(links,{anchors:a,bounds_xy:b},pf,Date.now(),profile):{})};}
export function passiveResult(links,g,pf,now=Date.now(),profile){
  const valid=links.length>=3&&new Set(links.flatMap(l=>[l.i,l.j])).size>=3;
  return {estimator:sourceMode(links),status:valid?(links.length===6?'normal':'degraded'):'insufficient fresh links',position:null,pf:null,uncertainty_m:null,...(valid?passivePF(links,g,pf,now,profile):{}),links,anchors:g.anchors,bounds:g.bounds_xy};
}
export function localActive(body){const {anchors:a,bounds:b}=body;geometryCheck(a,b,3);const seen=new Set(),links=[];for(const l of body.links){if(!Number.isInteger(l.anchor)||l.anchor<0||l.anchor>2||seen.has(l.anchor)||!Number.isFinite(l.range_m)||l.range_m<=0||l.range_m>100)throw Error('Invalid range');seen.add(l.anchor);if(l.quality!==undefined&&(!Number.isFinite(l.quality)||l.quality<0||l.quality>1))throw Error('Invalid quality');if(l.quality===0)continue;links.push({i:l.anchor,...activeRaw(l),quality:body.link_adaptive===false?1:l.quality??1});}return {...activeResult(links,a,b,body.pf,body.tracking_profile),execution:'browser'};}
export function localPassive(body){const g=body.geometry;geometryCheck(g.anchors,g.bounds_xy,4);const seen=new Set(),links=[];for(const l of body.links){if(!Number.isInteger(l.pair)||!PAIRS[l.pair]||seen.has(l.pair)||!Array.isArray(l.profiles)||l.profiles.length!==4||!l.profiles.every(r=>Array.isArray(r)&&r.length===128&&r.every(v=>Number.isFinite(v)&&v>=0&&v<=1e12)))throw Error('Invalid CIR');seen.add(l.pair);if(l.quality!==undefined&&(!Number.isFinite(l.quality)||l.quality<0||l.quality>1))throw Error('Invalid quality');const q=body.method==='original'?1:l.quality??1,o=passiveRaw(l,g);if(!o||q===0)continue;const [i,j]=PAIRS[l.pair],a=g.anchors;links.push({i,j,id:IDS[i]+'–'+IDS[j],tof_ns:o.delay+Math.hypot(a[i][0]-a[j][0],a[i][1]-a[j][1])/C,scale_ns:o.scale,cir_weight:null,quality:q,source:o.source});}return {...passiveResult(links,g,body.pf,Date.now(),body.tracking_profile),execution:'browser'};}

import {baseline,motionScore,median,IDS} from './motion-core.mjs';
export const buildBaseline=baseline;
// Preserve the scalar-only TWR inputs. Combine robust level change with
// excess temporal dispersion; no synthetic CIR or target range.
export function scoreLink(rows,b){
 const v=motionScore(rows,b);if(!v||!Number.isFinite(v.score))return null;
 const fields=['range_m','rx_dbm','fp_dbm','quality'],weights=[.25,.30,.35,.10];
 const signed=[],variation=[];let sum=0,total=0;
 for(let i=0;i<4;i++){
  const values=rows.map(r=>r[fields[i]]).filter(x=>Number.isFinite(x)&&(i===0?x>0&&x<=100:i===3?x>0&&x<=100000:x>=-150&&x<=20)).map(x=>i===3?Math.log1p(x):x);
  if(b.center[i]===null||values.length<2){signed.push(null);variation.push(null);continue;}
  const m=median(values),z=Math.max(-10,Math.min(10,(m-b.center[i])/b.scale[i]));
  const spread=Math.min(10,Math.max(0,1.4826*median(values.map(x=>Math.abs(x-m)))/b.scale[i]-1));
  signed.push(z);variation.push(spread);sum+=weights[i]*Math.max(Math.abs(z),.7*spread);total+=weights[i];
 }
 return total?{...v,score:sum/total,signed,variation}:null;
}
export function calibratedLinks(samples,peers,minSamples=8){return Object.fromEntries(peers.flatMap(id=>{const rows=samples[id]||[],b=rows.length>=minSamples?buildBaseline(rows):null;return b?[[id,b]]:[];}));}
// Hysteresis: require two independent fresh fusion updates to enter motion;
// retain a lower release threshold to avoid flicker during walking.
export class MotionGate {
 constructor(){this.reset();}
 reset(){this.active=false;this.on=0;this.off=0;}
 update(links){if(!links.length){this.reset();return false;}const peak=Math.max(...links.map(l=>l.score));if(peak>=2){this.on++;this.off=0;}else if(peak<1.25){this.off++;this.on=0;}else{this.on=0;this.off=0;}if(this.on>=2)this.active=true;if(this.off>=3)this.active=false;return this.active;}
}

const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
export function gridFor(points,n=20){const bounds=[0,1].map(k=>[Math.min(...points.map(p=>p[k])),Math.max(...points.map(p=>p[k]))]);const grid=[];for(let y=0;y<n;y++)for(let x=0;x<n;x++)grid.push([bounds[0][0]+(x+.5)/n*(bounds[0][1]-bounds[0][0]),bounds[1][0]+(y+.5)/n*(bounds[1][1]-bounds[1][0])]);return {grid,bounds};}
// Signal-strength changes are not target distances. Use only a coarse spatial likelihood.
export function geometricLikelihood(p,points,links,tag,width=.35){const t=points[IDS.indexOf(tag)];let s=0,w=0;for(const l of links){const a=points[IDS.indexOf(l.anchor)];if(!a||!Number.isFinite(l.score))continue;const g=Math.max(0,dist(p,a)+dist(p,t)-dist(a,t));const k=Math.exp(-g*g/(2*width*width)),v=Math.max(0,Math.min(1,l.score/4)),q=Math.max(.05,Math.min(1,l.weight??1));s+=q*(v*Math.log(.08+.92*k)+(1-v)*Math.log(1-.75*k));w+=q;}return w?Math.exp(s/w):0;}
// Room fingerprints: masked distances only, reject insufficient overlap.
export function fingerprintLikelihood(p,links,examples){const obs=new Map(links.map(l=>[l.anchor,l.score]));const candidates=examples.map(e=>{const keys=Object.keys(e.scores).filter(k=>obs.has(+k));if(keys.length<2)return null;const d=keys.reduce((s,k)=>s+(obs.get(+k)-e.scores[k])**2,0)/keys.length;return {...e,d};}).filter(Boolean).sort((a,b)=>a.d-b.d).slice(0,3);if(!candidates.length)return null;return candidates.reduce((s,e)=>s+Math.exp(-(dist(p,e.p)**2)/.32)/(1+e.d),0)/candidates.reduce((s,e)=>s+1/(1+e.d),0);}
export class MotionPF {
 constructor(points,n=450,rng=Math.random){this.rng=rng;this.bounds=gridFor(points).bounds;this.n=n;this.p=[];this.last=null;this.reset();}
 reset(){this.p=Array.from({length:this.n},()=>({x:this.bounds[0][0]+this.rng()*(this.bounds[0][1]-this.bounds[0][0]),y:this.bounds[1][0]+this.rng()*(this.bounds[1][1]-this.bounds[1][0]),vx:0,vy:0}));this.last=null;}
 step(now,likelihood){const dt=this.last===null?.2:Math.max(.05,Math.min(1,(now-this.last)/1000));this.last=now;const clamp=(v,k)=>Math.max(this.bounds[k][0],Math.min(this.bounds[k][1],v));const jitter=()=>this.rng()+this.rng()-1;for(const p of this.p){p.vx=.85*p.vx+jitter()*.45;p.vy=.85*p.vy+jitter()*.45;p.x=clamp(p.x+p.vx*dt+jitter()*.2,0);p.y=clamp(p.y+p.vy*dt+jitter()*.2,1);if(this.rng()<.08){p.x=this.bounds[0][0]+this.rng()*(this.bounds[0][1]-this.bounds[0][0]);p.y=this.bounds[1][0]+this.rng()*(this.bounds[1][1]-this.bounds[1][0]);}}
 const weights=this.p.map(p=>Math.max(1e-9,likelihood([p.x,p.y]))),sum=weights.reduce((a,b)=>a+b,0);let x=0,y=0;for(let i=0;i<this.n;i++){x+=this.p[i].x*weights[i]/sum;y+=this.p[i].y*weights[i]/sum;}const spread=Math.sqrt(this.p.reduce((s,p,i)=>s+((p.x-x)**2+(p.y-y)**2)*weights[i]/sum,0));let index=0,cum=weights[0]/sum;const next=[],u=this.rng()/this.n;for(let j=0;j<this.n;j++){while(index<this.n-1&&cum<u+j/this.n)cum+=weights[++index]/sum;next.push({...this.p[index]});}this.p=next;return {point:[x,y],spread};}
}
export function estimateRegion(points,links,tag,examples=[],pf=null,now=Date.now()){const valid=links.filter(l=>Number.isFinite(l.score));const hot=valid.filter(l=>l.score>=2);if(valid.length<2||!hot.length)return null;const {grid}=gridFor(points);const likelihood=p=>{const g=geometricLikelihood(p,points,valid,tag);const f=fingerprintLikelihood(p,valid,examples);return f===null?g:g*(.15+.85*f);};const cells=grid.map(p=>({p,w:likelihood(p)})).sort((a,b)=>b.w-a.w);const max=cells[0].w;const region=cells.filter(c=>c.w>=max*.85);const est=pf?pf.step(now,likelihood):null;
 const regionFraction=region.length/grid.length;
 // A narrow peak alone is insufficient: PF uncertainty and agreement with the
 // high-likelihood region must also support the displayed location.
 const diagonal=Math.hypot(...gridFor(points).bounds.map(b=>b[1]-b[0]));
 const ambiguous=regionFraction>.25||hot.length<2||valid.length<3||!!(est&&(est.spread>diagonal*.30||likelihood(est.point)<max*.60));
 return {cells:cells.map(c=>({...c,w:c.w/max})),region:region.map(c=>c.p),...est,regionFraction,ambiguous};}

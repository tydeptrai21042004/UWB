// Mode 6, deterministic no-CIR localization. All feature vectors are masked by link.
export const IDS=[0,1,2,4];
export const median=x=>{const s=x.filter(Number.isFinite).sort((a,b)=>a-b);return s.length?(s[(s.length-1)>>1]+s[s.length>>1])/2:null;};
export const mad=(x,m=median(x))=>m===null?null:1.4826*median(x.filter(Number.isFinite).map(v=>Math.abs(v-m)));
const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
const hypot=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
export const pair=k=>k.split(':')[1]?.split('>').sort().join('-');
export function csiFeatures(r){
 if(!r||typeof r.raw!=='string'||!/^([0-9a-f]{2}){128}$/i.test(r.raw)||!Number.isFinite(r.rssi)||r.rssi<-120||r.rssi>0)return null;
 const v=Array.from({length:128},(_,i)=>{const x=parseInt(r.raw.slice(2*i,2*i+2),16);return x>127?x-256:x;});
 // ESP32 LLTF 20 MHz: FFT order 0..31,-32..-1; exclude DC/guards and consistently omit bin +1.
 // Invalid first four bytes never used (including when flag false, consistent shape).
 const bins=[...Array.from({length:26},(_,i)=>38+i),...Array.from({length:25},(_,i)=>i+2)];
 const a=bins.map(k=>Math.hypot(v[2*k],v[2*k+1]));if(a.filter(x=>x>0).length<40)return null;
 const log=a.map(x=>20*Math.log10(Math.max(1,x))),level=median(log);
 const shape=log.map(x=>x-level),bands=Array.from({length:8},(_,i)=>median(shape.slice(Math.floor(i*shape.length/8),Math.floor((i+1)*shape.length/8))));
 return [r.rssi,level,...bands];
}
export function uwbFeatures(r){const ok=(v,a,b)=>Number.isFinite(v)&&v>=a&&v<=b?v:null;const rx=ok(r.rx_dbm,-150,20),fp=ok(r.fp_dbm,-150,20),range=ok(r.range_m,.01,100),q=ok(r.quality,.0001,1e5);if(range===null)return null;return [range,rx,fp,rx!==null&&fp!==null?rx-fp:null,q===null?null:Math.log1p(q)];}
export function aggregate(rows,key,at,expected){
 const wifi=key.startsWith('w:'),vectors=rows.map(wifi?csiFeatures:uwbFeatures).filter(Boolean),n=vectors.length;
 if(n<(wifi?4:3))return null;
 const L=vectors[0].length,out=[],spread=[];
 for(let j=0;j<L;j++){const x=vectors.map(v=>v[j]).filter(Number.isFinite);out.push(x.length>=Math.ceil(n/2)?median(x):null);spread.push(x.length>=Math.ceil(n/2)?mad(x):null);}
 // Keep static levels AND within-burst dispersion, but give dispersion less influence later.
 return {key,at,n,coverage:clamp(n/Math.max(n,expected||n),0,1),f:[...out,...spread]};
}
export function fitBaseline(windows,min=3){
 const by={};for(const w of windows)for(const o of w){(by[o.key]??=[]).push(o);}
 const result={};
 for(const [key,a] of Object.entries(by)){if(a.length<min)continue;const wifi=key.startsWith('w:'),L=a[0].f.length,half=L/2;
 const floors=wifi?[1.5,2,...Array(8).fill(1.5)]:[.08,1.5,1.5,1.5,.2];
 const center=[],scale=[];for(let j=0;j<L;j++){const x=a.map(o=>o.f[j]).filter(Number.isFinite);const c=x.length>=min?median(x):null;center.push(c);scale.push(c===null?null:Math.max(floors[j%half]*(j>=half?.5:1),mad(x,c)));}
 if(center.slice(0,half).filter(Number.isFinite).length<2)continue;
 result[key]={center,scale,n:a.length,coverage:median(a.map(o=>o.coverage))};
 const ref=a.map(o=>normalized(o,result)).filter(Boolean);const q=(x)=>{x=x.sort((a,b)=>a-b);return x[Math.floor(.95*(x.length-1))]||0;};
 result[key].staticGate=Math.max(1.5,q(ref.map(o=>o.staticScore))*1.4);
 result[key].motionGate=Math.max(2.2,q(ref.map(o=>o.motionScore))*1.4);
 }return result;
}
export function normalized(obs,base){const b=base[obs.key];if(!b)return null;const f=obs.f.map((v,i)=>Number.isFinite(v)&&Number.isFinite(b.center[i])&&b.scale[i]>0?clamp((v-b.center[i])/b.scale[i],-12,12):null);
 const half=f.length/2,valid=f.slice(0,half).filter(Number.isFinite);if(valid.length<2)return null;
 const staticScore=Math.sqrt(valid.reduce((s,x)=>s+Math.min(36,x*x),0)/valid.length);
 const dynamic=f.slice(half).filter(Number.isFinite);const motionScore=dynamic.length?Math.sqrt(dynamic.reduce((s,x)=>s+Math.max(0,x)**2,0)/dynamic.length):0;
 return {...obs,z:f,staticScore,motionScore,reliability:clamp(obs.coverage*.8+.2,.1,1)*clamp(Math.sqrt(b.n/5),.4,1),staticGate:b.staticGate??1.8,motionGate:b.motionGate??2.6};
}
export function grid(bounds,n){const [[x0,x1],[y0,y1]]=bounds;return Array.from({length:n*n},(_,i)=>[x0+(i%n+.5)*(x1-x0)/n,y0+(Math.floor(i/n)+.5)*(y1-y0)/n]);}
export function fitFingerprints(records,base,min=2){
 const groups={};for(const r of records){const z=normalized(r.obs,base);if(!z)continue;((groups[r.zone]??={})[z.key]??=[]).push(z);}
 const out={};for(const [zone,links] of Object.entries(groups)){const model={};for(const [k,a] of Object.entries(links)){if(a.length<min)continue;model[k]={center:a[0].z.map((_,j)=>median(a.map(o=>o.z[j]).filter(Number.isFinite))),scale:a[0].z.map((_,j)=>Math.max(.8,mad(a.map(o=>o.z[j]).filter(Number.isFinite))??1)),n:a.length};}if(new Set(Object.keys(model).map(pair)).size>=2)out[zone]=model;}return out;
}
const robust=x=>Math.abs(x)<=2?x*x/2:2*(Math.abs(x)-1);
// Compare directions separately, normalize each modality to prevent more features dominating.
export function estimate({obs,base,model,points,previous=null,now=Date.now(),maxAge=5500}){
 const z=obs.filter(o=>now-o.at>=0&&now-o.at<=maxAge).map(o=>normalized(o,base)).filter(Boolean);
 const pairs=new Set(z.map(o=>pair(o.key))),wifi=z.filter(o=>o.key.startsWith('w:')).length,uwb=z.length-wifi;
 const good=z.filter(o=>o.staticScore>=o.staticGate||o.motionScore>=o.motionGate),positive=new Set(good.map(o=>pair(o.key)));
 const strength=z.length?Math.max(...z.map(o=>o.staticScore)):0;
 const moving=good.some(o=>o.motionScore>=o.motionGate);
 let presence=pairs.size<2?'unknown':positive.size>=2?'occupied':positive.size===0&&strength<1.25?'empty':'uncertain';
 const scores=[];
 if(presence!=='unknown')for(const [idx,m] of Object.entries(model)){
   if(!points[+idx])continue;const groups={w:[],u:[]},overlap=new Set();
   for(const o of z){const p=m[o.key];if(!p)continue;let loss=0,emptyLoss=0,n=0;
    for(let j=0;j<o.z.length;j++)if(Number.isFinite(o.z[j])&&Number.isFinite(p.center[j])){const w=j<o.z.length/2?1:.30;loss+=w*robust((o.z[j]-p.center[j])/p.scale[j]);emptyLoss+=w*robust(o.z[j]/p.scale[j]);n+=w;}
    if(n<2)continue;const w=o.reliability*Math.exp(-(now-o.at)/maxAge);groups[o.key[0]].push([loss/n,w,emptyLoss/n]);overlap.add(pair(o.key));
   }
   if(overlap.size<2)continue;
   let num=0,den=0,empty=0;for(const [k,a] of Object.entries(groups)){if(!a.length)continue;const s=a.reduce((s,v)=>s+v[1],0),w=Math.min(1,s/2)*(k==='w'?1:.75);num+=w*a.reduce((s,v)=>s+v[0]*v[1],0)/s;den+=w;empty+=w*a.reduce((s,v)=>s+v[2]*v[1],0)/s;}
   if(den)scores.push({zone:+idx,cost:num/den,emptyCost:empty/den,overlap:overlap.size});
 }
 scores.sort((a,b)=>a.cost-b.cost);let probabilities=[],position=null,spread=null,confidence=0;
 if(scores.length>=3){const min=scores[0].cost,raw=scores.map(s=>Math.exp(-3*(s.cost-min))),sum=raw.reduce((a,b)=>a+b,0);
 // Bayesian smoothing only with fresh matching evidence, no extrapolation.
 const prior=previous&&now-previous.at<=maxAge&&previous.position&&Array.isArray(previous.position)?previous.position:null;
 let w=raw.map((v,i)=>v*(prior?(.3+.7*Math.exp(-(hypot(points[scores[i].zone],prior)**2)/(moving?2:.6))):1));const denom=w.reduce((a,b)=>a+b,0);w=w.map(v=>v/denom);
 probabilities=scores.map((s,i)=>({...s,p:w[i]}));const best=probabilities.reduce((a,b)=>a.p>b.p?a:b);
 const rawBest=raw[0]/sum;
 if(presence!=='unknown'&&scores[0].emptyCost-min>.40&&min<=2.2&&rawBest>=.40&&best.p>=.45&&best.zone===scores[0].zone){
   presence='occupied';const loc=points[best.zone],near=probabilities.filter(s=>hypot(points[s.zone],loc)<=1.1&&s.p>=best.p*.4),mass=near.reduce((a,b)=>a+b.p,0);
   position=[0,1].map(j=>near.reduce((a,s)=>a+s.p*points[s.zone][j],0)/mass);
   spread=Math.sqrt(probabilities.reduce((a,s)=>a+s.p*hypot(points[s.zone],position)**2,0));confidence=best.p;
 }
 }
 return {presence,moving,wifi,uwb,links:pairs.size,positive:positive.size,position,spread,confidence,probabilities:presence==='empty'?[]:probabilities,at:now};
}

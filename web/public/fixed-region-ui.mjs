// Presentation-only geometry and causal motion extrapolation. No radio input is invented.
export function geometryEdges(ids,tag){return ids.flatMap((a,i)=>ids.slice(i+1).map(b=>({a,b,live:a===tag||b===tag})));}
export function regionMean(region){
 if(!region||region.ambiguous||!Array.isArray(region.cells))return null;
 const cells=region.cells.filter(c=>Number.isFinite(c.w)&&c.w>=.85&&c.p?.length===2&&c.p.every(Number.isFinite));
 const sum=cells.reduce((s,c)=>s+c.w,0);if(!sum)return null;
 const p=[0,1].map(k=>cells.reduce((s,c)=>s+c.w*c.p[k],0)/sum);
 // Do not place the marker between disjoint high-likelihood regions.
 const nearest=region.cells.reduce((best,c)=>c.p?.length===2&&Math.hypot(c.p[0]-p[0],c.p[1]-p[1])<Math.hypot(best.p[0]-p[0],best.p[1]-p[1])?c:best,cells[0]);
 if(nearest.w<.85)return null;
 const spread=Math.sqrt(cells.reduce((s,c)=>s+c.w*((c.p[0]-p[0])**2+(c.p[1]-p[1])**2),0)/sum);
 return {p,spread};
}
export function forecastTrail(trail,bounds,now,horizon=1){
 const recent=trail.filter(s=>now-s.at<=2500&&s.at<=now).slice(-7);
 if(recent.length<4||now-recent.at(-1).at>750||recent.at(-1).at-recent[0].at<600||recent.some((s,i)=>i>0&&(s.at<=recent[i-1].at||s.at-recent[i-1].at>900)))return null;
 const times=recent.map(s=>(s.at-recent.at(-1).at)/1000),mean=times.reduce((a,b)=>a+b,0)/times.length,den=times.reduce((s,t)=>s+(t-mean)**2,0);
 if(!den)return null;
 const v=[0,1].map(k=>times.reduce((s,t,i)=>s+(t-mean)*recent[i].p[k],0)/den);
 const speed=Math.hypot(...v);if(speed<.08||speed>2.5)return null;
 const center=[0,1].map(k=>recent.reduce((s,r)=>s+r.p[k],0)/recent.length);
 const error=Math.sqrt(recent.reduce((s,r,i)=>s+(r.p[0]-center[0]-v[0]*(times[i]-mean))**2+(r.p[1]-center[1]-v[1]*(times[i]-mean))**2,0)/recent.length);
 if(error>.25)return null;
 const last=recent.at(-1).p;const path=[.25,.5,.75,1].map(f=>last.map((x,k)=>Math.max(bounds[k][0],Math.min(bounds[k][1],x+f*horizon*v[k]))));
 if(Math.hypot(path.at(-1)[0]-last[0],path.at(-1)[1]-last[1])<.05)return null;
 return {path,velocity:v,horizon};
}

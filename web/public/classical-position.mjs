// Deterministic bounded robust least-squares, independent of trained weights.
import {C,PAIRS,IDS} from './passive-pf.mjs';
import {geometryCheck,activeRaw,passiveRaw,passiveResult,maxExcess,GRID} from './fallback.mjs';
const huber=e=>Math.abs(e)<=2?.5*e*e:2*Math.abs(e)-2;
export function gridSolve(links,anchors,bounds,passive=false){
 geometryCheck(anchors,bounds,passive?4:3);if(links.length<3||new Set(links.flatMap(l=>passive?[l.i,l.j]:[l.i])).size<3)return null;
 const residual=(p,l)=>passive?((Math.hypot(p[0]-anchors[l.i][0],p[1]-anchors[l.i][1])+Math.hypot(p[0]-anchors[l.j][0],p[1]-anchors[l.j][1]))/C-l.tof_ns)/l.scale_ns:(Math.hypot(p[0]-anchors[l.i][0],p[1]-anchors[l.i][1])-l.distance_m)/l.scale_m;
 const cost=p=>links.reduce((s,l)=>s+(l.quality??1)*huber(residual(p,l)),0);let best=null,score=Infinity,dx=(bounds[0][1]-bounds[0][0])/40,dy=(bounds[1][1]-bounds[1][0])/40;
 const visit=p=>{let v=cost(p);if(v<score){score=v;best=p;}};for(let i=0;i<=40;i++)for(let j=0;j<=40;j++)visit([bounds[0][0]+i*dx,bounds[1][0]+j*dy]);
 for(let k=0;k<3;k++){const center=best;dx/=4;dy/=4;for(let i=-4;i<=4;i++)for(let j=-4;j<=4;j++)visit([Math.max(bounds[0][0],Math.min(bounds[0][1],center[0]+i*dx)),Math.max(bounds[1][0],Math.min(bounds[1][1],center[1]+j*dy))]);}
 // Reject ill-conditioned or ambiguous geometry instead of printing arbitrary positions.
 const h=.001,g=links.map(l=>[(residual([best[0]+h,best[1]],l)-residual([best[0]-h,best[1]],l))/(2*h),(residual([best[0],best[1]+h],l)-residual([best[0],best[1]-h],l))/(2*h),l.quality??1]);const xx=g.reduce((s,r)=>s+r[0]**2*r[2],0),yy=g.reduce((s,r)=>s+r[1]**2*r[2],0),xy=g.reduce((s,r)=>s+r[0]*r[1]*r[2],0);if(!Number.isFinite(score)||xx*yy-xy*xy<=1e-6*(xx+yy)**2||xx+yy<1e-9)return null;
 const fit=Math.sqrt(links.reduce((s,l)=>s+residual(best,l)**2,0)/links.length);
 // An inconsistent set of measurements must not produce a convincing but arbitrary point.
 // Four normalized residual units is an initial conservative demo gate, not calibrated accuracy.
 if(!Number.isFinite(fit)||fit>4)return null;
 return {position:best,uncertainty_m:null,pf:null,fit_residual:fit};
}
const empty=()=>({position:null,pf:null,uncertainty_m:null,status:'insufficient fresh links'});
export function activeGrid(body){geometryCheck(body.anchors,body.bounds,3);const links=body.links.filter(l=>Number.isInteger(l.anchor)&&l.anchor>=0&&l.anchor<3&&Number.isFinite(l.range_m)&&l.range_m>0&&l.range_m<=100&&l.quality!==0).map(l=>({i:l.anchor,...activeRaw(l),quality:body.link_adaptive===false?1:l.quality??1}));const p=new Set(links.map(l=>l.i)).size===3?gridSolve(links,body.anchors,body.bounds):null;return {...empty(),...(p??{}),status:p?'normal':'insufficient fresh links',estimator:'robust-grid',execution:'browser',links};}
// Experimental single-CIR detector: positive magnitude increase over measured
// background, excluding first two direct-path bins. Never invent variance.
export function residualDelay(current,mean,varBg,g,pair){if(![current,mean,varBg].every(a=>Array.isArray(a)&&a.length===128&&a.every(v=>Number.isFinite(v)&&v>=0)))return null;const peak=Math.max(...mean);if(peak<=0)return null;const [i,j]=PAIRS[pair];const limit=maxExcess(g.anchors,g.bounds_xy,i,j);for(let k=2;k<127&&GRID[k]<=limit;k++){const hit=j=>current[j]-mean[j]>Math.max(4*Math.sqrt(varBg[j]),.08*peak);if(hit(k)&&hit(k+1))return {delay:GRID[k],scale:Math.max(3,2*(GRID[1]-GRID[0])),source:'classical'};}return null;}
export function passiveClassical(body,kind){const g=body.geometry;geometryCheck(g.anchors,g.bounds_xy,4);const seen=new Set(),links=[];for(const l of body.links){if(!PAIRS[l.pair]||seen.has(l.pair)||l.quality===0)continue;seen.add(l.pair);const [i,j]=PAIRS[l.pair];const z=['residual','residual-grid'].includes(kind)?residualDelay(l.profiles[0],l.profiles[1],l.profiles[3],g,l.pair):passiveRaw(l,g);if(!z)continue;links.push({i,j,id:IDS[i]+'–'+IDS[j],tof_ns:z.delay+Math.hypot(g.anchors[i][0]-g.anchors[j][0],g.anchors[i][1]-g.anchors[j][1])/C,scale_ns:z.scale,quality:body.method==='original'?1:l.quality??1,source:'classical'});}
 if(kind==='residual')return {...passiveResult(links,g,body.pf,Date.now(),body.tracking_profile),estimator:'residual-experimental',execution:'browser'};
 const p=gridSolve(links,g.anchors,g.bounds_xy,true);return {...empty(),...(p??{}),status:p?(links.length===6?'normal':'degraded'):'insufficient fresh links',estimator:kind==='residual-grid'?'residual-grid-experimental':'robust-grid',execution:'browser',links,anchors:g.anchors,bounds:g.bounds_xy};}

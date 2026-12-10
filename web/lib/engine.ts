// U-FusePF active scalar-range adaptation; format 1 remains legacy-compatible.
export type XY=[number,number];
export type Mode='fixed'|'two-fixed'|'relative';
export type Pair=[number,number];
export type Raw=Record<string,number>;
export const IDS=[0,1,2,4];
export const TAG_LINKS:Pair[]=[[4,0],[4,1],[4,2]];
export const ANCHOR_LINKS:Pair[]=[[0,1],[0,2],[1,2]];
export const key=(i:number,j:number)=>`${Math.min(i,j)}-${Math.max(i,j)}`;
export const norm=(a:XY,b:XY)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
const finite=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x);
export const validXY=(a:unknown):a is XY=>Array.isArray(a)&&a.length===2&&a.every(x=>finite(x)&&Math.abs(x)<=10000);
export type Calibration={bias:XY,scale_m:number,range_min_m:number,range_max_m:number};
export type FusionCalibration={expert_bias:XY[],knots_m:number[],expert_scale_m:number[][],prior:number[],range_min_m:number,range_max_m:number,scale_multiplier:number};
export type Weights={format:number,anchor_ids:number[],tag_id:number,student_nu:number,provenance:string,models:Record<string,Calibration|FusionCalibration>,validation_confidence_threshold_m:number};
export type Prediction={d:number,s:number,q:number};
const BROAD_M=7*.299792458;
export function mixtureLogLikelihood(e:number,s:number){
 const good=Math.log(.95*3/8)-Math.log(s)-2.5*Math.log1p((e/s)**2/4);
 const broad=Math.log(.05*2/(Math.PI*Math.sqrt(3)))-Math.log(BROAD_M)-2*Math.log1p((e/BROAD_M)**2/3);
 const max=Math.max(good,broad);return max+Math.log(Math.exp(good-max)+Math.exp(broad-max));
}
export class Model {
 meta:Weights; sourceFormat:number; supportedLinks:string[];
 constructor(meta:Weights & {supported_links?:string[],shared_model?:FusionCalibration,link_overrides?:Record<string,FusionCalibration>}){
  this.sourceFormat=meta?.format;
  const all=[...TAG_LINKS,...ANCHOR_LINKS].map(p=>key(...p));
  this.supportedLinks=all;
  if(meta?.format===3){
   const links=meta.supported_links, overrides=meta.link_overrides;
   if(!Array.isArray(links)||!TAG_LINKS.every(p=>links.includes(key(...p)))||![3,6].includes(links.length)||new Set(links).size!==links.length||links.some(k=>!all.includes(k))||!meta.shared_model||!overrides||Array.isArray(overrides)||typeof overrides!=='object'||Object.keys(overrides).some(k=>!links.includes(k)))throw Error('Invalid compact topology');
   this.supportedLinks=links;
   meta={...meta,format:2,models:Object.fromEntries(links.map(k=>[k,Object.hasOwn(overrides,k)?overrides[k]:meta.shared_model!]))};
  }
  if(!meta||![1,2].includes(meta.format)||JSON.stringify(meta.anchor_ids)!=='[0,1,2]'||meta.tag_id!==4||meta.student_nu!==4||!['synthetic','measured-user-supplied','measured-public-ewine'].includes(meta.provenance)||meta.validation_confidence_threshold_m!==.25)throw Error('Invalid model format or topology (expected t4 / 3 anchors / tag 4)');
  for(const p of [...TAG_LINKS,...ANCHOR_LINKS]){
   if(!this.supportedLinks.includes(key(...p)))continue;
   const m=meta.models?.[key(...p)];
   if(!m||!finite(m.range_min_m)||!finite(m.range_max_m)||m.range_min_m<=0||m.range_max_m<m.range_min_m)throw Error('Invalid calibration '+key(...p));
   if(meta.format===1){if(!('bias' in m)||!validXY(m.bias)||!finite(m.scale_m)||m.scale_m<=0||m.scale_m>=10)throw Error('Invalid calibration');}
   else {if(!('expert_bias' in m)||!Array.isArray(m.expert_bias)||m.expert_bias.length!==2||!m.expert_bias.every(validXY)||!Array.isArray(m.knots_m)||!m.knots_m.length||!m.knots_m.every((v,i)=>finite(v)&&(!i||v>m.knots_m[i-1]))||!Array.isArray(m.expert_scale_m)||m.expert_scale_m.length!==2||!m.expert_scale_m.every(row=>Array.isArray(row)&&row.length===m.knots_m.length&&row.every(v=>finite(v)&&v>0))||!Array.isArray(m.prior)||m.prior.length!==2||!m.prior.every(v=>finite(v)&&v>0)||!finite(m.scale_multiplier)||m.scale_multiplier<=0)throw Error('Invalid fusion calibration');}
  }this.meta=meta;
 }
 predict(i:number,j:number,x:number):Prediction {
  if(!finite(x)||x<=.03||x>=100)throw Error('Invalid range '+key(i,j));
  const m=this.meta.models[key(i,j)];if(!m)throw Error('Unknown link');
  let d:number,s:number;
  const extrap=1+Math.max(0,m.range_min_m-x,x-m.range_max_m);
  if('expert_bias' in m){
   const interp=(ys:number[])=>{const xs=m.knots_m;if(x<=xs[0])return ys[0];for(let i=1;i<xs.length;i++)if(x<=xs[i])return ys[i-1]+(ys[i]-ys[i-1])*(x-xs[i-1])/(xs[i]-xs[i-1]);return ys[ys.length-1];};
   const ds=m.expert_bias.map(b=>Math.max(.01,x-b[0]-b[1]*x/10)),ss=m.expert_scale_m.map(interp),r=m.prior.map((v,i)=>v/ss[i]),w=r[0]/(r[0]+r[1]);
   d=w*ds[0]+(1-w)*ds[1];s=Math.hypot((w*ss[0]+(1-w)*ss[1])*m.scale_multiplier,.25*(ds[0]-ds[1]))*extrap;
  }else{d=Math.max(.01,x-m.bias[0]-m.bias[1]*x/10);s=m.scale_m*extrap;}
  const z=.25/s,u=z/Math.hypot(z,2),central=1.5*u-.5*u*u*u;
  const v=.25/(BROAD_M*Math.sqrt(3)),broad=2/Math.PI*(Math.atan(v)+v/(1+v*v));
  return {d,s,q:this.meta.format===2?.95*central+.05*broad:central};
 }
}
export function geometry(ref:XY[],r:Record<string,Prediction>,mode:Mode):XY[]{
 if(!['fixed','two-fixed','relative'].includes(mode)||ref.length!==3||!ref.every(validXY))throw Error('Invalid geometry');
 const a=ref.map(p=>[...p] as XY);
 if(mode!=='fixed'){
  const [b,d,e]=ANCHOR_LINKS.map(p=>r[key(...p)]?.d);if(![b,d,e].every(finite))throw Error('Missing anchor ranges');
  if(mode==='relative'){a[0]=[0,0];a[1]=[b,0];}
  const length=norm(a[0],a[1]);if(length<.15||Math.abs(b-length)>.4)throw Error('Inconsistent anchor baseline');
  const axis:XY=[(a[1][0]-a[0][0])/length,(a[1][1]-a[0][1])/length],normal:XY=[-axis[1],axis[0]];
  const u=(length*length+d*d-e*e)/(2*length),v2=d*d-u*u;if(v2<.025)throw Error('Degenerate or inconsistent anchor triangle');
  const side=(a[2][0]-a[0][0])*normal[0]+(a[2][1]-a[0][1])*normal[1],v=Math.sqrt(v2)*(mode==='relative'||side>=0?1:-1);
  a[2]=[a[0][0]+u*axis[0]+v*normal[0],a[0][1]+u*axis[1]+v*normal[1]];
 }
 const det=(a[1][0]-a[0][0])*(a[2][1]-a[0][1])-(a[1][1]-a[0][1])*(a[2][0]-a[0][0]);
 if(Math.abs(det)<.15)throw Error('Degenerate anchor geometry');return a;
}
// Robust nonlinear least squares, same soft-L1 objective as offline scipy reference.
export function solve(a:XY[],r:Prediction[]):{position:XY,residual:number}{
 let x:XY=[a.reduce((s,p)=>s+p[0],0)/3,a.reduce((s,p)=>s+p[1],0)/3];
 const cost=(p:XY)=>r.reduce((sum,m,i)=>sum+Math.hypot(1,(norm(p,a[i])-m.d)/(2*m.s))-1,0);
 let best=cost(x),lambda=1e-4;
 for(let it=0;it<80;it++){
  let h00=lambda,h01=0,h11=lambda,g0=0,g1=0;
  for(let i=0;i<3;i++){const dx=x[0]-a[i][0],dy=x[1]-a[i][1],n=Math.max(1e-9,Math.hypot(dx,dy)),m=r[i],e=(n-m.d)/m.s,jx=dx/(n*m.s),jy=dy/(n*m.s),w=1/Math.hypot(1,e/2);h00+=w*jx*jx;h01+=w*jx*jy;h11+=w*jy*jy;g0+=w*jx*e;g1+=w*jy*e;}
  const det=h00*h11-h01*h01;if(det<=0)break;
  const dx=(-h11*g0+h01*g1)/det,dy=(h01*g0-h00*g1)/det;if(Math.hypot(dx,dy)<1e-8)break;
  const p:XY=[x[0]+dx,x[1]+dy],c=cost(p);if(c<best){x=p;best=c;lambda=Math.max(1e-8,lambda/3);}else lambda*=10;
 }
 const residual=Math.sqrt(r.reduce((s,m,i)=>s+(norm(x,a[i])-m.d)**2,0)/3);if(!validXY(x)||!finite(residual)||residual>.65)throw Error('Inconsistent tag ranges');return {position:x,residual};
}
export class RNG {state:number;constructor(seed=42){this.state=seed>>>0||1;} next(){let x=this.state;x^=x<<13;x^=x>>>17;x^=x<<5;this.state=x>>>0;return (this.state+.5)/4294967296;} normal(){return Math.sqrt(-2*Math.log(this.next()))*Math.cos(2*Math.PI*this.next());}}
export class Tracker {
 model:Model;ref:XY[];mode:Mode;rng:RNG;particles:number[][]=[];w:number[]=[];last:number|null=null;
 constructor(model:Model,ref:XY[],mode:Mode='fixed',seed=42){if(mode!=='fixed'&&model.supportedLinks.length!==6)throw Error('Model supports fixed geometry only');this.model=model;this.ref=ref;this.mode=mode;this.rng=new RNG(seed);geometry(ref,{},'fixed');if(!['fixed','two-fixed','relative'].includes(mode))throw Error('Invalid mode');}
 reset(){this.particles=[];this.w=[];this.last=null;}
 update(raw:Raw,now:number){
  if(!finite(now)||(this.last!==null&&now<=this.last))throw Error('Nonmonotonic frame time');
  const pairs=this.mode==='fixed'?TAG_LINKS:[...TAG_LINKS,...ANCHOR_LINKS];const r:Record<string,Prediction>={};for(const p of pairs)r[key(...p)]=this.model.predict(...p,raw[key(...p)]);
  const a=geometry(this.ref,r,this.mode),tag=TAG_LINKS.map(p=>r[key(...p)]),fit=solve(a,tag),x=fit.position,n=200;
  if(this.last!==null&&now-this.last>2)this.reset();const dt=this.last===null?.18:Math.max(.02,Math.min(1,now-this.last));this.last=now;
  const init=(spread:number)=>{this.particles=Array.from({length:n},()=>[x[0]+spread*this.rng.normal(),x[1]+spread*this.rng.normal(),.2*this.rng.normal(),.2*this.rng.normal()]);this.w=Array(n).fill(1/n);};
  if(!this.particles.length)init(.2);else for(const p of this.particles){for(let k=0;k<2;k++){p[k]+=dt*p[k+2]+(.12+.25*dt)*this.rng.normal();p[k+2]=Math.max(-3,Math.min(3,p[k+2]+.35*this.rng.normal()));}}
  // Adaptive Student-t scale learned offline; likelihood is confidence-sensitive through scale.
  const logw=this.particles.map((p,i)=>Math.log(Math.max(this.w[i],1e-300))+tag.reduce((s,m,j)=>s+(this.model.meta.format===2?mixtureLogLikelihood(norm([p[0],p[1]],a[j])-m.d,m.s):-Math.log(m.s)-2.5*Math.log1p(((norm([p[0],p[1]],a[j])-m.d)/m.s)**2/4)),0));
  const max=Math.max(...logw),ex=logw.map(l=>Math.exp(l-max)),sum=ex.reduce((a,b)=>a+b,0);this.w=ex.map(v=>v/sum);
  let xy:XY=[0,0];for(let i=0;i<n;i++){xy[0]+=this.w[i]*this.particles[i][0];xy[1]+=this.w[i]*this.particles[i][1];}
  let uncertainty=Math.sqrt(this.w.reduce((s,w,i)=>s+w*norm(xy,[this.particles[i][0],this.particles[i][1]])**2,0)),ess=1/this.w.reduce((s,w)=>s+w*w,0);
  if(norm(xy,x)>1){init(.15);xy=x;uncertainty=.22;ess=n;}
  const cloud=this.particles.map(p=>p.slice(0,2));if(ess<n*(this.model.meta.format===2?.60:.5)){let j=0,c=this.w[0],u=this.rng.next();this.particles=Array.from({length:n},(_,i)=>{const t=(u+i)/n;while(j<n-1&&t>c)c+=this.w[++j];return [...this.particles[j]];});this.w.fill(1/n);}
  return {position:xy,anchors:a,particles:cloud,uncertainty_m:uncertainty,ess,range_residual_m:fit.residual,links:pairs.map(p=>{const k=key(...p);return {id:k,kind:p.includes(4)?'tag':'anchor',valid:true,range_m:raw[k],corrected_m:r[k].d,confidence:r[k].q};})};
 }
}

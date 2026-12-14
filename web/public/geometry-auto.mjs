import {IDS,PAIRS,direction,baseline,pairDistances,geometry,measurePair} from './motion-core.mjs';
import {synchronize} from './device-mode.mjs';
export async function calibrateRanges(boards,{req,wait,alive=()=>true,token,report=()=>{},tag=4,active2d=false,onEvent=()=>{}}){
 const ids=IDS.filter(id=>!active2d||id!==tag),pairs=PAIRS.filter(p=>p.every(id=>ids.includes(id))),bases={},samples={};
 boards=await synchronize(boards,'sensing',tag,{req,wait,alive,report});
 await Promise.all(boards.map(b=>req(b.ip,'/sense-role?role=stop',{method:'POST',headers:{'X-UWB-Request':'1'}})));
 for(let pass=0;pass<2&&alive();pass++)for(const [a,b] of pairs.flatMap(([a,b])=>[[a,b],[b,a]])){
  if(!alive())throw Error('Đã dừng');const k=direction(a,b);if(bases[k])continue;report(`Đo hình học ${a} → ${b} · lượt ${pass+1}/2`);
  const rows=await measurePair(boards,a,b,{req,wait,alive,token:token(),dwell:1800,onEvent:e=>onEvent({tx:a,rx:b,...e})});samples[k]=[...(samples[k]||[]),...rows];const base=baseline(samples[k]);if(base)bases[k]=base;
 }
 if(!alive())throw Error('Đã dừng');return {boards,bases,ds:pairDistances(bases)};
}
export function activeTriangle(ds,tag){const ids=IDS.filter(id=>id!==tag);if(ids.length!==3)throw Error('Invalid Tag');const get=(a,b)=>ds[PAIRS.findIndex(p=>p.includes(a)&&p.includes(b))]?.d;const [a,b,c]=[get(ids[0],ids[1]),get(ids[0],ids[2]),get(ids[1],ids[2])];if(![a,b,c].every(x=>Number.isFinite(x)&&x>0)||a+b<=c||a+c<=b||b+c<=a)throw Error('Cần đủ ba khoảng cách Anchor và tam giác hợp lệ.');const x=(a*a+b*b-c*c)/(2*a),y=Math.sqrt(b*b-x*x);if(y<.12*Math.max(a,b,c))throw Error('Ba Anchor gần thẳng hàng.');return {ids,points:[[0,0],[a,0],[x,y]],weak:false,rmse:0};}
export function layout2d(g){const points=g.points.map(p=>p.slice(0,2));if(g.points.some(p=>p.length===3&&Math.abs(p[2])>0.10))throw Error('Bốn node không đồng phẳng (chênh > 10 cm). Passive CIR cũ chỉ định vị 2D; không thể nhập chiếu 2D như khoảng cách thật.');const bounds=[0,1].map(k=>[Math.min(...points.map(p=>p[k]))-.5,Math.max(...points.map(p=>p[k]))+.5]);if(bounds.some(b=>b[1]-b[0]>50))throw Error('Vùng vượt giới hạn editor 50 m');return {points,bounds};}
export const geometry3d=geometry;

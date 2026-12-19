export const IDS=[0,1,2,4];
export const DEFAULT_IPS=['192.168.1.45','192.168.1.46','192.168.1.44','192.168.1.43'];
export const rangingMode=m=>m==='active'||m==='fixed';
export const matches=(h,id,mode,tag)=>h?.id===id&&h.mode===mode&&h.tag_id===tag&&h.role===(!rangingMode(mode)?'fixed':id===tag?'tag':'anchor');
export const validHealth=h=>IDS.includes(h?.id)&&IDS.includes(h.tag_id)&&['active','passive','sensing','light','fixed','hybrid'].includes(h.mode)&&h.role===(!rangingMode(h.mode)?'fixed':h.id===h.tag_id?'tag':'anchor');
export async function request(ip,path,options={}){const r=await fetch('http://'+ip.replace(/^http:\/\//,'')+path,{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(5000),...options});if(!r.ok)throw Error('HTTP '+r.status);return r.json();}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
export async function identify(ips,{req=request,alive=()=>true,wait=sleep}={}){
 const results=await Promise.all(ips.map(async ip=>{let error;for(let i=0;i<3&&alive();i++){try{return {ip,h:await req(ip,'/health')};}catch(e){error=e;await wait(350);}}throw Error(ip+': '+(error?.message||'cancelled'));}));
 if(!alive())throw Error('Đã dừng');
 if(!results.every(b=>validHealth(b.h))||new Set(results.map(b=>b.h.id)).size!==4)throw Error('Wrong device ID or old firmware; verify Node 0, 1, 2, 4.');
 return IDS.map(id=>results.find(b=>b.h.id===id));
}
export async function synchronize(boards,mode,tag,{req=request,alive=()=>true,wait=sleep,report=()=>{},rounds=5,polls=8}={}){
 if(!['active','passive','sensing','light','fixed','hybrid'].includes(mode)||!IDS.includes(tag)||boards.length!==4||!boards.every(b=>validHealth(b.h))||new Set(boards.map(b=>b.h.id)).size!==4)throw Error('Invalid board configuration');
 const check=()=>{if(!alive())throw Error('Đã dừng');};
 const post=(b,path)=>req(b.ip,path,{method:'POST',headers:{'X-UWB-Request':'1'}});
 const ensure=async b=>{for(let attempt=0;attempt<rounds;attempt++){
  check();let h;try{h=await req(b.ip,'/health');}catch{}check();
  if(matches(h,b.h.id,mode,tag))return;
  // Never write to an unidentified board or repeatedly reboot an offline board.
  if(h&&validHealth(h)&&h.id===b.h.id){report('Node '+h.id+': switching '+h.mode+' → '+mode);try{await post(b,`/mode?target=${mode}&tag=${tag}`);}catch{} }
  for(let k=0;k<polls;k++){await wait(1000);check();try{h=await req(b.ip,'/health');if(matches(h,b.h.id,mode,tag))return;}catch{}}
 }throw Error('Not all boards switched: Node '+b.h.id+' has not confirmed '+mode);};
 check();if(boards.every(b=>matches(b.h,b.h.id,mode,tag)))return boards;
 // Stop the passive coordinator before mode writes. Even if the response is lost,
 // allow its existing five-second lease to expire before switching radio roles.
 const coordinator=boards.find(b=>b.h.id===0);if(['passive','light'].includes(coordinator.h.mode)){try{await post(coordinator,'/scan?run=0');}catch{}await wait(5500);check();}
 if(boards.some(b=>['sensing','hybrid'].includes(b.h.mode))){await Promise.all(boards.filter(b=>['sensing','hybrid'].includes(b.h.mode)).map(async b=>{if(b.h.mode==='hybrid'){try{await post(b,'/hybrid-stop');}catch{}}try{await post(b,'/sense-role?role=stop');}catch{}}));await wait(2400);check();}
 const oldTags=boards.filter(b=>rangingMode(b.h.mode)&&b.h.role==='tag'&&(!rangingMode(mode)||b.h.id!==tag));
 for(const b of oldTags)await ensure(b);
 const rest=boards.filter(b=>!oldTags.includes(b)&&(!rangingMode(mode)||b.h.id!==tag));await Promise.all(rest.map(ensure));check();
 if(rangingMode(mode))await ensure(boards.find(b=>b.h.id===tag));
 const final=await identify(boards.map(b=>b.ip),{req,alive,wait});if(!final.every(b=>matches(b.h,b.h.id,mode,tag)))throw Error('Not all boards switched; tracking blocked');return final;
}
export function saveConfiguration(boards,tag,changed=false){localStorage.setItem('uwb-node-ips-v1',JSON.stringify(boards.map(b=>b.ip.replace(/^http:\/\//,''))));localStorage.setItem('uwb-active-tag-id',String(tag));localStorage.setItem('active-tag-ip',boards.find(b=>b.h.id===tag).ip.replace(/^http:\/\//,''));if(changed){for(let j=localStorage.length-1;j>=0;j--){const k=localStorage.key(j);if(k?.startsWith('ufusepf-background-'))localStorage.removeItem(k);}}}
export function stopOtherTabs(){localStorage.setItem('uwb-stop-tracking',String(Date.now())+'-'+Math.random());}

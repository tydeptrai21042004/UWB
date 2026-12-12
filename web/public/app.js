'use strict';
const $ = id => document.getElementById(id);
const ids = [0, 1, 2, 4];
const pairs = [[0,1],[0,2],[0,3],[1,2],[1,3],[2,3]];
const linkIds = pairs.map(([i,j]) => `${ids[i]}–${ids[j]}`);
const fmt = x => Number.isFinite(x) ? x.toFixed(2) : '—';
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const session = crypto.getRandomValues(new Uint32Array(1))[0] || 1;
let epoch = 0, seq = crypto.getRandomValues(new Uint32Array(1))[0], feedback = 0;
let config = null, geometry = null, pf = null, history = [], last = null, lastAt = null;
let bg = {}, rings = pairs.map(() => []), cal = null, modelInfo = null;
let state = {}, connecting = false, modelRequest = 0;
const stats = rows => {
  const mean = Array.from({length:128}, (_,i) => rows.reduce((s,r) => s+r[i],0)/rows.length);
  return [mean, mean.map((m,i) => rows.reduce((s,r) => s+(r[i]-m)**2,0)/rows.length)];
};
const key = () => 'ufusepf-background-v63:'+JSON.stringify([geometry,config.ips]);
const validPoint = p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite);
const validSamples = a => Array.isArray(a) && a.length===128 && a.every(x=>Number.isFinite(x)&&x>=0&&x<=1e6) && a.some(x=>x>0);
const put = (id, value) => { if ($(id).textContent !== String(value)) $(id).textContent = value; };
const width = (id, value) => { $(id).style.width = `${Math.max(0,Math.min(100,value))}%`; };
function pill(el, text, tone='') { el.className = 'pill'+(tone?' '+tone:''); el.textContent = text; }
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text!==undefined) e.textContent=text; return e; }

// Build fixed, accessible diagnostic rows once; update values without moving focus.
const deviceRows = ids.map(id => {
  const row=el('div','device-row'), icon=el('span','node-icon',`N${id}`), meta=el('div','device-meta');
  const name=el('strong','',`Node ${id}`), address=el('small','','Not configured'), badge=el('span','pill','Not checked');
  meta.append(name,address); row.append(icon,meta,badge); $('devices').append(row);
  return {address,badge};
});
const observationRows = linkIds.map(id=>{
  const row=el('tr'), name=el('th','',id);name.scope='row';name.style.background='transparent';
  const tof=el('td','','—'), scale=el('td','','—'), cell=el('td'), badge=el('span','pill','Pending');
  cell.append(badge);row.append(name,tof,scale,cell);$('observations').append(row);return {tof,scale,badge};
});
const calibrationRows = linkIds.map(id=>{
  const row=el('div','cal-item'), label=el('div'), count=el('span','','0/30'), meter=el('div','meter'), fill=el('span');
  label.append(el('span','',id),count);meter.append(fill);row.append(label,meter);$('cal-links').append(row);return {count,fill};
});

function draw(s) {
  const c=$('map'), ctx=c.getContext('2d'), rect=c.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const w=rect.width,h=rect.height,dpr=Math.min(window.devicePixelRatio||1,3);
  const px=Math.round(w*dpr),py=Math.round(h*dpr);
  if(c.width!==px||c.height!==py){c.width=px;c.height=py;}
  ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
  const b=s.bounds;
  if(!Array.isArray(b)||b.length!==2||!b.every(r=>Array.isArray(r)&&r.length===2&&r.every(Number.isFinite)&&r[1]>r[0]))return;
  const dx=b[0][1]-b[0][0],dy=b[1][1]-b[1][0], pad=w<420?35:48;
  const scale=Math.min((w-2*pad)/dx,(h-2*pad)/dy);
  if(scale<=0)return;
  const rw=dx*scale,rh=dy*scale,left=(w-rw)/2,top=(h-rh)/2;
  const point=p=>[left+(p[0]-b[0][0])*scale,top+(b[1][1]-p[1])*scale];
  ctx.fillStyle='#fff';ctx.fillRect(left,top,rw,rh);
  const gridStep=span=>{const raw=span/Math.max(2,Math.floor(Math.min(w,h)/55));const magnitude=10**Math.floor(Math.log10(raw));return [1,2,5,10].map(x=>x*magnitude).find(x=>x>=raw)||raw;};
  const step=gridStep(Math.max(dx,dy));
  ctx.font='11px system-ui';ctx.lineWidth=1;ctx.textBaseline='middle';
  for(let x=Math.ceil(b[0][0]/step)*step,n=0;x<=b[0][1]+step*1e-7&&n<100;x+=step,n++){
    const [px]=point([x,b[1][0]]);ctx.strokeStyle='#e5edef';ctx.beginPath();ctx.moveTo(px,top);ctx.lineTo(px,top+rh);ctx.stroke();ctx.fillStyle='#637d87';ctx.textAlign='center';ctx.fillText(Number(x.toPrecision(5)).toString(),px,top+rh+15);
  }
  for(let y=Math.ceil(b[1][0]/step)*step,n=0;y<=b[1][1]+step*1e-7&&n<100;y+=step,n++){
    const [,py]=point([b[0][0],y]);ctx.strokeStyle='#e5edef';ctx.beginPath();ctx.moveTo(left,py);ctx.lineTo(left+rw,py);ctx.stroke();ctx.fillStyle='#637d87';ctx.textAlign='right';ctx.fillText(Number(y.toPrecision(5)).toString(),left-8,py);
  }
  ctx.strokeStyle='#aebfc7';ctx.strokeRect(left,top,rw,rh);ctx.fillStyle='#526e78';ctx.textAlign='right';ctx.fillText('x (m)',left+rw,top+rh+29);ctx.textAlign='left';ctx.fillText('y (m)',left,top-23);
  ctx.save();ctx.beginPath();ctx.rect(left,top,rw,rh);ctx.clip();
  ctx.strokeStyle='#087c76';ctx.globalAlpha=.72;ctx.lineWidth=2;ctx.lineJoin='round';ctx.lineCap='round';ctx.beginPath();let started=false;
  for(const p of s.history||[]){if(!validPoint(p)){started=false;continue;}const [x,y]=point(p);if(started)ctx.lineTo(x,y);else ctx.moveTo(x,y);started=true;}ctx.stroke();ctx.globalAlpha=1;
  if(validPoint(s.position)){
    const [x,y]=point(s.position);if(Number.isFinite(s.uncertainty_m)&&s.uncertainty_m>=0){const r=s.uncertainty_m*scale;ctx.fillStyle='#087c7617';ctx.strokeStyle='#087c76';ctx.lineWidth=1.4;ctx.setLineDash([5,4]);ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fill();ctx.stroke();ctx.setLineDash([]);}
    ctx.fillStyle='#087c76';ctx.strokeStyle='#fff';ctx.lineWidth=2.5;ctx.beginPath();ctx.arc(x,y,7,0,Math.PI*2);ctx.fill();ctx.stroke();
  } else if(validPoint(s.last_known)){
    const [x,y]=point(s.last_known);ctx.strokeStyle='#82949c';ctx.lineWidth=2;ctx.beginPath();ctx.arc(x,y,6,0,Math.PI*2);ctx.stroke();
  }
  ctx.restore();
  (s.anchors||[]).forEach((p,i)=>{if(!validPoint(p))return;const [x,y]=point(p), online=(s.online||[]).includes(ids[i]);ctx.fillStyle=online?'#08734e':s.checked?'#ad3431':'#8799a2';ctx.strokeStyle='#fff';ctx.lineWidth=1.5;ctx.beginPath();ctx.rect(x-6,y-6,12,12);ctx.fill();ctx.stroke();ctx.font='600 11px system-ui';ctx.textAlign=x>w-55?'right':'left';ctx.fillText('N'+ids[i],x+(x>w-55?-10:10),y<top+10?y+15:y-12);});
}

function statusDescription(s) {
  const names={
    idle:['Not connected','Connect the four ESP32 nodes to start acquisition.','neutral'],
    connecting:['Connecting','Checking the inference backend and preparing device acquisition.','neutral'],
    acquiring:['Checking devices','Waiting for the first acquisition cycle.','neutral'],
    normal:['Normal tracking','Six valid links are contributing to the current estimate.','good'],
    degraded:['Degraded tracking',`${s.links?.length||0} valid links are contributing. Some observations are unavailable.`,'warn'],
    calibrating:['Background calibration','Keep the room empty until all six links are calibrated.','warn'],
    weights:['Model unavailable','Upload valid trained JavaScript weights to enable inference.','warn'],
    insufficient:['Insufficient fresh observations','At least three valid links are needed. Check node connectivity and calibration.','warn'],
    stale:['Waiting for a fresh estimate','The previous estimate has expired; no current position is shown.','warn'],
    error:['Connection / inference error',s.runtime_error||'Acquisition or inference failed. Retrying while connected.','bad']
  };return names[s.status]||names.insufficient;
}
function renderModel(){
  const m=modelInfo, ready=Boolean(m?.ready), synthetic=ready&&m.provenance==='synthetic';
  const banner=$('model-ready');banner.dataset.tone=ready?(synthetic?'warn':'good'):m?'bad':'neutral';
  put('model-ready',ready?(synthetic?'Synthetic diagnostic weights — not measured validation':'Trained weights loaded'):m?'Model not ready':'Checking model…');
  put('model',ready?m.method||'U-FusePF':'—');put('provenance',ready?m.provenance||'Unspecified':'—');
  const message=m?.error||'';put('error',message);$('error').hidden=!message;
}
function render(s) {
  state=s;const online=s.online||[],links=s.links||[],hasPosition=validPoint(s.position);
  const [title,detail,tone]=statusDescription(s);put('status',title);put('status-detail',detail);$('status-banner').dataset.tone=tone;
  put('position',hasPosition?s.position.map(fmt).join(', '):'—');put('position-note',hasPosition?'x, y · current estimate':'No current estimate');
  put('unc',hasPosition?fmt(s.uncertainty_m):'—');put('links',(s.checked?links.length:'—')+' / 6');put('online',(s.checked?online.length:'—')+' / 4');
  width('link-meter',links.length/6*100);width('node-meter',online.length/4*100);
  put('node-note',s.checked?(online.length===4?'All nodes reachable':`${4-online.length} unreachable`):'Awaiting connection');
  put('last',validPoint(s.last_known)?`Last known: (${s.last_known.map(fmt).join(', ')}) m${lastAt!==null?' · '+new Date(lastAt).toLocaleTimeString():''}`:'No previous estimate');
  put('updated',s.updatedAt?'Acquired '+new Date(s.updatedAt).toLocaleTimeString():'No acquisition yet');
  if(s.bounds){put('room-size',`${fmt(s.bounds[0][1]-s.bounds[0][0])} × ${fmt(s.bounds[1][1]-s.bounds[1][0])} m · configured bounds`);}else put('room-size','Waiting for room geometry');
  $('map-empty').hidden=hasPosition||validPoint(s.last_known);$('map').setAttribute('aria-label',hasPosition?`Room map. Estimated position ${s.position.map(fmt).join(', ')} metres.`:validPoint(s.last_known)?'Room map. Last known position and historical trail; no current estimate.':'Room map. No current estimate.');
  if(!hasPosition&&validPoint(s.last_known))put('position-note','Last known position is on map');
  pill($('device-summary'),s.checked?`${online.length}/4 reachable`:'Not checked',s.checked?(online.length===4?'good':'warn'):'');
  ids.forEach((id,i)=>{const r=deviceRows[i],on=online.includes(id);r.address.textContent=config?config.ips[i].replace('http://',''):'Not configured';pill(r.badge,s.checked?(on?'Reachable':'Unreachable'):'Not checked',s.checked?(on?'good':'bad'):'');});
  linkIds.forEach((id,i)=>{const l=links.find(v=>v.id===id),row=observationRows[i];row.tof.textContent=l?fmt(l.tof_ns):'—';row.scale.textContent=l?fmt(l.scale_ns):'—';pill(row.badge,l?'Valid':s.checked?'No data':'Pending',l?'good':'');});
  const counts=linkIds.map((id,i)=>bg[i]?30:Math.min(30,s.calibration_progress?.[id]||0));
  const complete=counts.filter(v=>v===30).length,total=counts.reduce((a,b)=>a+b,0),pct=Math.round(total/180*100);
  put('progress',`${complete} / 6 links calibrated`);put('cal-count',`${pct}%`);width('cal-meter',pct);
  calibrationRows.forEach((r,i)=>{r.count.textContent=`${counts[i]}/30`;r.fill.style.width=`${counts[i]/30*100}%`;});
  pill($('cal-state'),cal?'In progress':complete===6?'Calibrated':'Not calibrated',cal?'warn':complete===6?'good':'');
  $('cal').disabled=!config||Boolean(cal);put('cal',cal?'Calibration in progress…':complete===6?'Recalibrate empty room':'Start empty-room calibration');
  $('download').disabled=!s.updatedAt&&!s.history?.length;$('clear-history').disabled=!s.history?.length;
  renderModel();draw(s);
}

function controls(){
  const active=Boolean(config);ids.forEach(id=>$('ip'+id).disabled=active||connecting);
  $('connect-button').disabled=active||connecting;$('disconnect').disabled=!active&&!connecting;$('refresh-model').disabled=active||connecting;
  put('connect-button',connecting?'Connecting…':active?'Connected':'Connect nodes');put('session-label',connecting?'Connecting':active?'Session active':'Disconnected');
  $('session-dot').className='dot'+(connecting?' pending':active?' active':'');pill($('connect-state'),connecting?'Connecting':active?'Active':'Idle',active?'good':connecting?'warn':'');
}
function ip(value) {
  const parts=value.trim().split('.');if(parts.length!==4||parts.some(p=>!/^\d{1,3}$/.test(p)))throw Error('Enter four valid private IPv4 addresses.');
  const a=parts.map(Number);if(a.some(n=>n>255)||!(a[0]===10||a[0]===192&&a[1]===168||a[0]===172&&a[1]>=16&&a[1]<=31))throw Error('Enter private IPv4 addresses only.');return 'http://'+a.join('.');
}
async function node(c,i,path,method='GET'){
  const r=await fetch(c.ips[i]+path,{method,headers:method==='POST'?{'X-UWB-Request':'1'}:{},cache:'no-store',credentials:'omit',redirect:'error',signal:AbortSignal.any([c.controller.signal,AbortSignal.timeout(path==='/health'&&!c.checked?15000:1000)])});
  if(!r.ok)throw Error('Node '+ids[i]+' HTTP '+r.status);return r.json();
}
async function api(body,signal){
  const opts=body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)};
  opts.signal=signal?AbortSignal.any([signal,AbortSignal.timeout(30000)]):AbortSignal.timeout(30000);
  const r=await fetch('/api/track',opts);let data;try{data=await r.json();}catch{throw Error(`Inference API returned an invalid response (HTTP ${r.status}).`);}
  if(!r.ok)throw Error(data.error||`Inference API unavailable (HTTP ${r.status}).`);return data;
}
function base(online=[],checked=false){
  return {online,checked,anchors:geometry?.anchors,bounds:geometry?.bounds_xy,history:history.slice(),links:[],position:null,last_known:last,last_age_s:lastAt===null?null:(Date.now()-lastAt)/1000,model:modelInfo?.ready?modelInfo:null,weight_error:modelInfo?.error,calibrated_links:Object.keys(bg).length,calibration_progress:cal?Object.fromEntries(linkIds.map((id,k)=>[id,bg[k]?30:cal[k].length])):null,updatedAt:null};
}
function markGap(){if(history.length&&history.at(-1)!==null){history.push(null);if(history.length>1000)history.shift();}}
async function refreshModel(){
  const request=++modelRequest;$('refresh-model').disabled=true;modelInfo=null;renderModel();
  try{const m=await api();if(request!==modelRequest)return;modelInfo=m;geometry=m.geometry;}
  catch(e){if(request!==modelRequest)return;modelInfo={ready:false,error:e.message};}
  finally{if(request===modelRequest){controls();render({...base(),status:'idle'});}}
}
async function cycle(c){
  const generation=epoch,online=[];const current=()=>config===c&&generation===epoch;
  await Promise.all(ids.map(async(id,i)=>{try{const h=await node(c,i,'/health');if(h.id===id)online.push(id);}catch{}}));
  if(!current())return;c.online=online;c.checked=true;
  const frames={};
  for(let k=0;k<pairs.length;k++){
    if(!current())return;const [i,j]=pairs[k];if(!online.includes(ids[i])||!online.includes(ids[j]))continue;
    seq=(seq+1)>>>0;
    try{await node(c,i,'/pulse?cmd='+encodeURIComponent(seq+','+ids[j]),'POST');await sleep(75);if(!current())return;const r=await node(c,j,'/cir?seq='+seq+'&tx='+ids[i]);if(validSamples(r.samples))frames[k]=r.samples;}catch{}
    await sleep(45);
  }
  if(!current())return;
  for(let k=0;k<6;k++){
    const a=frames[k];if(!a){rings[k]=[];if(cal&&!bg[k])cal[k]=[];continue;}
    rings[k].push(a);if(rings[k].length>8)rings[k].shift();
    if(cal&&!bg[k]){cal[k].push(a);if(cal[k].length===30)bg[k]=stats(cal[k]);}
  }
  if(cal&&Object.keys(bg).length===6){cal=null;try{localStorage.setItem(key(),JSON.stringify(bg));}catch{}}
  let s=base(online,true);s.updatedAt=Date.now();
  if(cal)s.status='calibrating';
  else if(!modelInfo?.ready)s.status='weights';
  else{
    const links=[];
    for(let k=0;k<6;k++)if(frames[k]&&bg[k]&&rings[k].length===8)links.push({pair:k,profiles:[frames[k],bg[k][0],stats(rings[k])[1],bg[k][1]]});
    if(links.length>=3){
      const result=await api({links,pf},c.controller.signal);if(!current())return;
      s={...s,...result,status:['normal','degraded'].includes(result.status)?result.status:'insufficient'};
      if(validPoint(s.position)){pf=s.pf;last=s.position;lastAt=Date.now();history.push(last);if(history.length>1000)history.shift();s.last_known=last;s.last_age_s=0;}else{s.position=null;s.uncertainty_m=null;}
      delete s.pf;
    }else s.status='insufficient';
  }
  if(!current())return;if(!validPoint(s.position))markGap();s.history=history.slice();render(s);
  put('connection',online.length?`${online.length} of 4 nodes reachable · JavaScript inference backend`:'No nodes reachable. Check IPs, Wi-Fi P412, browser local-network permission, and firmware origin. Retrying…');
  const pos=s.position||[0,0],status=s.status==='normal'?1:s.status==='degraded'?2:cal?3:4;
  const msg=['S',1,session,++feedback,1,0,status,modelInfo?.provenance==='synthetic'?1:0,...pos.map(v=>v.toFixed(4)),-1,s.links.length,s.uncertainty_m??-1].join(',');
  await Promise.all(ids.map((id,i)=>online.includes(id)&&current()?node(c,i,'/feedback?cmd='+encodeURIComponent(msg),'POST').catch(()=>{}):null));
}
async function run(c){
  while(config===c){
    const generation=epoch;
    try{await cycle(c);}catch(e){if(config!==c||generation!==epoch)continue;markGap();render({...base(c.online||[],Boolean(c.checked)),status:'error',runtime_error:e.message,updatedAt:Date.now()});put('connection',e.message);}
    await sleep(120);
  }
}
$('connect').addEventListener('submit',async e=>{
  e.preventDefault();if(config||connecting)return;
  let ips;
  try{ips=ids.map(id=>ip($('ip'+id).value));if(new Set(ips).size!==4)throw Error('Use four distinct node addresses.');}
  catch(e){put('connection',e.message);return;}
  connecting=true;const generation=++epoch;++modelRequest;controls();render({...base(),status:'connecting'});
  try{
    const m=await api();if(generation!==epoch)return;modelInfo=m;geometry=m.geometry;
    if(!geometry?.anchors||!geometry?.bounds_xy)throw Error('The inference API did not return room geometry.');
    try{localStorage.setItem('uwb-node-ips-v1',JSON.stringify(ips.map(v=>v.slice(7))));}catch{}
    config={ips,controller:new AbortController(),online:[],checked:false};pf=null;history=[];last=null;lastAt=null;bg={};rings=pairs.map(()=>[]);cal=null;
    try{const stored=JSON.parse(localStorage.getItem(key())||'{}');if(Object.keys(stored).length===6&&pairs.every((_,i)=>Array.isArray(stored[i])&&stored[i].length===2&&stored[i].every(r=>Array.isArray(r)&&r.length===128&&r.every(v=>Number.isFinite(v)&&v>=0))))bg=stored;}catch{}
    connecting=false;controls();render({...base(),status:'acquiring'});put('connection','Checking devices. Grant local network access if prompted.');void run(config);
  }catch(e){if(generation!==epoch)return;connecting=false;controls();render({...base(),status:'error',runtime_error:e.message});put('connection',e.message);}
});
$('disconnect').addEventListener('click',()=>{
  ++epoch;++modelRequest;connecting=false;if(config)config.controller.abort();config=null;if(cal)bg={};cal=null;pf=null;rings=pairs.map(()=>[]);markGap();controls();render({...base(),status:'idle'});put('connection','Disconnected. Live acquisition stopped. Reconnect to start a new session.');
});
$('cal').addEventListener('click',()=>{
  if(!config||cal||!confirm('Confirm the room is empty. This will replace background calibration and clear the current trajectory.'))return;
  ++epoch;cal=pairs.map(()=>[]);try{localStorage.removeItem(key());}catch{}bg={};rings=pairs.map(()=>[]);pf=null;history=[];last=null;lastAt=null;render({...base(config.online,config.checked),status:'calibrating'});
});
$('clear-history').addEventListener('click',()=>{history=[];if(validPoint(state.position))history.push(state.position);render({...state,history:history.slice()});});
$('download').addEventListener('click',()=>{const {pf:ignored,...snapshot}=state;const url=URL.createObjectURL(new Blob([JSON.stringify({...snapshot,exportedAt:new Date().toISOString()},null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='uwb-session-'+new Date().toISOString().replace(/[:.]/g,'-')+'.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);});
$('refresh-model').addEventListener('click',()=>{if(!config&&!connecting)void refreshModel();});
new ResizeObserver(()=>draw(state)).observe($('map'));
// Suppress stale current positions while a slow API request is in flight.
setInterval(()=>{if(config&&validPoint(state.position)&&lastAt!==null&&Date.now()-lastAt>5000){markGap();render({...base(config.online,config.checked),status:'stale',updatedAt:state.updatedAt});}},500);
try{const saved=JSON.parse(localStorage.getItem('uwb-node-ips-v1')||'null');if(Array.isArray(saved)&&saved.length===4){const valid=saved.map(ip);if(new Set(valid).size===4)ids.forEach((id,i)=>$('ip'+id).value=valid[i].slice(7));}}catch{}
controls();render({...base(),status:'idle'});void refreshModel();

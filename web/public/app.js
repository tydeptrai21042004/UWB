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
let CAL_SAMPLES=5; const RING_SAMPLES=8, LINK_TEST_SAMPLES=3;
const STATIONARY_MS=30000;
let CAL_WINDOW_MS=60000; const HEALTH_INTERVAL_MS=5000, LINK_FRESH_MS=45000;
const SCAN_TRIAL_MS=20000, DIRECT_TRIAL_MS=18000, CAL_MAX_MS=360000;
const CIR_POLL_MS=1200, WINDOW_MAX_MS=15000, OBS_MAX_MS=2500;
const directed=[[0,1],[0,2],[0,4],[1,2],[1,4],[2,4],[1,0],[2,0],[4,0],[2,1],[4,1],[4,2]];
let localCapture=null,captureFrames=[],capturePending={},captureGeometry=null,captureBackground=null;
let ringTimes=pairs.map(()=>[]), pendingFrames={}, directedStats=directed.map(()=>({attempts:0,successes:0,at:0,recent:[]})), batchBoot={}, scanStart=null, scanNext=null, batchSeen={};
function resetBatch(){ringTimes=pairs.map(()=>[]);pendingFrames={};directedStats=directed.map(()=>({attempts:0,successes:0,at:0,recent:[]}));batchBoot={};scanStart=null;scanNext=null;batchSeen={};}
function clearLive(){localCapture=null;capturePending={};rings=pairs.map(()=>[]);ringTimes=pairs.map(()=>[]);pendingFrames={};pf=null;}
function trimRing(k,now){while(ringTimes[k].length&&now-ringTimes[k][0]>WINDOW_MAX_MS){ringTimes[k].shift();rings[k].shift();}}
function quality(k,at,now){const r=directedStats[k];return Math.max(.1,Math.min(1,((r.recent.filter(x=>x.ok).length+2)/(r.recent.length+2))*Math.exp(-Math.max(0,now-at)/3000)));}

let referenceMode="none"; // occupied references are experimental and session-only
let calPausedAt=0,calRadioPausedAt=0,calStartedAt=0,calHardUntil=0,calUntil=0, calNotice='', radio=pairs.map(()=>({hits:[],attempts:0,successes:0,error:'',lastAt:null}));
const resetRadio=()=>{radio=pairs.map(()=>({hits:[],attempts:0,successes:0,error:'',lastAt:null}));};
function radioSnapshot(){
  const now=Date.now();
  return radio.map((r,k)=>({id:linkIds[k],attempts:r.attempts,successes:r.successes,
    recent:r.hits.filter(t=>now-t<=LINK_FRESH_MS).length,lastAt:r.lastAt,error:r.error,paused:Boolean(cal&&bg[k])}));
}
function finishCalibration(reason){
  globalThis.uwbSession?.update(Object.keys(bg).length>=3&&!/aborted|restarted|interrupted|changed|No genuine/i.test(reason)?(Object.keys(bg).length===6?"ready":"partial"):"error",null,reason);
  cal=null;calPausedAt=0;calRadioPausedAt=0;calUntil=0;calNotice=reason;clearLive();
  if(!config?.scheduler&&referenceMode==='empty'&&Object.keys(bg).length===6){try{localStorage.setItem(key(),JSON.stringify(bg));}catch{}}
}
function expireCalibration(){
  if(cal&&Date.now()-calStartedAt>=STATIONARY_MS&&((calHardUntil&&Date.now()>=calHardUntil)||(!calPausedAt&&!calRadioPausedAt&&Date.now()>=calUntil))){const n=Object.keys(bg).length;
    finishCalibration(`Calibration stopped after ${CAL_WINDOW_MS/1000} s: ${n}/6 links calibrated. ${n>=3?'Tracking can use the calibrated links after fresh samples arrive.':'Fewer than three calibrated links; check radio errors and retry.'}`);
    return true;
  }return false;
}
const stats = rows => {
  const mean = Array.from({length:128}, (_,i) => rows.reduce((s,r) => s+r[i],0)/rows.length);
  return [mean, mean.map((m,i) => rows.reduce((s,r) => s+(r[i]-m)**2,0)/rows.length)];
};
function backgroundStats(rows){if(rows.length<10)return stats(rows);const n=rows.length,cut=Math.floor(n*.1);const cols=Array.from({length:128},(_,i)=>rows.map(r=>r[i]).sort((a,b)=>a-b).slice(cut,n-cut));const mean=cols.map(r=>r.reduce((a,b)=>a+b,0)/r.length);return [mean,cols.map((r,i)=>r.reduce((a,b)=>a+(b-mean[i])**2,0)/r.length)];}
function observationAge(c,estimator){return c?.direct&&c.pacer&&["residual","residual-grid"].includes(estimator)?c.pacing.maxAge:OBS_MAX_MS;}
function readyRadio(c){return !c?.scheduler||(!c.radioBlocked&&c.online?.length===4&&(c.health?.every(h=>h?.status==='ready')??true)&&radioSnapshot().filter(r=>r.recent>=1).length>=3);}
const key = () => 'ufusepf-background-scheduler-v2:'+JSON.stringify([geometry,config.ips]);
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
  const row=el('div','cal-item'), label=el('div'), count=el('span','',`0/${CAL_SAMPLES}`), meter=el('div','meter'), fill=el('span');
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
    idle:['Chưa kết nối','Kết nối thiết bị để bắt đầu.','neutral'],
    connecting:['Connecting','Checking the inference backend and preparing device acquisition.','neutral'],
    acquiring:['Checking devices','Waiting for the first acquisition cycle.','neutral'],
    normal:['Đang theo dõi','Định vị từ các tín hiệu UWB hợp lệ.','good'],
    degraded:['Đang theo dõi · Giảm tín hiệu',`${s.links?.length||0}/6 liên kết hợp lệ.`,'warn'],
    calibrating:['Đang hiệu chuẩn',referenceMode==='occupied'?'Experimental occupied-room reference. Keep occupants still during capture; they may become part of the background.':`Keep the room empty. Collecting ${CAL_SAMPLES} valid CIR samples per link.`,'warn'],
    uncalibrated:['Radio link validation','Chờ CIR thật từ ít nhất 3 link, rồi bấm Hiệu chuẩn phòng trống. Nếu tín hiệu yếu hãy chọn Quick.','neutral'],
    weights:['Model unavailable','Upload valid trained JavaScript weights to enable inference.','warn'],
    insufficient:['Chưa đủ tín hiệu','Kiểm tra kết nối và hiệu chuẩn.','warn'],
    stale:['Waiting for a fresh estimate','The previous estimate has expired; no current position is shown.','warn'],
    error:['Connection / inference error',s.runtime_error||'Acquisition or inference failed. Retrying while connected.','bad']
  };return names[s.status]||names.insufficient;
}
function renderModel(){
  const m=modelInfo, ready=Boolean(m?.ready), synthetic=ready&&m.provenance==='synthetic';
  const banner=$('model-ready');banner.dataset.tone=ready?(synthetic?'warn':'good'):m?'bad':'neutral';
  put('model-ready',ready?(synthetic?'Synthetic diagnostic weights — not measured validation':'Trained weights loaded'):m?'CNN chưa sẵn sàng · có dự phòng':'Checking model…');
  put('model',ready?m.method||'U-FusePF':'—');put('provenance',ready?m.provenance||'Unspecified':'—');
  const message=m?.error||'';put('error',message);$('error').hidden=!message;
}
function render(s) {
  state=s;const linkBox=$('link-status-normal');if(linkBox){linkBox.replaceChildren(...linkIds.map((id,i)=>{const r=s.radio?.[i],x=document.createElement("span"),fresh=r?.lastAt&&Date.now()-r.lastAt<=15000;x.className="link-chip";x.dataset.linkState=fresh?"ok":r?.attempts?"weak":"idle";x.textContent=id+" · "+(fresh?"Có CIR":r?.attempts?"Chờ / lỗi":"Chưa đo");return x;}));}if($('radio-readiness')){const recent=(s.radio||[]).filter(r=>r.recent>0).length;put('radio-readiness',`${recent}/6 link có CIR gần đây · ${s.calibrated_links??0}/6 đã hiệu chuẩn`);if($('radio-next'))put('radio-next',recent<3?'Chưa đủ link thật. Dừng tracking và mở Kiểm tra radio; không kéo dài hiệu chuẩn.':(s.calibrated_links??0)<3?'Có tín hiệu. Hiệu chuẩn phòng trống khi đã xác nhận hình học.':'Chờ phép đo mới phù hợp thuật toán đã chọn. Residual với pacing chậm chỉ phù hợp người đứng yên / di chuyển chậm.');}const online=s.online||[],reachable=config?.health?config.health.filter(h=>h&&['ready','wrong mode','wrong ID'].includes(h.status)).length:online.length,links=s.links||[],hasPosition=validPoint(s.position);
  let [title,detail,tone]=statusDescription(s);if(hasPosition&&['fallback','hybrid'].includes(s.estimator)){title=s.estimator==='hybrid'?'Đang theo dõi · Kết hợp':'Đang theo dõi · Dự phòng';detail=s.execution==='browser'?'Định vị dự phòng trên trình duyệt.':'Định vị kết hợp các phép đo hợp lệ.';tone='warn';}put('status',title);put('status-detail',detail+(referenceMode==='occupied'&&!cal?' Experimental occupied-room reference: stationary people may be suppressed; accuracy unverified.':''));$('status-banner').dataset.tone=referenceMode==='occupied'&&tone==='good'?'warn':tone;
  put('position',hasPosition?s.position.map(fmt).join(', '):'—');put('position-note',hasPosition?'x, y · current estimate':'No current estimate');
  if(hasPosition&&$('passive-estimator').value==='classical'){put('status','Đang theo dõi · Phương sai CIR + PF');put('status-detail','Không CNN · chạy trên trình duyệt.');}if(hasPosition&&['robust-grid','residual-experimental','residual-grid-experimental'].includes(s.estimator)){put('status',s.estimator==='robust-grid'?'Đang theo dõi · Robust grid':'Đang theo dõi · Residual thử nghiệm');put('status-detail','Không CNN · ước lượng từ CIR thật; chưa xác nhận độ chính xác.'+(s.observation_max_age_ms>2500?' Cửa sổ chậm '+(s.observation_max_age_ms/1000)+' s; độ lệch thời gian '+((s.observation_span_ms||0)/1000).toFixed(1)+' s. Chỉ thử nghiệm đi chậm.':''));}put('unc',hasPosition?fmt(s.uncertainty_m):'—');put('links',(s.checked?links.length:'—')+' / 6');put('online',(s.checked?reachable:'—')+' / 4');
  width('link-meter',links.length/6*100);width('node-meter',reachable/4*100);
  put('node-note',s.checked?(config?.health?`${config.health.filter(h=>h?.status==='ready').length}/4 đúng Passive · ${config.health.filter(h=>h?.status==='wrong mode').length} sai chế độ`:(online.length===4?'All nodes reachable':`${4-online.length} unreachable`)):'Awaiting connection');
  put('last',validPoint(s.last_known)?`Last known: (${s.last_known.map(fmt).join(', ')}) m${lastAt!==null?' · '+new Date(lastAt).toLocaleTimeString():''}`:'No previous estimate');
  put('updated',s.updatedAt?'Acquired '+new Date(s.updatedAt).toLocaleTimeString():'No acquisition yet');
  if(s.bounds){put('room-size',`${fmt(s.bounds[0][1]-s.bounds[0][0])} × ${fmt(s.bounds[1][1]-s.bounds[1][0])} m · configured bounds`);}else put('room-size','Waiting for room geometry');
  $('map-empty').hidden=hasPosition||validPoint(s.last_known);$('map').setAttribute('aria-label',hasPosition?`Room map. Estimated position ${s.position.map(fmt).join(', ')} metres.`:validPoint(s.last_known)?'Room map. Last known position and historical trail; no current estimate.':'Room map. No current estimate.');
  if(!hasPosition&&validPoint(s.last_known))put('position-note','Last known position is on map');
  pill($('device-summary'),s.checked?`${reachable}/4 HTTP reachable`:'Not checked',s.checked?(online.length===4?'good':'warn'):'');
  ids.forEach((id,i)=>{const r=deviceRows[i],on=online.includes(id);r.address.textContent=config?config.ips[i].replace('http://',''):'Not configured';const h=config?.health?.[i];pill(r.badge,h?h.status+(h.mode?' · '+h.mode:''):s.checked?(on?'Reachable':'Unreachable'):'Not checked',h?h.status==='ready'?'good':h.status==='disconnected'?'bad':'warn':s.checked?(on?'good':'bad'):'');});
  linkIds.forEach((id,i)=>{
    const l=links.find(v=>v.id===id),row=observationRows[i],r=s.radio?.[i];
    row.tof.textContent=l?fmt(l.tof_ns):'—';row.scale.textContent=l?fmt(l.scale_ns):'—';
    const label=l?(l.source==='classical'?'Classical fallback':'CNN estimate'):r?.paused?'Đã hiệu chuẩn':r?.recent?`CIR gần đây: ${r.recent}/3 · ${Math.round((Date.now()-r.lastAt)/1000)}s trước${r.error?' · gián đoạn':''}`:r?.error?r.error:r?.lastAt?'CIR cũ':s.checked?'Đang chờ CIR':'Chưa kiểm tra';
    pill(row.badge,label,l||r?.paused||(!r?.error&&r?.recent>=LINK_TEST_SAMPLES)?'good':r?.error?'bad':r?.recent?'warn':'');
    if(r&&r.attempts&&!l&&!r.paused)row.badge.textContent+=` · ${r.successes}/${r.attempts} OK`;
    row.badge.title=r?`${r.successes}/${r.attempts} successful captures; ${r.error||'no latest error'}`:'';
  });
  const validated=(s.radio||[]).filter(r=>r.recent>=LINK_TEST_SAMPLES).length;const available=(s.radio||[]).filter(r=>r.recent>=1).length;
  const seen=(s.radio||[]).filter(r=>r.successes>0).length;
  if(config?.scheduler){put('acquisition-mode',config.direct?'Thu CIR trực tiếp · '+config.directReason+(config.pacer?' · '+config.pacer.name+' · nghỉ '+config.pacer.lastRest+' ms':''):'Quét tự động Node 0');put('node-radio-summary',(config.radioHealth||[]).map(x=>`Node ${x.id}: TX done ${x.tx_done}, TX timeout ${x.tx_timeout}, RX frames ${x.rx_frames}, CIR failures ${x.cir_fail}`).join('\n')+'\n'+Object.entries(config.batchErrors||{}).map(([id,e])=>`Node ${id}: ${e}`).join('\n'));put('directed-summary',(config.direct?(config.plan?Array.from({length:6},(_,k)=>{const p=config.plan.find(p=>p.k===k);return [p.tx,p.rx];}):directed.slice(0,6)):directed).map(([tx,rx],i)=>{const r=directedStats[i];return `${tx} → ${rx}: ${r.successes}/${r.attempts} · ${r.at&&Date.now()-r.at<=3000?'fresh':'waiting/stale'}`;}).join('\n'));}
  put('radio-summary',`Có CIR gần đây: ${available}/6 · Ổn định (3 mẫu/45 giây): ${validated}/6 · Đã từng nhận: ${seen}/6. Hiệu chuẩn cần 3 link có CIR gần đây; CNN/phương sai cần 8 mẫu mới/link, residual cần 1 CIR mới + nền.`);
  if(cal)globalThis.uwbSession?.update(calPausedAt||calRadioPausedAt?'paused':Date.now()-calStartedAt<STATIONARY_MS?'countdown':'collecting',calStartedAt+STATIONARY_MS);
  put('cal-notice',calPausedAt&&cal?'Tạm dừng hiệu chuẩn: đang khôi phục kết nối.':calRadioPausedAt&&cal?'Tạm dừng bộ đếm: đang tìm lại CIR thật.':cal?`Giữ môi trường đứng yên: tối thiểu ${Math.max(0,Math.ceil((calStartedAt+STATIONARY_MS-Date.now())/1000))} s còn lại; hạn thu ${Math.max(0,Math.ceil((calUntil-Date.now())/1000))} s. Failed attempts do not erase accepted samples.`:calNotice||'');
  const counts=linkIds.map((id,i)=>bg[i]?CAL_SAMPLES:Math.min(CAL_SAMPLES,s.calibration_progress?.[id]||0));
  const complete=counts.filter(v=>v===CAL_SAMPLES).length,total=counts.reduce((a,b)=>a+b,0),pct=Math.round(total/(pairs.length*CAL_SAMPLES)*100);
  put('progress',`${complete} / 6 links calibrated`);put('cal-count',`${pct}%`);width('cal-meter',pct);
  calibrationRows.forEach((r,i)=>{r.count.textContent=`${counts[i]}/${CAL_SAMPLES}`;r.fill.style.width=`${counts[i]/CAL_SAMPLES*100}%`;});
  pill($('cal-state'),cal?'In progress':complete===6?(referenceMode==='occupied'?'Experimental reference':'Calibrated'):complete?'Partial':'Not calibrated',cal||referenceMode==='occupied'||complete&&complete<6?'warn':complete===6?'good':'');
  put('reference-mode',referenceMode==='occupied'?'Experimental occupied-room reference: people present during capture may be treated as background. Not equivalent to empty-room calibration.':referenceMode==='empty'?`Empty-room reference (${CAL_SAMPLES} samples per link).`:'No reference selected.');
  $('cal').disabled=!config||Boolean(cal)||!readyRadio(config);put('cal',cal?'Đang hiệu chuẩn…':complete===6?'Hiệu chuẩn lại':'Hiệu chuẩn phòng trống');
  $('cal-occupied').disabled=!config||Boolean(cal)||!readyRadio(config);
  $('finish-cal').hidden=!cal;$('finish-cal').disabled=(cal&&Date.now()-calStartedAt<STATIONARY_MS)||!cal||complete<3;
  $('download').disabled=!s.updatedAt&&!s.history?.length;$('clear-history').disabled=!s.history?.length;
  renderModel();draw(s);
}

function controls(){
  const active=Boolean(config);ids.forEach(id=>$('ip'+id).disabled=active||connecting);
  $('passive-estimator').disabled=active||connecting;$('tracking-profile').disabled=active||connecting;$('acquisition').disabled=active||connecting;$('radio-pacing').disabled=active||connecting;$('room-geometry').disabled=active||connecting;$('geometry-confirm').disabled=connecting||Boolean(cal);$('connect-button').disabled=active||connecting;$('disconnect').disabled=!active&&!connecting;$('refresh-model').disabled=active||connecting;
  put('connect-button',connecting?'Đang kết nối…':active?'Đã kết nối':'Kết nối');put('session-label',connecting?'Connecting':active?'Session active':'Disconnected');
  $('session-dot').className='dot'+(connecting?' pending':active?' active':'');pill($('connect-state'),connecting?'Connecting':active?'Active':'Idle',active?'good':connecting?'warn':'');
}
function ip(value) {
  const parts=value.trim().split('.');if(parts.length!==4||parts.some(p=>!/^\d{1,3}$/.test(p)))throw Error('Enter four valid private IPv4 addresses.');
  const a=parts.map(Number);if(a.some(n=>n>255)||!(a[0]===10||a[0]===192&&a[1]===168||a[0]===172&&a[1]>=16&&a[1]<=31))throw Error('Enter private IPv4 addresses only.');return 'http://'+a.join('.');
}
async function node(c,i,path,method='GET',timeout=path==='/health'&&!c.checked?15000:1000){
  const r=await fetch(c.ips[i]+path,{method,headers:method==='POST'?{'X-UWB-Request':'1'}:{},cache:'no-store',credentials:'omit',redirect:'error',signal:AbortSignal.any([c.controller.signal,AbortSignal.timeout(Math.max(1,Math.ceil(timeout)))])});
  if(!r.ok){const e=Error('Node '+ids[i]+' HTTP '+r.status);e.httpStatus=r.status;throw e;}return r.json();
}
function errorLabel(stage,e){return `${stage}: ${e.httpStatus?'HTTP '+e.httpStatus:e.name==='TimeoutError'?'timeout':e.message||String(e)}`;}
async function acquire(c,k,current,deadline=Infinity,direction=null){
  const [i,j]=direction?[ids.indexOf(direction.tx),ids.indexOf(direction.rx)]:pairs[k];seq=(seq+1)>>>0;const requested=seq;
  const remaining=()=>Math.min(1500,deadline-Date.now());
  if(!current()||remaining()<=0)return {error:'Acquisition cancelled'};
  try{const ack=await node(c,i,'/pulse?cmd='+encodeURIComponent(requested+','+ids[j]),'POST',remaining());if(ack.ok!==true)throw Error('invalid acknowledgement');}
  catch(e){return {error:errorLabel('Pulse',e)};}
  // Keep transmissions serialized. Retry only the matching CIR read, never retransmit
  // the same sequence. The ESP32 retains the latest matching sample for 1500 ms.
  const pollUntil=Math.min(deadline,Date.now()+CIR_POLL_MS);
  let misses=0;
  for(const wait of (c.pacing?.reads??[40,80,120,160,200,220,220])){
    if(!current())return {error:'Acquisition cancelled'};
    if(Date.now()+wait>=pollUntil)break;
    await sleep(wait);if(!current())return {error:'Acquisition cancelled'};
    if(Date.now()>=pollUntil)break;
    try{const r=await node(c,j,`/cir?seq=${requested}&tx=${ids[i]}`,'GET',Math.min(remaining(),pollUntil-Date.now()));
      return validSamples(r.samples)?{samples:r.samples}:{error:'CIR: invalid samples'};
    }catch(e){if(e.httpStatus!==404){if(!c.scheduler)return {error:errorLabel('CIR',e)};break;}misses++;}
  }
  if(current()&&remaining()>0&&c.scheduler){try{const b=await node(c,j,'/batch','GET',Math.min(700,remaining()));const r=b.id===ids[j]&&b.reports?.find(r=>r.tx===ids[i]&&r.seq===requested&&Number.isFinite(r.age_ms)&&r.age_ms>=0&&r.age_ms<=OBS_MAX_MS&&validSamples(r.samples));if(r)return {samples:r.samples,age_ms:r.age_ms};}catch{}}
  return {error:misses?'CIR: no matching frame (404)':'CIR: polling deadline expired'};
}
function acceptFrame(k,samples,at){
    const rr=radio[k];rr.successes++;rr.lastAt=at;rr.error='';rr.hits=rr.hits.filter(t=>Date.now()-t<=LINK_FRESH_MS).slice(-LINK_TEST_SAMPLES+1);rr.hits.push(at);
    if(cal){if(at>=(calStartedAt||calUntil-CAL_WINDOW_MS)){cal[k].push(samples);if(cal[k].length>256)cal[k].shift();if(cal[k].length>=CAL_SAMPLES)bg[k]=backgroundStats(cal[k]);}return;}
    trimRing(k,at);rings[k].push(samples);ringTimes[k].push(at);if(rings[k].length>RING_SAMPLES){rings[k].shift();ringTimes[k].shift();}pendingFrames[k]={samples:samples,at};
    if(localCapture&&bg[k]&&rings[k].length===RING_SAMPLES&&ringTimes[k][0]>=localCapture.started)capturePending[k]={at,profiles:[samples,bg[k][0],stats(rings[k])[1],bg[k][1]]};
}
async function enableDirect(c,current,reason){
  if(!current())return;
  if(!c.online.includes(0))throw Error('Coordinator not verified; direct acquisition blocked');
  // Never mix manual pulses with an active autonomous scan.
  if(c.online.includes(0)){try{const ack=await node(c,0,'/scan?run=0','POST',2000);if(!ack.ok)throw Error('stop rejected');}catch(e){if(e.httpStatus!==404)throw e;}}
  else if(c.leaseAt){await sleep(Math.max(0,5500-(Date.now()-c.leaseAt)));}
  await sleep(5500);if(!current())return;const stopped=await node(c,0,'/batch','GET',2000);if(!current())return;if(stopped.scanning!==false)throw Error('Scheduler chưa dừng; không phát pulse trực tiếp');
  c.direct=true;c.directReason=reason;c.plan=(["auto","cnn"].includes($("passive-estimator")?.value)?null:c.pacerModule?.storedDirections(c.ips))??pairs.map(([i,j],k)=>({k,tx:ids[i],rx:ids[j]}));c.phaseTx=null;c.directCounter={0:stopped};c.directIndex=0;c.directCooldown={};c.directFailures={};c.directSince=Date.now();c.directSuccess=0;bg={};clearLive();resetBatch();resetRadio();
  if(cal){cal=pairs.map(()=>[]);calStartedAt=Date.now();calRadioPausedAt=0;calUntil=Date.now()+CAL_WINDOW_MS;}else referenceMode='none';
  calNotice='Chuyển sang thu CIR trực tiếp: '+reason+'. Không sử dụng dữ liệu giả.';
}
async function directCycle(c,current){
  // One forward link per cycle; never repeat a stale sample as a new measurement.
  const slot=c.directIndex%6,dir=c.plan?.[slot],k=dir?.k??slot,[i,j]=dir?[ids.indexOf(dir.tx),ids.indexOf(dir.rx)]:pairs[k],r=radio[k];
  // Advance only after the guard; never alternate while a pulse is outstanding.
  if(c.phaseTx!==null&&c.phaseTx!==undefined&&c.phaseTx!==ids[i]){c.phaseTx=ids[i];await sleep(700);if(!current())return;}else c.phaseTx=ids[i];
  c.directIndex++;
  if(!c.online.includes(ids[i])||!c.online.includes(ids[j])){r.error='Endpoint offline';return;}
  if(cal&&bg[k]&&Date.now()-calStartedAt>=STATIONARY_MS)return;
  if((c.directCooldown?.[k]??0)>Date.now()){r.error='Tạm nghỉ link lỗi; sẽ tự thử lại';return;}
  if(c.pacer&&!c.pacerModule.permitted(c.pacer,ids[i],ids[j],Date.now())){r.error="Radio đang nghỉ";return;}
  r.attempts++;const d=directedStats[k];d.attempts++;
  const at=Date.now();const result=await acquire(c,k,current,cal&&!calRadioPausedAt?calUntil:Infinity,dir);if(!current())return;
  d.recent.push({seq,ok:Boolean(result.samples)});if(d.recent.length>20)d.recent.shift();
  if(result.samples){c.directFailures[k]=0;c.directSuccess=(c.directSuccess||0)+1;d.successes++;d.at=Math.min(at,Date.now()-(result.age_ms??0));acceptFrame(k,result.samples,d.at);}else{r.error=result.error;c.directFailures[k]=(c.directFailures[k]||0)+1;if(c.directFailures[k]>=3){c.directCooldown[k]=Date.now()+5000;c.directFailures[k]=0;
    if(current()&&!c.pacer){try{const b=await node(c,i,'/batch','GET',700);if(b.id===ids[i]){c.radioHealth=(c.radioHealth||[]).filter(x=>x.id!==b.id);c.radioHealth.push(b);}}catch{}}}}
  // Avoid rapid manual retransmissions on a struggling radio; no concurrent scheduler.
  if(c.pacer){let txFailed=false,rxMiss=false;
    if(!result.samples&&current()){try{const b=await node(c,i,'/batch','GET',700);if(b.id===ids[i]){c.directCounter??={};const prev=c.directCounter[b.id];txFailed=!!prev&&prev.boot===b.boot&&Number.isFinite(prev.tx_timeout)&&b.tx_timeout>prev.tx_timeout&&b.tx_done===prev.tx_done;rxMiss=!!prev&&prev.boot===b.boot&&b.tx_done>prev.tx_done&&b.tx_timeout===prev.tx_timeout;c.directCounter[b.id]=b;c.radioHealth=(c.radioHealth||[]).filter(x=>x.id!==b.id);c.radioHealth.push(b);}}catch{}}
    if(!current())return;c.pacerModule.paceResult(c.pacer,ids[i],ids[j],{ok:!!result.samples,txFailed,rxMiss,round:slot===5},Date.now());}
  else {if(!result.samples)await sleep(250);await sleep(45);}
  const maxAge=observationAge(c,$('passive-estimator').value);
  for(let j=0;j<6;j++){trimRing(j,Date.now());if(pendingFrames[j]&&Date.now()-pendingFrames[j].at>maxAge)delete pendingFrames[j];}
}
async function acquireBatch(c,current){
  if(!c.online.includes(0))throw Error('Node 0 coordinator offline');
  if(!c.leaseAt||Date.now()-c.leaseAt>=1600){const a=await node(c,0,'/scan?run=1','POST',1800);if(!a.ok)throw Error('Scan lease rejected');c.leaseAt=Date.now();}
  const results=await Promise.all(ids.map(async(id,i)=>{if(!c.online.includes(id))return null;try{const started=Date.now();const b=await node(c,i,'/batch','GET',1400);b.requestStarted=started;delete c.batchErrors?.[id];return b;}catch(e){c.batchErrors??={};c.batchErrors[id]=errorLabel('Batch',e);return null;}}));
  if(!current())return;
  c.radioHealth=results.filter(Boolean);
  const coordinator=results[0];if(!coordinator||!Number.isInteger(coordinator.scan_seq)||!coordinator.scanning)throw Error('Coordinator scan unavailable; checking direct radio acquisition');
  for(let i=0;i<4;i++){let b=results[i];if(!b)continue;if(b.id!==ids[i]||!Number.isInteger(b.boot)||!Array.isArray(b.reports))throw Error('Invalid batch / outdated firmware');if(batchBoot[i]!==undefined&&batchBoot[i]!==b.boot){bg={};finishCalibration('ESP32 restarted. Recalibrate.');referenceMode='none';clearLive();resetBatch();resetRadio();throw Error('ESP32 restarted. Start a new background calibration.');}batchBoot[i]=b.boot;}
  const prev=c.scanCounter;
  c.scanCounter={boot:coordinator.boot,done:coordinator.tx_done,timeout:coordinator.tx_timeout};
  if(!prev||prev.boot!==coordinator.boot||!Number.isFinite(prev.done)||!Number.isFinite(prev.timeout)||!Number.isFinite(coordinator.tx_done)||!Number.isFinite(coordinator.tx_timeout)||coordinator.tx_done<prev.done||coordinator.tx_timeout<prev.timeout||coordinator.tx_done>prev.done)c.scanTimeoutStreak=0;
  else c.scanTimeoutStreak=(c.scanTimeoutStreak||0)+coordinator.tx_timeout-prev.timeout;
  if(c.scanTimeoutStreak>=10){
    c.radioBlocked=true;c.leaseAt=0;clearLive();calNotice='Node 0: ít nhất 10 TX timeout liên tiếp theo bộ đếm, không có TX done. Dừng scheduler, mở Kiểm tra radio.';
    try{const ack=await node(c,0,'/scan?run=0','POST',2000);if(!ack.ok)throw Error('stop not acknowledged');}catch{calNotice+=' Không xác nhận lệnh dừng; không gia hạn lease, chờ lease hết hạn.';}if(!current())return;
    throw Error(calNotice);
  }
  const n=coordinator.scan_seq;
  if(scanNext!==null&&n<scanNext){bg={};finishCalibration('Radio schedule restarted. Recalibrate.');referenceMode='none';clearLive();resetBatch();resetRadio();throw Error('Radio schedule restarted. Recalibrate.');}
  if(scanStart===null){scanStart=n;scanNext=n;return;}
  // Count scheduled slots, not HTTP polls. Limit recovery after long browser stalls.
  for(let q=Math.max(scanNext,n-1200);q<n;q++){const r=directedStats[q%12];r.attempts++;r.recent.push({seq:q,ok:false});if(r.recent.length>20)r.recent.shift();}
  scanNext=n;
  for(let i=0;i<4;i++){const b=results[i];if(!b)continue;for(const r of b.reports){
    const k=directed.findIndex(([tx,rx])=>tx===r.tx&&rx===ids[i]);
    if(k<0||!Number.isInteger(r.seq)||r.seq<scanStart||r.seq%12!==k||r.seq>=n+12||!Number.isFinite(r.age_ms)||r.age_ms<0||r.age_ms>OBS_MAX_MS||!validSamples(r.samples)||batchSeen[k]===r.seq)continue;
    if(batchSeen[k]!==undefined&&r.seq<batchSeen[k])continue;
    const at=(b.requestStarted??Date.now())-r.age_ms; if(Date.now()-at>OBS_MAX_MS)continue;batchSeen[k]=r.seq;directedStats[k].successes++;directedStats[k].at=at;const attempt=directedStats[k].recent.find(x=>x.seq===r.seq);if(attempt)attempt.ok=true;
    if(k>=6)continue; // no mixing of forward and reverse domains
    acceptFrame(k,r.samples,at);
  }}
  if(localCapture&&Object.keys(capturePending).length===6){const fs=Object.values(capturePending),times=fs.map(f=>f.at);if(Math.max(...times)-Math.min(...times)<=OBS_MAX_MS&&Date.now()-Math.min(...times)<=OBS_MAX_MS){captureFrames.push({time_s:Date.now()/1000,truth:localCapture.truth,session:localCapture.session,split:localCapture.split,links:Array.from({length:6},(_,pair)=>({pair,profiles:capturePending[pair].profiles}))});capturePending={};put('capture-status',`${captureFrames.length} complete labelled observations`);}else for(const k of Object.keys(capturePending))if(Date.now()-capturePending[k].at>OBS_MAX_MS)delete capturePending[k];}
  for(let k=0;k<6;k++){radio[k].attempts=directedStats[k].attempts;radio[k].successes=directedStats[k].successes;trimRing(k,Date.now());if(!radio[k].lastAt||Date.now()-radio[k].lastAt>3000)radio[k].error='No recent scheduled CIR';if(pendingFrames[k]&&Date.now()-pendingFrames[k].at>OBS_MAX_MS)delete pendingFrames[k];}
}
async function api(body,signal,budget=1800){
  const opts=body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)};
  opts.signal=signal?AbortSignal.any([signal,AbortSignal.timeout(Math.max(1,Math.floor(budget)))]):AbortSignal.timeout(Math.max(1,Math.floor(budget)));
  const r=await fetch('/api/track',opts);let data;try{data=await r.json();}catch{throw Error(`Inference API returned an invalid response (HTTP ${r.status}).`);}
  if(!r.ok)throw Error(data.error||`Inference API unavailable (HTTP ${r.status}).`);return data;
}
function base(online=[],checked=false){
  return {online,checked,anchors:geometry?.anchors,bounds:geometry?.bounds_xy,history:history.slice(),links:[],position:null,last_known:last,last_age_s:lastAt===null?null:(Date.now()-lastAt)/1000,model:modelInfo?.ready?modelInfo:null,weight_error:modelInfo?.error,calibrated_links:Object.keys(bg).length,reference_mode:referenceMode,background_samples_per_link:CAL_SAMPLES,radio:radioSnapshot(),calibration_progress:cal?Object.fromEntries(linkIds.map((id,k)=>[id,bg[k]?CAL_SAMPLES:cal[k].length])):null,updatedAt:null};
}
function markGap(){if(history.length&&history.at(-1)!==null){history.push(null);if(history.length>1000)history.shift();}}
async function refreshModel(){
  const request=++modelRequest;$('refresh-model').disabled=true;modelInfo=null;renderModel();
  try{const m=await api();if(request!==modelRequest)return;modelInfo=m;geometry=m.geometry;}
  catch(e){if(request!==modelRequest)return;modelInfo={ready:false,error:e.message};}
  finally{if(request===modelRequest){controls();render({...base(),status:'idle'});}}
}
async function cycle(c){
  const generation=epoch;const current=()=>config===c&&generation===epoch;
  expireCalibration();
  if(!c.checked||Date.now()-(c.healthAt||0)>=(c.direct?c.pacing?.health??HEALTH_INTERVAL_MS:HEALTH_INTERVAL_MS)){
    const previous=c.health||[];const health=await Promise.all(ids.map(async(id,i)=>{try{const h=await node(c,i,'/health','GET',c.checked?3000:15000);const status=h.id!==id?'wrong ID':h.mode!=='passive'||(c.scheduler&&(h.role!=='fixed'||h.tag_id!==c.tag))?'wrong mode':'ready';return {...h,status,failures:0};}catch(e){const old=previous[i],failures=(old?.failures||0)+1;return {...old,status:failures>=3||!old?'disconnected':'retrying',failures,error:e.message};}}));
    if(!current())return;c.health=health;c.online=ids.filter((id,i)=>health[i].status==='ready');c.checked=true;c.healthAt=Date.now();
  }
  const online=c.online,frames={};
  if(c.scheduler&&c.health&&(c.health.some(h=>h.status==='wrong mode'||h.status==='wrong ID')||(!c.direct&&online.length!==4))){
    if(cal&&!calPausedAt){calPausedAt=Date.now();if(calRadioPausedAt){calUntil+=Date.now()-calRadioPausedAt;calRadioPausedAt=0;}}
    if(cal&&Date.now()-calPausedAt>30000){finishCalibration('Calibration aborted: devices not verified. Reconnect and retry.');bg={};referenceMode='none';}
    if(c.health.some(h=>h.status==='wrong mode'||h.status==='wrong ID')){bg={};if(cal)finishCalibration('Mode or ID changed. Reconnect and recalibrate.');referenceMode='none';}
    clearLive();resetRadio();c.leaseAt=0;c.scanTrialAt=null;c.scanErrors=0;const oldBoot=batchBoot;const wasDirect=c.direct;c.direct=false;resetBatch();batchBoot=oldBoot;if(wasDirect){bg={};if(cal)finishCalibration('Direct acquisition interrupted. Recalibrate after reconnection.');referenceMode='none';}
    const msg=c.health.map((h,i)=>`Node ${ids[i]}: ${h.status}${h.mode?' ('+h.mode+')':''}${h.error?' · '+h.error:''}`).join(' | ');
    put('connection',msg+' · Kiểm tra Wi-Fi hoặc Cấu hình thiết bị.');render({...base(online,true),status:'error',runtime_error:msg,updatedAt:Date.now()});return;
  }
  if(calPausedAt){calUntil+=Date.now()-calPausedAt;calPausedAt=0;calStartedAt=Date.now();}

  if(c.scheduler&&!cal&&!Object.keys(bg).length&&!c.autoCalStarted&&readyRadio(c)&&$('geometry-confirm').checked){c.autoCalStarted=true;startCalibration('empty',true);return;}
  const publish=()=>{if(cal||!Object.keys(bg).length){const s=base(online,true);render({...s,status:cal?'calibrating':'uncalibrated',updatedAt:Date.now()});}};
  put('connection',online.length?`${online.length}/4 đúng Passive · ${c.direct?'Thu CIR trực tiếp':'Quét CIR tự động'}`:'No nodes reachable. Check IPs, Wi-Fi P412, browser local-network permission, and firmware origin. Retrying…');
  if(expireCalibration()){render({...base(online,true),status:'insufficient',updatedAt:Date.now()});return;}
  if(c.scheduler){
    if(c.radioBlocked){if(cal)finishCalibration(calNotice);render({...base(online,true),status:'error',runtime_error:calNotice,updatedAt:Date.now()});return;}
    if(c.acquisition==='direct'&&!c.direct)await enableDirect(c,current,'Người dùng chọn thu tuần tự');
    if(!c.direct){
      c.scanTrialAt??=Date.now();
      try{await acquireBatch(c,current);c.scanErrors=0;}catch(e){if(!current())return;c.scanErrors=(c.scanErrors||0)+1;c.scanError=e.message;}
      if(!current())return;
      if(c.radioBlocked){if(cal)finishCalibration(calNotice);render({...base(online,true),status:'error',runtime_error:calNotice,updatedAt:Date.now()});return;}
      const lastGood=Math.max(c.scanTrialAt,...radio.map(r=>r.lastAt||0));
      if((c.acquisition??'auto')==='auto'&&!cal&&!Object.keys(bg).length&&online.includes(0)&&Date.now()-lastGood>=SCAN_TRIAL_MS&&!c.directTried){c.directTried=true;await enableDirect(c,current,'Không nhận CIR trong 20 giây; thử thu trực tiếp');}
      if(!c.direct&&c.scanErrors>=2){c.leaseAt=0;calNotice='Đang khôi phục scheduler: '+c.scanError;}
    }
    if(c.direct){await directCycle(c,current);if(!current())return;
      if((c.acquisition??'auto')==='auto'&&!cal&&!Object.keys(bg).length&&!c.pacer&&c.directIndex>=6&&Date.now()-c.directSince>=DIRECT_TRIAL_MS&&(c.directSuccess===0||Date.now()-Math.max(c.directSince,...radio.map(r=>r.lastAt||0))>=30000)){
        c.direct=false;c.leaseAt=0;c.scanTrialAt=Date.now();c.scanErrors=0;resetBatch();resetRadio();calNotice='Thu trực tiếp không có CIR mới; quay lại scheduler. Kiểm tra DW1000 nếu vẫn không có mẫu.';
      }
    }
    if(!current())return;
    if(cal&&c.health){const now=Date.now(),lastGood=Math.max(calStartedAt,...radio.map(r=>r.lastAt||0));if(now-lastGood>20000&&!calRadioPausedAt)calRadioPausedAt=now;if(calRadioPausedAt&&now-lastGood<=20000){calUntil+=now-calRadioPausedAt;calRadioPausedAt=0;}if(calRadioPausedAt&&now-calRadioPausedAt>=45000){finishCalibration('No genuine CIR received for 45 s after pause. Check UWB radio and retry.');}}
    publish();
  }
  else for(let k=0;k<pairs.length;k++){
    if(!current())return;
    if(expireCalibration()){render({...base(online,true),status:'insufficient',updatedAt:Date.now()});return;}
    if(cal&&bg[k]&&Date.now()-calStartedAt>=STATIONARY_MS)continue;
    const [i,j]=pairs[k],r=radio[k];
    if(!online.includes(ids[i])||!online.includes(ids[j])){r.error='Endpoint offline';rings[k]=[];publish();continue;}
    const deadline=cal?calUntil:Infinity;
    r.attempts++;
    const result=await acquire(c,k,current,deadline);
    if(!current())return;
    if(expireCalibration()){render({...base(online,true),status:'insufficient',updatedAt:Date.now()});return;}
    const a=result.samples;
    if(a){
      const now=Date.now();r.successes++;r.lastAt=now;r.error='';r.hits=r.hits.filter(t=>now-t<=LINK_FRESH_MS).slice(-LINK_TEST_SAMPLES+1);r.hits.push(now);
      frames[k]=a;rings[k].push(a);if(rings[k].length>RING_SAMPLES)rings[k].shift();
      if(cal){cal[k].push(a);if(cal[k].length>256)cal[k].shift();if(cal[k].length>=CAL_SAMPLES)bg[k]=backgroundStats(cal[k]);}
    }else{
      r.error=result.error;rings[k]=[]; // Keep calibration samples, not the live consecutive ring.
      if(r.attempts===1||r.attempts%10===0)console.warn(`[UWB] ${linkIds[k]}: ${r.error}`);
    }
    publish();
    // Allow the transmitting node to return to RX before the next pair.
    await sleep(a?45:65);
  }
  if(!current())return;
  if(cal&&Object.keys(bg).length===6&&Date.now()-calStartedAt>=STATIONARY_MS){finishCalibration('All six links calibrated. Collecting eight fresh samples per link for tracking.');render({...base(online,true),status:'insufficient',updatedAt:Date.now()});return;}
  if(expireCalibration()){render({...base(online,true),status:'insufficient',updatedAt:Date.now()});return;}
  let s=base(online,true);s.updatedAt=Date.now();
  if(cal)s.status='calibrating';
  else if(!Object.keys(bg).length)s.status='uncalibrated';
  else{
    const links=[],estimator=$('passive-estimator').value||'auto',maxAge=observationAge(c,estimator);
    for(let k=0;k<6;k++){
      if(c.scheduler)trimRing(k,Date.now());
      const f=c.scheduler?pendingFrames[k]:frames[k]?{samples:frames[k],at:Date.now()}:null;
      if(f&&bg[k]&&(['residual','residual-grid'].includes(estimator)||rings[k].length===RING_SAMPLES)&&Date.now()-f.at<=maxAge)links.push({pair:k,profiles:[f.samples,bg[k][0],['residual','residual-grid'].includes(estimator)?null:stats(rings[k])[1],bg[k][1]],...(c.scheduler?{quality:quality(k,f.at,Date.now())}:{})});
    }
    if(links.length>=3&&new Set(links.flatMap(l=>pairs[l.pair])).size>=3){
      const payload={links,pf,estimator,tracking_profile:$('tracking-profile').value||'fast',...(c.scheduler?{method:$('pf-method').value,geometry}: {})};
      let result;try{if(['grid','residual','residual-grid'].includes(estimator)){const f=await import('/classical-position.mjs');result=f.passiveClassical({...payload,geometry},estimator);}else if(estimator==='classical'){const f=await import('/fallback.mjs');result=f.localPassive({...payload,geometry});}else result=await api(payload,c.controller.signal,c.scheduler?Math.min(1800,...links.map(l=>OBS_MAX_MS-(Date.now()-pendingFrames[l.pair].at)-100)):1800);}catch(e){if(!current())return;if(estimator!=='auto')throw e;const f=await import('/fallback.mjs');if(!current())return;result=f.localPassive({...payload,geometry});}if(!current())return;
      if(c.scheduler&&links.some(l=>!pendingFrames[l.pair]||Date.now()-pendingFrames[l.pair].at>maxAge)){for(const l of links)delete pendingFrames[l.pair];markGap();render({...base(online,true),status:'insufficient',updatedAt:Date.now()});return;}
      const span=c.scheduler?Math.max(...links.map(l=>pendingFrames[l.pair].at))-Math.min(...links.map(l=>pendingFrames[l.pair].at)):0;
      if(c.scheduler)for(const l of links)delete pendingFrames[l.pair];
      s={...s,...result,observation_max_age_ms:maxAge,observation_span_ms:span,status:['normal','degraded'].includes(result.status)?result.status:'insufficient'};
      if(validPoint(s.position)){pf=s.pf;s.raw_position=s.position;s.position=globalThis.uwbNoise?.smoothPoint(history.at(-1),s.position,globalThis.uwbNoise.level,lastAt===null?Infinity:Date.now()-lastAt,5000)??s.position;last=s.position;lastAt=Date.now();history.push(last);if(history.length>1000)history.shift();s.last_known=last;s.last_age_s=0;}else{s.position=null;s.uncertainty_m=null;}
      delete s.pf;
    }else s.status='insufficient';
  }
  if(!current())return;if(!validPoint(s.position))markGap();s.history=history.slice();render(s);
  put('connection',online.length?`${online.length}/4 đúng Passive · ${c.direct?'Thu CIR trực tiếp':'Quét CIR tự động'}`:'No nodes reachable. Check IPs, Wi-Fi P412, browser local-network permission, and firmware origin. Retrying…');
  if(c.scheduler&&(cal||!Object.keys(bg).length||!validPoint(s.position)||Date.now()-(c.feedbackAt||0)<(c.direct?10000:5000)))return;
  c.feedbackAt=Date.now();
  const pos=s.raw_position||s.position||[0,0],status=s.status==='normal'?1:s.status==='degraded'?2:cal?3:4;
  const msg=['S',1,session,++feedback,1,0,status,modelInfo?.provenance==='synthetic'?1:0,...pos.map(v=>v.toFixed(4)),-1,s.links.length,s.uncertainty_m??-1].join(',');
  if(c.direct)return; // no OLED HTTP during paced acquisition
  await Promise.all(ids.map((id,i)=>online.includes(id)&&current()?node(c,i,'/feedback?cmd='+encodeURIComponent(msg),'POST',c.direct?500:1000).catch(()=>{}):null));
}
async function run(c){
  while(config===c){
    const generation=epoch;
    try{await cycle(c);}catch(e){if(config!==c||generation!==epoch)continue;markGap();render({...base(c.online||[],Boolean(c.checked)),status:'error',runtime_error:e.message,updatedAt:Date.now()});put('connection',e.message);}
    await sleep(c.scheduler?(c.direct?(c.pacer?Math.max(200,c.pacer.until-Date.now()):35):100):cal?25:120);
  }
}
$('connect').addEventListener('submit',async e=>{
  e.preventDefault();if(config||connecting)return;
  let ips;
  try{ips=ids.map(id=>ip($('ip'+id).value));if(new Set(ips).size!==4)throw Error('Use four distinct node addresses.');}
  catch(e){put('connection',e.message);return;}
  connecting=true;const generation=++epoch;++modelRequest;controls();render({...base(),status:'connecting'});
  try{
    try{modelInfo=await api();}catch(e){modelInfo={ready:false,error:e.message};}if(generation!==epoch)return;
    try{localStorage.setItem('uwb-node-ips-v1',JSON.stringify(ips.map(v=>v.slice(7))));}catch{}
    const custom=JSON.parse($('room-geometry').value);if(!Array.isArray(custom.anchors)||custom.anchors.length!==4||!custom.anchors.every(validPoint)||!Array.isArray(custom.bounds_xy)||custom.bounds_xy.length!==2||!custom.bounds_xy.every(b=>validPoint(b)&&b[0]<b[1]))throw Error('Invalid room geometry');const fallback=await import('/fallback.mjs');if(generation!==epoch)return;fallback.geometryCheck(custom.anchors,custom.bounds_xy,4);geometry={...custom,node_ids:ids};
    const m=await import('/device-mode.mjs');if(generation!==epoch)return;m.stopOtherTabs();let boards=await m.identify(ips,{alive:()=>generation===epoch});if(generation!==epoch)return;const tag=Number(localStorage.getItem('uwb-active-tag-id')??4),target=m.IDS.includes(tag)?tag:4;const changed=!boards.every(b=>m.matches(b.h,b.h.id,'passive',target));if(changed){if(!confirm('Chuyển cả bốn ESP32 sang Passive? Các thiết bị sẽ tự khởi động lại.'))throw Error('Chưa chuyển Passive.');boards=await m.synchronize(boards,'passive',target,{alive:()=>generation===epoch,report:t=>put('connection',t)});}if(generation!==epoch)return;m.saveConfiguration(boards,target,changed);ips=boards.map(b=>b.ip);boards.forEach(b=>$('ip'+b.h.id).value=b.ip.replace(/^http:\/\//,''));
    const pm=await import('/radio-pacing.mjs');if(generation!==epoch)return;const pacingName=$('radio-pacing').value||'stable';
    config={pacerModule:pm,pacer:pm.newPacer(pacingName),pacing:pm.pacingProfile(pacingName),ips,tag:target,controller:new AbortController(),online:ids.slice(),health:boards.map(b=>({...b.h,status:'ready',failures:0})),checked:true,healthAt:Date.now(),scheduler:true,acquisition:$('acquisition').value||'direct'};CAL_SAMPLES=$('tracking-profile').value==='fast'?5:20;CAL_WINDOW_MS=CAL_SAMPLES===5?120000:240000;resetBatch();pf=null;history=[];last=null;lastAt=null;bg={};rings=pairs.map(()=>[]);cal=null;calUntil=0;calNotice='';referenceMode='none';resetRadio();
    connecting=false;controls();render({...base(),status:'acquiring'});put('connection','Checking devices. Grant local network access if prompted.');void run(config);
  }catch(e){if(generation!==epoch)return;connecting=false;controls();render({...base(),status:'error',runtime_error:e.message});put('connection',e.message);}
});
$('disconnect').addEventListener('click',()=>{
  globalThis.uwbSession?.update('idle');
  ++epoch;++modelRequest;connecting=false;localCapture=null;capturePending={};if(config){const old=config;old.controller.abort();void fetch(old.ips[0]+'/scan?run=0',{method:'POST',headers:{'X-UWB-Request':'1'},signal:AbortSignal.timeout(1200)}).catch(()=>{});}config=null;bg={};cal=null;calPausedAt=0;calRadioPausedAt=0;calUntil=0;calNotice='';referenceMode='none';resetRadio();pf=null;rings=pairs.map(()=>[]);markGap();controls();render({...base(),status:'idle'});put('connection','Disconnected. Live acquisition stopped. Reconnect to start a new session.');
});
function startCalibration(mode,automatic=false){
  if(!config||cal||!['empty','occupied'].includes(mode))return;
  if(!readyRadio(config)){put('cal-notice','Cần ít nhất 3 link có mẫu CIR thật trong 45 giây và cả 4 ESP32 đúng Passive.');return;}
  if(config.scheduler&&!$('geometry-confirm').checked){put('cal-notice','Xác nhận bố trí Anchor trên sơ đồ trước khi hiệu chuẩn.');return;}
  const prompt=mode==='empty'?'Confirm the room is empty. This will replace the background calibration and clear the trajectory.':'Experimental occupied-room reference: keep people still while capturing. People already present may be absorbed into the background. This is not validated empty-room tracking. Continue?';
  if(!automatic&&!confirm(prompt))return;
  ++epoch;calPausedAt=0;calRadioPausedAt=0;calStartedAt=Date.now();calHardUntil=calStartedAt+CAL_MAX_MS;referenceMode=mode;cal=pairs.map(()=>[]);calUntil=Date.now()+CAL_WINDOW_MS;calNotice='';
  // Never overwrite or delete a saved empty-room reference with occupied-room data.
  if(mode==='empty'){try{localStorage.removeItem(key());}catch{}}
  bg={};clearLive();history=[];last=null;lastAt=null;render({...base(config.online,config.checked),status:'calibrating'});
}
$('cal').addEventListener('click',()=>startCalibration('empty'));
$('cal-occupied').addEventListener('click',()=>startCalibration('occupied'));
$('finish-cal').addEventListener('click',()=>{
  if(!config||!cal||Object.keys(bg).length<3||Date.now()-calStartedAt<STATIONARY_MS)return;
  ++epoch;finishCalibration('Partial calibration accepted. Collecting eight fresh samples per calibrated link.');render({...base(config.online,config.checked),status:'insufficient',updatedAt:Date.now()});
});
if(typeof window!=='undefined'){window.addEventListener('storage',e=>{if(e.key==='uwb-stop-tracking'&&(config||connecting))$('disconnect').click();});window.addEventListener('pagehide',()=>{if(config){const c=config;config=null;c.controller.abort();void fetch(c.ips[0]+'/scan?run=0',{method:'POST',headers:{'X-UWB-Request':'1'},keepalive:true}).catch(()=>{});}});}
$('clear-history').addEventListener('click',()=>{history=[];if(validPoint(state.position))history.push(state.position);render({...state,history:history.slice()});});
$('download').addEventListener('click',()=>{const {pf:ignored,...snapshot}=state;const url=URL.createObjectURL(new Blob([JSON.stringify({...snapshot,exportedAt:new Date().toISOString()},null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='uwb-session-'+new Date().toISOString().replace(/[:.]/g,'-')+'.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);});
$('capture-start').addEventListener('click',()=>{try{if(localCapture)throw Error('Stop current recording first');if(!config?.scheduler||config.direct||cal||Object.keys(bg).length!==6||referenceMode!=='empty')throw Error('Recording requires scheduled acquisition and all six empty-room calibrations');const session=$('capture-session').value.trim(),split=$('capture-split').value,x=Number($('capture-x').value),y=Number($('capture-y').value);if(!session||!$('capture-x').value||!$('capture-y').value||!Number.isFinite(x)||!Number.isFinite(y)||x<geometry.bounds_xy[0][0]||x>geometry.bounds_xy[0][1]||y<geometry.bounds_xy[1][0]||y>geometry.bounds_xy[1][1])throw Error('Enter measured ground truth within room bounds');if(captureFrames.some(f=>f.session===session&&f.split!==split))throw Error('Session cannot cross dataset splits');if(captureFrames.length&&(JSON.stringify(geometry)!==JSON.stringify(captureGeometry)||JSON.stringify(bg)!==JSON.stringify(captureBackground)))throw Error('Geometry/background changed. Export current file and reload before starting another recording.');captureGeometry=JSON.parse(JSON.stringify(geometry));captureBackground=JSON.parse(JSON.stringify(bg));localCapture={session,split,truth:[x,y],started:Date.now()};capturePending={};put('capture-status','Recording fixed point. Hold position until Stop. Waiting for eight new profiles per link.');}catch(e){put('capture-status',e.message);}});
$('capture-stop').addEventListener('click',()=>{localCapture=null;capturePending={};put('capture-status',`${captureFrames.length} complete labelled observations; stopped`);});
$('capture-export').addEventListener('click',()=>{if(!captureFrames.length)return;localCapture=null;capturePending={};const t=captureFrames[0].time_s,payload={schema:'ufusepf-replay-v1',source:'User-labelled ESP32 passive recording',case:'local',geometry:captureGeometry,grid_ns:Array.from({length:128},(_,i)=>i*1e9/998.4e6),frames:captureFrames.map(f=>({...f,time_s:f.time_s-t}))};const url=URL.createObjectURL(new Blob([JSON.stringify(payload)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='passive_local_recording.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);put('capture-status',`Exported ${captureFrames.length} complete labelled observations`);});
$('passive-estimator').addEventListener('change',()=>{++epoch;pf=null;pendingFrames={};markGap();});
$('pf-method').addEventListener('change',()=>{pf=null;pendingFrames={};markGap();});
$('refresh-model').addEventListener('click',()=>{if(!config&&!connecting)void refreshModel();});
new ResizeObserver(()=>draw(state)).observe($('map'));
// Suppress stale current positions while a slow API request is in flight.
setInterval(()=>{if(config&&validPoint(state.position)&&lastAt!==null&&Date.now()-lastAt>5000){markGap();render({...base(config.online,config.checked),status:'stale',updatedAt:state.updatedAt});}},500);
try{const saved=JSON.parse(localStorage.getItem('uwb-node-ips-v1')||'null');if(Array.isArray(saved)&&saved.length===4){const valid=saved.map(ip);if(new Set(valid).size===4)ids.forEach((id,i)=>$('ip'+id).value=valid[i].slice(7));}}catch{}
controls();render({...base(),status:'idle'});void refreshModel();

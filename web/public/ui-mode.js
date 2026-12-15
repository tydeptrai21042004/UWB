/* Presentation preference only: does not grant privileges or change radio mode. */
(()=>{
  'use strict';
  const key='uwb-ui-mode-v1',root=document.documentElement;
  let mode='normal';try{if(localStorage.getItem(key)==='developer')mode='developer';}catch{}
  root.dataset.uiMode=mode; // runs before CSS/body paint, avoiding technical-content flash
  const $=id=>document.getElementById(id);
  const dev=()=>mode==='developer';
  const defaults=Object.freeze({
    '/':{'tracking-profile':'fast','acquisition':'direct','radio-pacing':'stable','passive-estimator':'residual-grid','pf-method':'link-adaptive'},
    '/active.html':{'tracking-profile':'stable','method':'raw','active-adaptive':true}
  });
  const path=location.pathname==='/index.html'?'/':location.pathname;
  function normalDefaults(){if(dev())return;for(const [id,value] of Object.entries(defaults[path]||{})){const e=$(id);if(!e||e.disabled)continue;if(typeof value==='boolean')e.checked=value;else e.value=value;}}
  // Only reset controls BEFORE starting a new normal session. Never change an ongoing estimator.
  document.addEventListener('submit',e=>{if(path==='/'&&e.target.id==='connect')normalDefaults();},true);
  document.addEventListener('click',e=>{if(path==='/active.html'&&e.target.closest('#start'))normalDefaults();},true);
  const compact={
    status:s=>s.startsWith('Đang theo dõi')?(s.includes('Giảm tín hiệu')?'Đang theo dõi · Tín hiệu yếu':s.includes('Dự phòng')||s.includes('Kết hợp')?'Đang theo dõi · Chế độ dự phòng':'Đang theo dõi'):
      ({'Connecting':'Đang kết nối','Checking devices':'Đang kiểm tra thiết bị','Radio link validation':'Đang kiểm tra tín hiệu','Model unavailable':'Chưa thể định vị','Waiting for a fresh estimate':'Đang chờ tín hiệu mới','Connection / inference error':'Lỗi kết nối hoặc xử lý'}[s]||s),
    'status-detail':s=>{
      if(/Experimental occupied-room reference|occupied-room reference/i.test(s))return 'Đang dùng nền có vật thể; vật thể đứng yên có thể không được phát hiện. Độ chính xác chưa được xác nhận.';
      if(/Chỉ thử nghiệm đi chậm/.test(s))return 'Vị trí ước lượng từ tín hiệu thực. Di chuyển chậm để phù hợp tốc độ đo hiện tại.';
      if(/Không CNN|Định vị dự phòng trên trình duyệt|Định vị kết hợp các phép đo/.test(s))return 'Vị trí ước lượng từ các phép đo hợp lệ; độ chính xác chưa được xác nhận.';
      if(/Keep the room empty/.test(s))return 'Giữ phòng trống và các thiết bị cố định đến khi hiệu chuẩn hoàn tất.';
      if(/Chờ CIR thật/.test(s))return 'Chờ ít nhất 3 đường truyền có tín hiệu, rồi bắt đầu hiệu chuẩn phòng trống.';
      return ({'Checking the inference backend and preparing device acquisition.':'Đang chuẩn bị kết nối và kiểm tra hệ thống.','Waiting for the first acquisition cycle.':'Đang chờ phép đo đầu tiên.','Upload valid trained JavaScript weights to enable inference.':'Phương pháp định vị hiện tại chưa sẵn sàng. Kiểm tra Developer Mode.','The previous estimate has expired; no current position is shown.':'Vị trí trước đã hết hạn; đang chờ phép đo mới.'}[s]||s);
    },
    'radio-readiness':s=>s.replace('link có CIR gần đây','đường truyền có tín hiệu'),
    'radio-next':s=>s.startsWith('Chưa đủ link thật')?'Chưa đủ tín hiệu. Kiểm tra vị trí và kết nối các thiết bị.':s.startsWith('Chờ phép đo mới')?'Đang chờ tín hiệu mới. Di chuyển chậm để phù hợp tốc độ đo.':s,
    'progress':s=>s.replace('links calibrated','đường truyền đã hiệu chuẩn'),
    'noise-status':s=>s.startsWith('Giữ Tag đứng yên')||s.startsWith('Chờ đủ 3 Anchor')?s.split(' · mẫu:')[0]:/^Đo nhiễu \d\/3 Anchor đạt/.test(s)?s.split(' · ')[0]+' — '+(s.startsWith('Đo nhiễu 3/3')?'Hoàn tất':'Một số đường truyền chưa ổn định.') : s,
    'fixed-status':s=>/^(Chưa kết nối\.?|Đang dừng\.?|Hiệu chuẩn xong.*)$/.test(s)||s.includes('Giữ môi trường')||s.includes('Giữ phòng trống')?'':s.startsWith('Node ')||s.startsWith('Đo hình học')?'Đang chuẩn bị thiết bị':s.startsWith('Đang thử lại')?'Đang khôi phục kết nối':s,
    'motion-status':s=>s.startsWith('Đo hình học ')?'Đang tự đo hình học thiết bị…':s.startsWith('Hiệu chuẩn Power phòng trống')?'Đang hiệu chuẩn nền. Giữ phòng trống và các thiết bị cố định.':s.startsWith('Node ')&&s.includes(': switching ')?'Đang chuyển chế độ thiết bị…':s,
    'motion-state':s=>{if(/không đủ hình học/i.test(s))return /[1-6] link biến đổi/.test(s)?'Có chuyển động — chưa xác định vùng':'Chưa đủ hình học để hiển thị vùng';if(/Chỉ báo link, không định vị/.test(s))return 'Tín hiệu hạn chế — chưa xác định vùng';if(/link có biến đổi tín hiệu/.test(s))return 'Có biến đổi tín hiệu — vùng ước lượng';if(/Chưa thấy biến đổi rõ/.test(s))return 'Chưa phát hiện chuyển động rõ';return s.replace(/\blink\b/g,'đường truyền');},
    'fixed-state':s=>s.replace('Đang hiệu chuẩn — chưa tracking','Đang hiệu chuẩn'),
    'connection':s=>s==='Use a recent Chrome browser and grant local-network access when requested.'?'Sử dụng Chrome và cho phép truy cập mạng nội bộ nếu được yêu cầu.':s,
    'cal-notice':s=>s.replace('Time remaining:','Thời gian còn lại:').replace('Failed attempts do not erase accepted samples.','Mẫu đã nhận được giữ lại.'),
    'cal-state':s=>({'Not calibrated':'Chưa hiệu chuẩn','In progress':'Đang hiệu chuẩn','Calibrated':'Đã hiệu chuẩn','Partial':'Hiệu chuẩn một phần','Experimental reference':'Nền thử nghiệm'}[s]||s),
    'node-note':s=>s==='Awaiting connection'?'Chờ kết nối':s,
    'position-note':s=>({'No current estimate':'Chưa có vị trí mới','x, y · current estimate':'Tọa độ ước lượng hiện tại','Last known position is on map':'Đang hiển thị vị trí cuối cùng'}[s]||s)
  };
  // Preserve raw diagnostic strings and original IDs; normal display is a separate mirror.
  function mirror(id,fn){const original=$(id);if(!original)return;const copy=document.createElement(original.tagName==='PRE'?'p':original.tagName.toLowerCase());copy.className=original.className;copy.dataset.normalOnly='';copy.dataset.uiMirror=id;original.dataset.devOnly='';if(original.getAttribute('role')==='status'||original.hasAttribute('aria-live')){copy.setAttribute('role','status');copy.setAttribute('aria-live','polite');}original.after(copy);const sync=()=>{const val=fn(original.textContent.trim());if(copy.textContent!==val)copy.textContent=val;copy.className=original.className;copy.hidden=original.hidden;};sync();new MutationObserver(sync).observe(original,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['class','hidden']});}
  function render(){root.dataset.uiMode=mode;const b=$('ui-mode-toggle');if(b){b.setAttribute('aria-pressed',String(dev()));b.setAttribute('aria-label',dev()?'Tắt Developer Mode, về Normal Mode':'Bật Developer Mode');$('ui-mode-label').textContent=dev()?'Developer Mode':'Normal Mode';$('ui-mode-action').textContent=dev()?'Về Normal':'Bật Dev';} }
  function setMode(next){if(next===mode)return;if(next==='normal'){
    // Do not hide controls for a running recording, diagnostic or replay session.
    if(path==='/radio.html'||path==='/replay.html'){const stop=$('stop');if(stop&&!stop.disabled)stop.click();}
    if(path==='/active.html'&&$('endRecord')&&!$('endRecord').disabled){if(!confirm('Dừng ghi dữ liệu nghiên cứu trước khi về Normal Mode?'))return;$('endRecord').click();}
    if(path==='/'&&$('capture-status')?.textContent.startsWith('Recording')){if(!confirm('Dừng ghi dữ liệu nghiên cứu trước khi về Normal Mode?'))return;$('capture-stop').click();}
  }mode=next;try{localStorage.setItem(key,mode);}catch{}render();}
  function saveSetup(e){const link=e.target.closest('[data-save-device-setup]');if(!link)return;const ips=[0,1,2,4].map(id=>$('ip'+id)?.value.trim()||'');const valid=ip=>/^(\d{1,3}\.){3}\d{1,3}$/.test(ip)&&ip.split('.').every(v=>Number(v)<=255)&&(/^(10\.|192\.168\.)/.test(ip)||(/^172\./.test(ip)&&+ip.split('.')[1]>=16&&+ip.split('.')[1]<=31));if(!ips.every(valid)||new Set(ips).size!==4){e.preventDefault();$('status').textContent='Nhập 4 địa chỉ IP LAN hợp lệ và khác nhau trước khi tiếp tục.';return;}try{const tag=Number($('tag').value);localStorage.setItem('uwb-node-ips-v1',JSON.stringify(ips));localStorage.setItem('uwb-active-tag-id',String(tag));localStorage.setItem('active-tag-ip',ips[[0,1,2,4].indexOf(tag)]);}catch{e.preventDefault();$('status').textContent='Không thể lưu địa chỉ thiết bị trong trình duyệt.';}}
  document.addEventListener('DOMContentLoaded',()=>{
    render();$('ui-mode-toggle')?.addEventListener('click',()=>setMode(dev()?'normal':'developer'));document.querySelectorAll('[data-enable-dev]').forEach(b=>b.addEventListener('click',()=>setMode('developer')));
    if(path==='/modes.html'){document.addEventListener('click',saveSetup);mirror('status',s=>/^Node 0:.*\nNode 1:.*\nNode 2:.*\nNode 4:/.test(s)?'Đã xác minh cả bốn thiết bị. Có thể mở màn hình theo dõi.':s.startsWith('Node ')&&s.includes(': switching ')?'Đang chuyển chế độ thiết bị…':s==='Checking all four boards…'?'Đang kiểm tra bốn thiết bị…':s);}
    if(path==='/geometry.html')mirror('status',s=>s.startsWith('Đo hình học ')?'Đang tự đo hình học thiết bị…':s.startsWith('Node ')&&s.includes(': switching ')?'Đang chuyển chế độ thiết bị…':s);
    if(path==='/'||path==='/active.html'||path==='/motion.html'||path==='/light.html'||path==='/fixed-motion.html')for(const [id,fn] of Object.entries(compact))mirror(id,fn);
    normalDefaults();
  });
})();
